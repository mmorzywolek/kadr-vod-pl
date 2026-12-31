"""Async sync pipeline: TMDB Poland VOD catalog (6 platforms, flatrate + rent/buy) + official IMDb ratings."""

from __future__ import annotations

import argparse
import asyncio
import gzip
import io
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable

import httpx

from db import get_conn, init_db, set_meta, store_recs, utc_now_iso
from providers import PL_PROVIDERS, resolve_tmdb_provider_ids

TMDB_BASE = "https://api.themoviedb.org/3"
IMDB_RATINGS_URL = "https://datasets.imdbws.com/title.ratings.tsv.gz"
IMDB_CACHE_PATH = Path(__file__).parent / ".imdb_ratings_cache.tsv.gz"
IMDB_CACHE_MAX_AGE_SECONDS = 24 * 3600

ProgressCallback = Callable[[str, int, int], None]


def _make_headers(token: str) -> dict[str, str]:
    token = token.strip()
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }


async def _fetch_json(
    client: httpx.AsyncClient,
    url: str,
    params: dict[str, Any] | None = None,
    retries: int = 4,
) -> dict[str, Any]:
    for attempt in range(retries):
        try:
            resp = await client.get(url, params=params)
        except httpx.HTTPError:
            if attempt < retries - 1:
                await asyncio.sleep(0.8 * (attempt + 1))
                continue
            raise
        if resp.status_code == 429:
            retry_after = float(resp.headers.get("Retry-After", "1.5"))
            await asyncio.sleep(min(retry_after, 5.0))
            continue
        if resp.status_code >= 500 and attempt < retries - 1:
            await asyncio.sleep(1.0 * (attempt + 1))
            continue
        resp.raise_for_status()
        return resp.json()
    raise RuntimeError(f"Failed to fetch {url} after {retries} attempts")


async def discover_provider_movies(
    client: httpx.AsyncClient,
    tmdb_provider_ids: list[int],
    monetization: str = "flatrate",
    max_pages: int | None = None,
    min_votes: int | None = None,
) -> list[dict[str, Any]]:
    """Fetch Polish catalog for a provider and monetization type, sharding by year if > 500 pages."""
    provider_param = "|".join(str(pid) for pid in tmdb_provider_ids)
    base_params: dict[str, Any] = {
        "watch_region": "PL",
        "with_watch_providers": provider_param,
        "with_watch_monetization_types": monetization,
        "language": "pl-PL",
        "include_adult": "false",
        "sort_by": "vote_count.desc",
    }
    if min_votes is not None and min_votes > 0:
        base_params["vote_count.gte"] = min_votes

    first = await _fetch_json(client, f"{TMDB_BASE}/discover/movie", {**base_params, "page": 1})
    total_pages = int(first.get("total_pages", 1))
    results_by_id: dict[int, dict[str, Any]] = {}

    for item in first.get("results", []):
        results_by_id[int(item["id"])] = item

    if not results_by_id:
        return []

    if total_pages <= 500 or max_pages is not None:
        cap = min(total_pages, max_pages or 500)
        sem = asyncio.Semaphore(16)

        async def fetch_page(page: int) -> list[dict[str, Any]]:
            async with sem:
                data = await _fetch_json(
                    client, f"{TMDB_BASE}/discover/movie", {**base_params, "page": page}
                )
                return data.get("results", [])

        pages = await asyncio.gather(*(fetch_page(p) for p in range(2, cap + 1)))
        for batch in pages:
            for item in batch:
                results_by_id[int(item["id"])] = item
        return list(results_by_id.values())

    # Exceeds 500 pages (e.g. Apple TV Store full rent/buy): shard cleanly by release-date buckets
    year_ranges = [
        ("1900-01-01", "1989-12-31"),
        ("1990-01-01", "2004-12-31"),
        ("2005-01-01", "2014-12-31"),
        ("2015-01-01", "2018-12-31"),
        ("2019-01-01", "2021-12-31"),
        ("2022-01-01", "2023-12-31"),
        ("2024-01-01", "2030-12-31"),
    ]
    sem = asyncio.Semaphore(16)
    for gte, lte in year_ranges:
        shard_params = {
            **base_params,
            "primary_release_date.gte": gte,
            "primary_release_date.lte": lte,
        }
        shard_first = await _fetch_json(
            client, f"{TMDB_BASE}/discover/movie", {**shard_params, "page": 1}
        )
        for item in shard_first.get("results", []):
            results_by_id[int(item["id"])] = item
        shard_pages = min(int(shard_first.get("total_pages", 1)), 500)

        async def fetch_shard_page(page: int, sp: dict[str, Any] = shard_params) -> list[dict[str, Any]]:
            async with sem:
                data = await _fetch_json(
                    client, f"{TMDB_BASE}/discover/movie", {**sp, "page": page}
                )
                return data.get("results", [])

        batches = await asyncio.gather(*(fetch_shard_page(p) for p in range(2, shard_pages + 1)))
        for batch in batches:
            for item in batch:
                results_by_id[int(item["id"])] = item

    return list(results_by_id.values())


