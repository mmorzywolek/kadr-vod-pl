"""FastAPI backend for Kadr — Polish VOD Discovery & Recommender with email/Google accounts."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from auth import (
    OAUTH_STATE_COOKIE,
    OAUTH_STATE_TTL_SECONDS,
    approve_tv_code,
    build_google_auth_redirect,
    check_rate_limit,
    claim_tv_code,
    clear_attempts,
    clear_session_cookie,
    client_ip,
    complete_google_oauth,
    create_tv_code,
    get_request_user,
    hash_password,
    is_google_oauth_enabled,
    is_signup_allowed,
    public_user_dict,
    record_failed_attempt,
    set_session_cookie,
    validate_email,
    validate_new_password,
    verify_password,
)
from db import (
    count_users,
    create_user,
    get_conn,
    get_meta,
    get_user_by_email,
    init_db,
    load_active_catalog,
    load_interacted_movies,
    load_rec_edges,
    load_user_interactions,
    missing_rec_sources,
    utc_now_iso,
)
from deeplinks import apply_deeplinks_to_movie, resolve_movie_deeplinks
from providers import MONETIZATION_LABELS, PL_PROVIDERS
from recommender import MIN_LOVED, CatalogEngine
from seed_data import ensure_seeded
from sync import enrich_single_movie, fetch_recommendations, run_sync

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Kadr", version="2.3.0")

PUBLIC_API_PATHS = {
    "/api/auth/status",
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/logout",
    "/api/auth/tv-code",
    "/api/auth/google/start",
    "/api/auth/google/callback",
}


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/"):
        is_tv_poll = path.startswith("/api/auth/tv-code/") and request.method == "GET"
        if path not in PUBLIC_API_PATHS and not is_tv_poll:
            user = get_request_user(request)
            if not user:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Wymagane logowanie."},
                )
            request.state.user = user
    return await call_next(request)


class EngineState:
    def __init__(self) -> None:
        self._engine: CatalogEngine | None = None
        self.tmdb_token: str = ""
        self.sync_status: dict[str, Any] = {
            "running": False,
            "stage": "",
            "done": 0,
            "total": 100,
            "error": None,
            "last_result": None,
        }

    def invalidate(self) -> None:
        self._engine = None

    def active_token(self) -> str:
        return self.tmdb_token or os.environ.get("TMDB_TOKEN", "").strip()

    def get_engine(self) -> CatalogEngine:
        if self._engine is None:
            with get_conn() as conn:
                movies = load_active_catalog(conn)
                edges = load_rec_edges(conn)
            self._engine = CatalogEngine(movies, edges)
        return self._engine


state = EngineState()


def _user_interactions(user_id: int) -> dict[int, str]:
    with get_conn() as conn:
        return load_user_interactions(conn, user_id)


async def backfill_recommendations(tmdb_ids: list[int] | None = None) -> None:
    """Fetch TMDB graph edges for rated films that do not have them yet."""
    token = state.active_token()
    if not token:
        return
    with get_conn() as conn:
        if tmdb_ids is None:
            tmdb_ids = [
                int(r["tmdb_id"])
                for r in conn.execute(
                    "SELECT DISTINCT tmdb_id FROM interactions WHERE status IN ('loved', 'disliked')"
                ).fetchall()
            ]
        missing = missing_rec_sources(conn, tmdb_ids)
    if not missing:
        return
    try:
        stored = await fetch_recommendations(token, missing)
    except Exception:
        return
    if stored:
        if state._engine is not None:
            with get_conn() as conn:
                state._engine.rec_edges = load_rec_edges(conn)
        else:
            state.invalidate()


@app.on_event("startup")
async def on_startup() -> None:
    init_db()
    ensure_seeded()
    state.invalidate()
    asyncio.create_task(asyncio.to_thread(state.get_engine))
    asyncio.create_task(backfill_recommendations())


class LoginPayload(BaseModel):
    email: str = Field(default="")
    password: str = Field(default="")


class RegisterPayload(BaseModel):
    email: str = Field(default="")
    password: str = Field(default="")
    name: str = Field(default="")


class TvCodePayload(BaseModel):
    code: str = Field(default="")


class InteractionPayload(BaseModel):
    status: Literal["loved", "watched_ok", "disliked", "hidden", "watchlist"]


class SyncPayload(BaseModel):
    tmdb_token: str = Field(default="")
    providers: list[str] | None = None
    monetizations: list[str] | None = Field(
        default_factory=lambda: ["flatrate", "free", "rent", "buy"]
    )
    max_pages: int | None = Field(default=None, ge=1, le=500)
    include_imdb: bool = True
    include_tv: bool = True


def _parse_csv_param(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    return parts or None


# --- Auth endpoints ---

@app.get("/api/auth/status")
def api_auth_status(request: Request) -> dict[str, Any]:
    user = get_request_user(request)
    with get_conn() as conn:
        has_users = count_users(conn) > 0
    return {
        "authenticated": user is not None,
        "user": public_user_dict(user) if user else None,
        "google_enabled": is_google_oauth_enabled(),
        "signup_allowed": is_signup_allowed(),
        "has_users": has_users,
    }


@app.post("/api/auth/register")
def api_auth_register(
    payload: RegisterPayload, request: Request, response: Response
) -> dict[str, Any]:
    if not is_signup_allowed():
        raise HTTPException(status_code=403, detail="Rejestracja nowych kont jest wyłączona.")
    ip = client_ip(request)
    check_rate_limit(ip)
    email = validate_email(payload.email)
    password = validate_new_password(payload.password)

    with get_conn() as conn:
        if get_user_by_email(conn, email):
            record_failed_attempt(ip)
            raise HTTPException(status_code=409, detail="Konto z tym adresem e-mail już istnieje.")
        user = create_user(
            conn,
            email=email,
            password_hash=hash_password(password),
            name=payload.name,
        )

    clear_attempts(ip)
    set_session_cookie(response, request, user["id"])
    return {"ok": True, "user": public_user_dict(user)}


@app.post("/api/auth/login")
def api_auth_login(
    payload: LoginPayload, request: Request, response: Response
) -> dict[str, Any]:
    ip = client_ip(request)
    check_rate_limit(ip)
    email = validate_email(payload.email)

    with get_conn() as conn:
        user = get_user_by_email(conn, email)

    if not user:
        record_failed_attempt(ip)
        raise HTTPException(status_code=401, detail="Nieprawidłowy e-mail lub hasło.")

    if not user["password_hash"]:
        record_failed_attempt(ip)
        raise HTTPException(
            status_code=401,
            detail="To konto używa logowania przez Google.",
        )

    if not verify_password(payload.password, user["password_hash"]):
        record_failed_attempt(ip)
        raise HTTPException(status_code=401, detail="Nieprawidłowy e-mail lub hasło.")

    clear_attempts(ip)
    set_session_cookie(response, request, user["id"])
    return {"ok": True, "user": public_user_dict(user)}


@app.post("/api/auth/logout")
def api_auth_logout(response: Response) -> dict[str, Any]:
    clear_session_cookie(response)
    return {"ok": True}


@app.get("/api/auth/google/start")
def api_auth_google_start(request: Request) -> RedirectResponse:
    url, oauth_state = build_google_auth_redirect(request)
    resp = RedirectResponse(url=url, status_code=302)
    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "") == "https"
    )
    resp.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=oauth_state,
        max_age=OAUTH_STATE_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/",
    )
    return resp


@app.get("/api/auth/google/callback")
async def api_auth_google_callback(
    request: Request,
    code: str | None = Query(default=None),
    state_param: str | None = Query(default=None, alias="state"),
    error: str | None = Query(default=None),
) -> RedirectResponse:
    if error or not code:
        return RedirectResponse(url="/?auth_error=" + quote("Anulowano logowanie przez Google."), status_code=302)
    expected_state = request.cookies.get(OAUTH_STATE_COOKIE)
    if not expected_state or not state_param or expected_state != state_param:
        return RedirectResponse(url="/?auth_error=" + quote("Sesja logowania wygasła. Spróbuj ponownie."), status_code=302)

    try:
        user = await complete_google_oauth(request, code)
    except HTTPException as exc:
        return RedirectResponse(url="/?auth_error=" + quote(str(exc.detail)), status_code=302)

    resp = RedirectResponse(url="/", status_code=302)
    resp.delete_cookie(key=OAUTH_STATE_COOKIE, path="/")
    set_session_cookie(resp, request, user["id"])
    return resp


@app.post("/api/auth/tv-code")
def api_auth_create_tv_code() -> dict[str, Any]:
    return create_tv_code()


@app.get("/api/auth/tv-code/{code}")
def api_auth_poll_tv_code(code: str, request: Request, response: Response) -> dict[str, Any]:
    status, uid = claim_tv_code(code)
    if status == "approved" and uid is not None:
        set_session_cookie(response, request, uid)
    return {"status": status}


@app.post("/api/auth/tv-code/approve")
def api_auth_approve_tv_code(payload: TvCodePayload, request: Request) -> dict[str, Any]:
    user = request.state.user
    if not approve_tv_code(payload.code, user["id"]):
        raise HTTPException(status_code=404, detail="Kod jest nieprawidłowy lub wygasł.")
    return {"ok": True}


# --- Catalog endpoints ---

@app.get("/api/meta")
def api_meta(request: Request) -> dict[str, Any]:
    user = request.state.user
    engine = state.get_engine()
    interactions = _user_interactions(user["id"])

    with get_conn() as conn:
        catalog_mode = get_meta(conn, "catalog_mode", "demo_starter")
        last_sync = get_meta(conn, "last_sync", None)

    counts_by_status: dict[str, int] = {}
    watched_active = 0
    for tid, st in interactions.items():
        counts_by_status[st] = counts_by_status.get(st, 0) + 1
        if st in ("loved", "watched_ok", "disliked", "hidden"):
            idx = engine.id_to_idx.get(tid)
            if idx is not None and not engine.movies[idx].get("_anchor_only"):
                watched_active += 1

    stats = engine.catalog_stats
    total_active = stats.get("total_active", 0)
    providers_count = stats.get("providers_count", {})
    monetization_count = stats.get("monetization_count", {})
    sorted_genres = stats.get("genres", [])

    return {
        "user": public_user_dict(user),
        "catalog_mode": catalog_mode,
        "last_sync": last_sync,
        "has_env_token": bool(os.environ.get("TMDB_TOKEN", "").strip()),
        "total_active": total_active,
        "media_types": stats.get("media_types", {"movie": total_active, "tv": 0}),
        "unwatched_active": max(0, total_active - watched_active),
        "min_loved": MIN_LOVED,
        "has_graph_token": bool(state.active_token()),
        "interactions": {
            "loved": counts_by_status.get("loved", 0),
            "watched_ok": counts_by_status.get("watched_ok", 0),
            "disliked": counts_by_status.get("disliked", 0),
            "hidden": counts_by_status.get("hidden", 0),
            "watchlist": counts_by_status.get("watchlist", 0),
            "total": sum(counts_by_status.values()),
        },
        "providers": [
            {
                "slug": p.slug,
                "label": p.label,
                "short_label": p.short_label,
                "count": providers_count.get(p.slug, 0),
            }
            for p in PL_PROVIDERS
        ],
        "monetizations": [
            {"slug": k, "label": v, "count": monetization_count.get(k, 0)}
            for k, v in MONETIZATION_LABELS.items()
        ],
        "genres": sorted_genres,
        "sync_status": state.sync_status,
    }


@app.get("/api/discover")
def api_discover(
    request: Request,
    preset: str = Query(default="for_you"),
    providers: str | None = Query(default=None),
    monetizations: str | None = Query(default=None),
    media_type: str | None = Query(default=None),
    genre: str | None = Query(default=None),
    min_rating: float | None = Query(default=None),
    max_runtime: int | None = Query(default=None),
    year_from: int | None = Query(default=None),
    year_to: int | None = Query(default=None),
    query: str | None = Query(default=None),
    include_interacted: bool = Query(default=False),
    limit: int = Query(default=36, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=2000),
) -> dict[str, Any]:
    user = request.state.user
    engine = state.get_engine()
    return engine.discover(
        preset=preset,
        providers=_parse_csv_param(providers),
        monetizations=_parse_csv_param(monetizations),
        media_type=media_type or None,
        genre=genre or None,
        min_rating=min_rating,
        max_runtime=max_runtime,
        year_from=year_from,
        year_to=year_to,
        query=query,
        include_interacted=include_interacted,
        limit=limit,
        offset=offset,
        user_interactions=_user_interactions(user["id"]),
    )


@app.get("/api/search/suggest")
def api_search_suggest(
    query: str = Query(default=""),
    media_type: str | None = Query(default=None),
    limit: int = Query(default=8, ge=1, le=16),
) -> dict[str, Any]:
    engine = state.get_engine()
    items = engine.suggest_queries(query=query, media_type=media_type or None, limit=limit)
    return {"query": query, "suggestions": items}


@app.get("/api/triage")
def api_triage(
    request: Request,
    providers: str | None = Query(default=None),
    monetizations: str | None = Query(default=None),
    media_type: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
) -> dict[str, Any]:
    user = request.state.user
    engine = state.get_engine()
    items = engine.triage_queue(
        providers=_parse_csv_param(providers),
        monetizations=_parse_csv_param(monetizations),
        media_type=media_type or None,
        limit=limit,
        user_interactions=_user_interactions(user["id"]),
    )
    return {"total": len(items), "items": items}


@app.get("/api/movies/{tmdb_id}")
async def api_movie_detail(tmdb_id: int, request: Request) -> dict[str, Any]:
    user = request.state.user
    engine = state.get_engine()
    idx = engine.id_to_idx.get(tmdb_id)
    if idx is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono filmu w aktywnym katalogu.")

    cur = engine.movies[idx]
    token = state.active_token()
    if token and not cur.get("director") and not cur.get("runtime"):
        if await enrich_single_movie(token, tmdb_id):
            state.invalidate()
            engine = state.get_engine()
            idx = engine.id_to_idx.get(tmdb_id)
            if idx is None:
                raise HTTPException(status_code=404, detail="Nie znaleziono filmu w aktywnym katalogu.")

    interactions = _user_interactions(user["id"])
    movie = engine._attach_links(engine.movies[idx], interaction=interactions.get(tmdb_id))
    deeplinks = await resolve_movie_deeplinks(movie)
    movie = apply_deeplinks_to_movie(movie, deeplinks)
    similar = engine.similar_movies(tmdb_id, limit=6, user_interactions=interactions)
    return {"movie": movie, "similar": similar}


@app.post("/api/interactions/{tmdb_id}")
async def api_set_interaction(
    tmdb_id: int, payload: InteractionPayload, request: Request
) -> dict[str, Any]:
    user = request.state.user
    now = utc_now_iso()
    with get_conn() as conn:
        exists = conn.execute(
            "SELECT 1 FROM movies WHERE tmdb_id = ?", (tmdb_id,)
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Film nie istnieje w bazie.")
        conn.execute(
            """
            INSERT INTO interactions(user_id, tmdb_id, status, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, tmdb_id) DO UPDATE SET
                status = excluded.status,
                updated_at = excluded.updated_at
            """,
            (user["id"], tmdb_id, payload.status, now),
        )
    if payload.status in ("loved", "disliked"):
        asyncio.create_task(backfill_recommendations([tmdb_id]))
    return {"ok": True, "tmdb_id": tmdb_id, "status": payload.status}


@app.delete("/api/interactions/{tmdb_id}")
def api_delete_interaction(tmdb_id: int, request: Request) -> dict[str, Any]:
    user = request.state.user
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM interactions WHERE user_id = ? AND tmdb_id = ?",
            (user["id"], tmdb_id),
        )
    return {"ok": True, "tmdb_id": tmdb_id}


@app.get("/api/library")
def api_library(request: Request, status: str | None = Query(default=None)) -> dict[str, Any]:
    user = request.state.user
    engine = state.get_engine()
    with get_conn() as conn:
        items = load_interacted_movies(conn, user["id"])
    if status:
        allowed = set(_parse_csv_param(status) or [])
        items = [m for m in items if m.get("interaction") in allowed]
    enriched = [engine._attach_links(m, interaction=m.get("interaction")) for m in items]
    return {"total": len(enriched), "items": enriched}


@app.get("/api/sync/status")
def api_sync_status() -> dict[str, Any]:
    return state.sync_status


@app.post("/api/sync/start")
async def api_sync_start(payload: SyncPayload, request: Request) -> dict[str, Any]:
    user = request.state.user
    if not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Tylko administrator może synchronizować katalog.")

    if state.sync_status["running"]:
        return {"started": False, "message": "Synchronizacja już trwa.", "status": state.sync_status}

    token = (payload.tmdb_token or "").strip() or state.active_token()
    if not token:
        raise HTTPException(
            status_code=400,
            detail="Podaj darmowy TMDB API Read Access Token (lub uruchom serwer ze zmienną TMDB_TOKEN).",
        )
    state.tmdb_token = token

    state.sync_status = {
        "running": True,
        "stage": "Startowanie synchronizacji TMDB PL...",
        "done": 0,
        "total": 100,
        "error": None,
        "last_result": None,
    }

    def on_progress(stage: str, done: int, total: int) -> None:
        state.sync_status["stage"] = stage
        state.sync_status["done"] = done
        state.sync_status["total"] = max(total, 1)

    async def runner() -> None:
        try:
            res = await run_sync(
                tmdb_token=token,
                selected_providers=payload.providers,
                monetization_types=payload.monetizations,
                max_pages_per_provider=payload.max_pages,
                include_imdb=payload.include_imdb,
                include_tv=payload.include_tv,
                progress=on_progress,
            )
            state.invalidate()
            state.sync_status["last_result"] = res
            state.sync_status["running"] = False
            await backfill_recommendations()
        except Exception as exc:
            state.sync_status["error"] = str(exc)
            state.sync_status["running"] = False

    asyncio.create_task(runner())
    return {"started": True, "status": state.sync_status}


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/tv.apk")
def download_tv_apk() -> FileResponse:
    apk_path = STATIC_DIR / "kadr-tv.apk"
    if not apk_path.exists():
        raise HTTPException(status_code=404, detail="Plik aplikacji Android TV nie jest jeszcze dostępny.")
    return FileResponse(
        str(apk_path),
        media_type="application/vnd.android.package-archive",
        filename="kadr-tv.apk",
    )


@app.get("/")
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Brak pliku static/index.html")
    return FileResponse(str(index_path))
