"""FastAPI backend for VOD Radar PL — personal Polish VOD Discovery & Recommender."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from db import (
    get_conn,
    get_meta,
    init_db,
    load_active_catalog,
    load_interacted_movies,
    utc_now_iso,
)
from providers import MONETIZATION_LABELS, PL_PROVIDERS
from recommender import CatalogEngine
from seed_data import ensure_seeded
from sync import enrich_single_movie, run_sync

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="VOD Radar PL", version="1.0.0")


class EngineState:
    def __init__(self) -> None:
        self._engine: CatalogEngine | None = None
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

    def update_interaction(self, tmdb_id: int, status: str | None) -> None:
        if self._engine is not None:
            idx = self._engine.id_to_idx.get(tmdb_id)
            if idx is not None:
                self._engine.movies[idx]["interaction"] = status

    def get_engine(self) -> CatalogEngine:
        if self._engine is None:
            with get_conn() as conn:
                movies = load_active_catalog(conn)
            self._engine = CatalogEngine(movies)
        return self._engine


state = EngineState()


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    ensure_seeded()
    state.invalidate()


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


def _parse_csv_param(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    return parts or None


@app.get("/api/meta")
def api_meta() -> dict[str, Any]:
    engine = state.get_engine()
    with get_conn() as conn:
        catalog_mode = get_meta(conn, "catalog_mode", "demo_starter")
        last_sync = get_meta(conn, "last_sync", None)
        inter_rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM interactions GROUP BY status"
        ).fetchall()

    counts_by_status = {r["status"]: int(r["cnt"]) for r in inter_rows}
    genres_count: dict[str, int] = {}
    providers_count: dict[str, int] = {p.slug: 0 for p in PL_PROVIDERS}
    monetization_count: dict[str, int] = {"flatrate": 0, "free": 0, "rent": 0, "buy": 0}
    unwatched_count = 0

    for m in engine.movies:
        if m.get("interaction") not in ("loved", "watched_ok", "disliked", "hidden"):
            unwatched_count += 1
        for g in m.get("genres") or []:
            genres_count[g] = genres_count.get(g, 0) + 1
        for p in m.get("providers") or []:
            if p in providers_count:
                providers_count[p] += 1
        for mon in m.get("monetizations") or []:
            if mon in monetization_count:
                monetization_count[mon] += 1

    sorted_genres = sorted(genres_count.keys(), key=lambda g: (-genres_count[g], g))

    return {
        "catalog_mode": catalog_mode,
        "last_sync": last_sync,
        "has_env_token": bool(os.environ.get("TMDB_TOKEN", "").strip()),
        "total_active": len(engine.movies),
        "unwatched_active": unwatched_count,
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
    preset: str = Query(default="for_you"),
    providers: str | None = Query(default=None),
    monetizations: str | None = Query(default=None),
    genre: str | None = Query(default=None),
    min_rating: float | None = Query(default=None),
    max_runtime: int | None = Query(default=None),
    year_from: int | None = Query(default=None),
    year_to: int | None = Query(default=None),
    query: str | None = Query(default=None),
    include_interacted: bool = Query(default=False),
    limit: int = Query(default=48, ge=1, le=200),
) -> dict[str, Any]:
    engine = state.get_engine()
    return engine.discover(
        preset=preset,
        providers=_parse_csv_param(providers),
        monetizations=_parse_csv_param(monetizations),
        genre=genre or None,
        min_rating=min_rating,
        max_runtime=max_runtime,
        year_from=year_from,
        year_to=year_to,
        query=query,
        include_interacted=include_interacted,
        limit=limit,
    )


@app.get("/api/triage")
def api_triage(
    providers: str | None = Query(default=None),
    monetizations: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
) -> dict[str, Any]:
    engine = state.get_engine()
    items = engine.triage_queue(
        providers=_parse_csv_param(providers),
        monetizations=_parse_csv_param(monetizations),
        limit=limit,
    )
    return {"total": len(items), "items": items}


@app.get("/api/movies/{tmdb_id}")
async def api_movie_detail(tmdb_id: int) -> dict[str, Any]:
    engine = state.get_engine()
    idx = engine.id_to_idx.get(tmdb_id)
    if idx is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono filmu w aktywnym katalogu.")

    cur = engine.movies[idx]
    token = os.environ.get("TMDB_TOKEN", "").strip()
    if token and not cur.get("director") and not cur.get("runtime"):
        if await enrich_single_movie(token, tmdb_id):
            state.invalidate()
            engine = state.get_engine()
            idx = engine.id_to_idx.get(tmdb_id)
            if idx is None:
                raise HTTPException(status_code=404, detail="Nie znaleziono filmu w aktywnym katalogu.")

    movie = engine._attach_links(engine.movies[idx])
    similar = engine.similar_movies(tmdb_id, limit=6)
    return {"movie": movie, "similar": similar}


@app.post("/api/interactions/{tmdb_id}")
def api_set_interaction(tmdb_id: int, payload: InteractionPayload) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn() as conn:
        exists = conn.execute(
            "SELECT 1 FROM movies WHERE tmdb_id = ?", (tmdb_id,)
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Film nie istnieje w bazie.")
        conn.execute(
            """
            INSERT INTO interactions(tmdb_id, status, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(tmdb_id) DO UPDATE SET
                status = excluded.status,
                updated_at = excluded.updated_at
            """,
            (tmdb_id, payload.status, now),
        )
    state.update_interaction(tmdb_id, payload.status)
    return {"ok": True, "tmdb_id": tmdb_id, "status": payload.status}


@app.delete("/api/interactions/{tmdb_id}")
def api_delete_interaction(tmdb_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM interactions WHERE tmdb_id = ?", (tmdb_id,))
    state.update_interaction(tmdb_id, None)
    return {"ok": True, "tmdb_id": tmdb_id}


@app.get("/api/library")
def api_library(status: str | None = Query(default=None)) -> dict[str, Any]:
    engine = state.get_engine()
    with get_conn() as conn:
        items = load_interacted_movies(conn)
    if status:
        allowed = set(_parse_csv_param(status) or [])
        items = [m for m in items if m.get("interaction") in allowed]
    enriched = [engine._attach_links(m) for m in items]
    return {"total": len(enriched), "items": enriched}


@app.get("/api/sync/status")
def api_sync_status() -> dict[str, Any]:
    return state.sync_status


@app.post("/api/sync/start")
async def api_sync_start(payload: SyncPayload) -> dict[str, Any]:
    if state.sync_status["running"]:
        return {"started": False, "message": "Synchronizacja już trwa.", "status": state.sync_status}

    token = (payload.tmdb_token or "").strip() or os.environ.get("TMDB_TOKEN", "").strip()
    if not token:
        raise HTTPException(
            status_code=400,
            detail="Podaj darmowy TMDB API Read Access Token (lub uruchom serwer ze zmienną TMDB_TOKEN).",
        )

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
                progress=on_progress,
            )
            state.invalidate()
            state.sync_status["last_result"] = res
            state.sync_status["running"] = False
        except Exception as exc:
            state.sync_status["error"] = str(exc)
            state.sync_status["running"] = False

    asyncio.create_task(runner())
    return {"started": True, "status": state.sync_status}


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Brak pliku static/index.html")
    return FileResponse(str(index_path))