async def fetch_movie_details(
    client: httpx.AsyncClient,
    tmdb_id: int,
    sem: asyncio.Semaphore,
) -> dict[str, Any] | None:
    async with sem:
        try:
            return await _fetch_json(
                client,
                f"{TMDB_BASE}/movie/{tmdb_id}",
                {
                    "language": "pl-PL",
                    "append_to_response": "credits,keywords,external_ids,recommendations",
                },
            )
        except Exception:
            return None


async def enrich_single_movie(tmdb_token: str, tmdb_id: int, db_path: Path | None = None) -> bool:
    """On-demand enrichment for a single movie when user opens its detail modal."""
    if not tmdb_token:
        return False
    sem = asyncio.Semaphore(1)
    async with httpx.AsyncClient(headers=_make_headers(tmdb_token), timeout=15.0) as client:
        det = await fetch_movie_details(client, tmdb_id, sem)
        if not det:
            return False
        now = utc_now_iso()
        genres = [g["name"] for g in det.get("genres", []) if g.get("name")]
        kw_block = det.get("keywords") or {}
        keywords = [k["name"] for k in kw_block.get("keywords", []) if k.get("name")]
        credits = det.get("credits") or {}
        directors = [
            c["name"]
            for c in credits.get("crew", [])
            if c.get("job") == "Director" and c.get("name")
        ]
        cast = [c["name"] for c in (credits.get("cast") or [])[:8] if c.get("name")]
        ext = det.get("external_ids") or {}
        imdb_id = ext.get("imdb_id") or det.get("imdb_id")
        runtime = det.get("runtime") or None
        overview = det.get("overview") or ""

        imdb_rating = None
        imdb_votes = None
        if imdb_id:
            rmap = await load_imdb_ratings(client, {imdb_id})
            if imdb_id in rmap:
                imdb_rating, imdb_votes = rmap[imdb_id]

        with get_conn(db_path) as conn:
            conn.execute(
                """
                UPDATE movies SET
                    imdb_id = COALESCE(?, imdb_id),
                    overview_pl = CASE WHEN ? != '' THEN ? ELSE overview_pl END,
                    runtime = COALESCE(?, runtime),
                    genres_json = CASE WHEN ? != '[]' THEN ? ELSE genres_json END,
                    keywords_json = ?,
                    director = ?,
                    cast_json = ?,
                    imdb_rating = COALESCE(?, imdb_rating),
                    imdb_votes = COALESCE(?, imdb_votes),
                    details_fetched = 1,
                    updated_at = ?
                WHERE tmdb_id = ?
                """,
                (
                    imdb_id,
                    overview,
                    overview,
                    runtime,
                    json.dumps(genres, ensure_ascii=False),
                    json.dumps(genres, ensure_ascii=False),
                    json.dumps(keywords, ensure_ascii=False),
                    ", ".join(directors[:2]),
                    json.dumps(cast, ensure_ascii=False),
                    imdb_rating,
                    imdb_votes,
                    now,
                    tmdb_id,
                ),
            )
            recs_block = det.get("recommendations") or {}
            store_recs(conn, tmdb_id, recs_block.get("results") or [], now)
    return True


async def fetch_recommendations(
    tmdb_token: str,
    tmdb_ids: list[int],
    db_path: Path | None = None,
) -> int:
    """Fetch TMDB "viewers also liked" lists for the given movies and store them as graph edges."""
    if not tmdb_token or not tmdb_ids:
        return 0
    sem = asyncio.Semaphore(8)

    async def fetch_one(tid: int) -> tuple[int, list[dict[str, Any]] | None]:
        async with sem:
            try:
                data = await _fetch_json(
                    client,
                    f"{TMDB_BASE}/movie/{tid}/recommendations",
                    {"language": "pl-PL", "page": 1},
                )
                return tid, data.get("results") or []
            except Exception:
                return tid, None

    async with httpx.AsyncClient(headers=_make_headers(tmdb_token), timeout=20.0) as client:
        results = await asyncio.gather(*(fetch_one(t) for t in tmdb_ids))

    now = utc_now_iso()
    stored = 0
    with get_conn(db_path) as conn:
        for tid, items in results:
            if items is None:
                continue
            store_recs(conn, tid, items, now)
            stored += 1
    return stored


async def load_imdb_ratings(
    client: httpx.AsyncClient,
    target_imdb_ids: set[str],
) -> dict[str, tuple[float, int]]:
    """Download/cache official IMDb ratings TSV and extract scores for our catalog."""
    if not target_imdb_ids:
        return {}

    raw_bytes: bytes | None = None
    if (
        IMDB_CACHE_PATH.exists()
        and (time.time() - IMDB_CACHE_PATH.stat().st_mtime) < IMDB_CACHE_MAX_AGE_SECONDS
    ):
        raw_bytes = IMDB_CACHE_PATH.read_bytes()
    else:
        try:
            async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as dl:
                resp = await dl.get(IMDB_RATINGS_URL)
                resp.raise_for_status()
                raw_bytes = resp.content
                IMDB_CACHE_PATH.write_bytes(raw_bytes)
        except Exception:
            if IMDB_CACHE_PATH.exists():
                raw_bytes = IMDB_CACHE_PATH.read_bytes()

    if not raw_bytes:
        return {}

    ratings: dict[str, tuple[float, int]] = {}
    with gzip.GzipFile(fileobj=io.BytesIO(raw_bytes)) as gz:
        text = io.TextIOWrapper(gz, encoding="utf-8", errors="ignore")
        header = next(text, None)
        if not header:
            return {}
        for line in text:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 3:
                continue
            tconst = parts[0]
            if tconst in target_imdb_ids:
                try:
                    ratings[tconst] = (float(parts[1]), int(parts[2]))
                except ValueError:
                    continue
    return ratings


async def run_sync(
    tmdb_token: str,
    selected_providers: list[str] | None = None,
    monetization_types: list[str] | None = None,
    max_pages_per_provider: int | None = None,
    enrich_limit: int = 1800,
    include_imdb: bool = True,
    db_path: Path | None = None,
    progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    """Synchronize Polish VOD catalogs (subscription, rent, buy) from TMDB and enrich with IMDb ratings."""
    init_db(db_path)
    if not tmdb_token or not tmdb_token.strip():
        raise ValueError("Brak TMDB API Read Access Token (zmienna TMDB_TOKEN).")

    def emit(stage: str, done: int, total: int) -> None:
        if progress:
            progress(stage, done, total)

    target_slugs = selected_providers or [p.slug for p in PL_PROVIDERS]
    target_monetizations = monetization_types or ["flatrate", "free", "rent", "buy"]
    now = utc_now_iso()

    limits = httpx.Limits(max_connections=30, max_keepalive_connections=20)
    async with httpx.AsyncClient(headers=_make_headers(tmdb_token), timeout=30.0, limits=limits) as client:
        emit("Pobieranie listy polskich platform i gatunków z TMDB...", 2, 100)
        providers_resp, genres_resp = await asyncio.gather(
            _fetch_json(
                client,
                f"{TMDB_BASE}/watch/providers/movie",
                {"watch_region": "PL", "language": "pl-PL"},
            ),
            _fetch_json(
                client,
                f"{TMDB_BASE}/genre/movie/list",
                {"language": "pl-PL"},
            ),
        )
        resolved_ids = resolve_tmdb_provider_ids(providers_resp.get("results", []))
        genre_map = {int(g["id"]): g["name"] for g in genres_resp.get("genres", []) if g.get("name")}

        # Build exact (slug, canonical_mon, tmdb_mon_param, tmdb_ids) jobs
        jobs: list[tuple[str, str, str, list[int]]] = []
        for slug in target_slugs:
            spec_ids = resolved_ids.get(slug, {"flatrate": [], "free": [], "store": []})
            for mon in target_monetizations:
                if mon == "flatrate" and spec_ids.get("flatrate"):
                    jobs.append((slug, "flatrate", "flatrate", spec_ids["flatrate"]))
                elif mon == "free" and spec_ids.get("free"):
                    jobs.append((slug, "free", "free|ads", spec_ids["free"]))
                elif mon in ("rent", "buy") and spec_ids.get("store"):
                    jobs.append((slug, mon, mon, spec_ids["store"]))

        provider_offers: dict[tuple[str, str], list[dict[str, Any]]] = {}
        all_discovered: dict[int, dict[str, Any]] = {}

        for idx, (slug, mon, tmdb_mon, pids) in enumerate(jobs, start=1):
            emit(
                f"Pobieranie katalogu: {slug} ({mon}) [{idx}/{len(jobs)}]",
                int(5 + 45 * (idx / max(len(jobs), 1))),
                100,
            )
            items = await discover_provider_movies(
                client,
                pids,
                monetization=tmdb_mon,
                max_pages=max_pages_per_provider,
            )
            provider_offers[(slug, mon)] = items
            for m in items:
                all_discovered[int(m["id"])] = m

        # Step 2: Upsert all discovered movies with Polish genres & posters
        emit(f"Zapisywanie {len(all_discovered)} unikalnych filmów do bazy SQLite...", 52, 100)
        with get_conn(db_path) as conn:
            if all_discovered:
                conn.execute(
                    "DELETE FROM availability WHERE tmdb_id IN (SELECT tmdb_id FROM movies WHERE is_demo = 1)"
                )
                conn.execute("DELETE FROM movies WHERE is_demo = 1")

            existing_detailed = {
                int(r["tmdb_id"])
                for r in conn.execute("SELECT tmdb_id FROM movies WHERE details_fetched = 1").fetchall()
            }

            for tid, m in all_discovered.items():
                rel = (m.get("release_date") or "")[:4]
                year = int(rel) if rel.isdigit() else None
                genres = [genre_map[gid] for gid in (m.get("genre_ids") or []) if gid in genre_map]
                genres_json = json.dumps(genres, ensure_ascii=False)
                conn.execute(
                    """
                    INSERT INTO movies (
                        tmdb_id, title_pl, original_title, overview_pl, release_year,
                        original_language, genres_json, poster_path, backdrop_path,
                        tmdb_rating, tmdb_votes, popularity, is_demo, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                    ON CONFLICT(tmdb_id) DO UPDATE SET
                        title_pl = excluded.title_pl,
                        original_title = excluded.original_title,
                        overview_pl = CASE WHEN excluded.overview_pl != '' THEN excluded.overview_pl ELSE movies.overview_pl END,
                        release_year = COALESCE(excluded.release_year, movies.release_year),
                        genres_json = CASE WHEN movies.genres_json = '[]' OR movies.genres_json IS NULL THEN excluded.genres_json ELSE movies.genres_json END,
                        poster_path = COALESCE(NULLIF(excluded.poster_path, ''), movies.poster_path),
                        backdrop_path = COALESCE(NULLIF(excluded.backdrop_path, ''), movies.backdrop_path),
                        tmdb_rating = excluded.tmdb_rating,
                        tmdb_votes = excluded.tmdb_votes,
                        popularity = excluded.popularity,
                        is_demo = 0,
                        updated_at = excluded.updated_at
                    """,
                    (
                        tid,
                        m.get("title") or m.get("original_title") or f"Film #{tid}",
                        m.get("original_title") or m.get("title") or "",
                        m.get("overview") or "",
                        year,
                        m.get("original_language") or "",
                        genres_json,
                        m.get("poster_path") or "",
                        m.get("backdrop_path") or "",
                        float(m.get("vote_average") or 0.0),
                        int(m.get("vote_count") or 0),
                        float(m.get("popularity") or 0.0),
                        now,
                    ),
                )

            # Deactivate stale offers for synced (provider, monetization) pairs and upsert active ones
            for slug in target_slugs:
                for mon in target_monetizations:
                    conn.execute(
                        "UPDATE availability SET is_active = 0 WHERE provider = ? AND monetization = ?",
                        (slug, mon),
                    )
            for (slug, mon), items in provider_offers.items():
                for m in items:
                    tid = int(m["id"])
                    conn.execute(
                        """
                        INSERT INTO availability (tmdb_id, provider, monetization, first_seen_at, last_seen_at, is_active)
                        VALUES (?, ?, ?, ?, ?, 1)
                        ON CONFLICT(tmdb_id, provider, monetization) DO UPDATE SET
                            last_seen_at = excluded.last_seen_at,
                            is_active = 1
                        """,
                        (tid, slug, mon, now, now),
                    )

        # Step 3: Enrich top most-voted un-enriched movies (runtime, credits, keywords, imdb_id)
        missing_candidates = [
            (tid, int(m.get("vote_count") or 0))
            for tid, m in all_discovered.items()
            if tid not in existing_detailed
        ]
        missing_candidates.sort(key=lambda x: x[1], reverse=True)
        if enrich_limit and enrich_limit > 0:
            to_enrich = [tid for tid, _ in missing_candidates[:enrich_limit]]
        else:
            to_enrich = [tid for tid, _ in missing_candidates]

        enriched = 0
        if to_enrich:
            sem = asyncio.Semaphore(20)
            batch_size = 100
            for start in range(0, len(to_enrich), batch_size):
                chunk = to_enrich[start : start + batch_size]
                details_list = await asyncio.gather(
                    *(fetch_movie_details(client, tid, sem) for tid in chunk)
                )
                with get_conn(db_path) as conn:
                    for det in details_list:
                        if not det:
                            continue
                        tid = int(det["id"])
                        genres = [g["name"] for g in det.get("genres", []) if g.get("name")]
                        kw_block = det.get("keywords") or {}
                        keywords = [k["name"] for k in kw_block.get("keywords", []) if k.get("name")]
                        credits = det.get("credits") or {}
                        directors = [
                            c["name"]
                            for c in credits.get("crew", [])
                            if c.get("job") == "Director" and c.get("name")
                        ]
                        cast = [
                            c["name"]
                            for c in (credits.get("cast") or [])[:8]
                            if c.get("name")
                        ]
                        ext = det.get("external_ids") or {}
                        imdb_id = ext.get("imdb_id") or det.get("imdb_id")
                        runtime = det.get("runtime") or None
                        overview = det.get("overview") or ""

                        conn.execute(
                            """
                            UPDATE movies SET
                                imdb_id = COALESCE(?, imdb_id),
                                overview_pl = CASE WHEN ? != '' THEN ? ELSE overview_pl END,
                                runtime = COALESCE(?, runtime),
                                genres_json = CASE WHEN ? != '[]' THEN ? ELSE genres_json END,
                                keywords_json = ?,
                                director = ?,
                                cast_json = ?,
                                details_fetched = 1,
                                updated_at = ?
                            WHERE tmdb_id = ?
                            """,
                            (
                                imdb_id,
                                overview,
                                overview,
                                runtime,
                                json.dumps(genres, ensure_ascii=False),
                                json.dumps(genres, ensure_ascii=False),
                                json.dumps(keywords, ensure_ascii=False),
                                ", ".join(directors[:2]),
                                json.dumps(cast, ensure_ascii=False),
                                now,
                                tid,
                            ),
                        )
                        recs_block = det.get("recommendations") or {}
                        store_recs(conn, tid, recs_block.get("results") or [], now)
                enriched += len(chunk)
                pct = int(55 + 35 * (enriched / len(to_enrich)))
                emit(
                    f"Dociąganie metadanych (obsada, słowa kluczowe, IMDb ID): {enriched}/{len(to_enrich)}",
                    pct,
                    100,
                )

        # Step 4: Join official IMDb ratings
        imdb_matched = 0
        if include_imdb:
            emit("Łączenie z oficjalną bazą ocen IMDb (title.ratings.tsv.gz)...", 92, 100)
            with get_conn(db_path) as conn:
                imdb_rows = conn.execute(
                    "SELECT tmdb_id, imdb_id FROM movies WHERE imdb_id IS NOT NULL AND imdb_id != ''"
                ).fetchall()
            imdb_to_tmdb = {r["imdb_id"]: int(r["tmdb_id"]) for r in imdb_rows}
            ratings_map = await load_imdb_ratings(client, set(imdb_to_tmdb.keys()))
            if ratings_map:
                with get_conn(db_path) as conn:
                    for imdb_id, (rating, votes) in ratings_map.items():
                        tid = imdb_to_tmdb.get(imdb_id)
                        if tid is not None:
                            conn.execute(
                                "UPDATE movies SET imdb_rating = ?, imdb_votes = ? WHERE tmdb_id = ?",
                                (rating, votes, tid),
                            )
                            imdb_matched += 1

    per_provider_counts: dict[str, dict[str, int]] = {}
    for (slug, mon), items in provider_offers.items():
        per_provider_counts.setdefault(slug, {})[mon] = len(items)

    summary = {
        "synced_at": now,
        "total_unique_movies": len(all_discovered),
        "newly_enriched": enriched,
        "remaining_to_enrich": max(0, len(missing_candidates) - enriched),
        "imdb_matched": imdb_matched,
        "per_provider_counts": per_provider_counts,
        "resolved_tmdb_ids": resolved_ids,
    }
    with get_conn(db_path) as conn:
        set_meta(conn, "last_sync", summary)
        set_meta(conn, "catalog_mode", "live_tmdb")

    emit("Synchronizacja zakończona!", 100, 100)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Synchronizuj polski katalog VOD (HBO Max, Prime, Netflix, Disney+, Apple TV, SkyShowtime — abonament + wypożyczenia) z TMDB + IMDb."
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("TMDB_TOKEN", ""),
        help="TMDB API Read Access Token (lub ustaw zmienną środowiskową TMDB_TOKEN).",
    )
    parser.add_argument(
        "--providers",
        nargs="*",
        default=None,
        help="Opcjonalna lista slugów platform (np. hbo_max prime_video netflix).",
    )
    parser.add_argument(
        "--monetization",
        nargs="*",
        default=["flatrate", "free", "rent", "buy"],
        help="Typy dostępności do pobrania (domyślnie: flatrate free rent buy).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Opcjonalny limit stron TMDB na platformę (np. 10 do szybkiego testu).",
    )
    parser.add_argument(
        "--enrich-limit",
        type=int,
        default=1800,
        help="Ile nowych topowych filmów wzbogacić o obsadę/reżysera/IMDb ID w jednym przebiegu (0 = wszystkie).",
    )
    parser.add_argument(
        "--no-imdb",
        action="store_true",
        help="Pomiń pobieranie pliku ocen IMDb.",
    )
    args = parser.parse_args()

    if not args.token:
        print(
            "BŁĄD: Podaj TMDB API Read Access Token przez --token lub zmienną TMDB_TOKEN.\n"
            "Darmowy token wygenerujesz po rejestracji na https://www.themoviedb.org/settings/api",
            file=sys.stderr,
        )
        sys.exit(1)

    def cli_progress(stage: str, done: int, total: int) -> None:
        print(f"[{done:3d}/{total}] {stage}", flush=True)

    summary = asyncio.run(
        run_sync(
            tmdb_token=args.token,
            selected_providers=args.providers,
            monetization_types=args.monetization,
            max_pages_per_provider=args.max_pages,
            enrich_limit=args.enrich_limit,
            include_imdb=not args.no_imdb,
            progress=cli_progress,
        )
    )
    print("\nGotowe! Podsumowanie:")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
