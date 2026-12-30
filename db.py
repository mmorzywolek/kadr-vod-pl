"""SQLite persistence layer for VOD Radar PL (supports subscription, rent, and buy offers)."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DEFAULT_DB_PATH = Path(os.environ.get("VOD_RADAR_DB", Path(__file__).parent / "catalog.db"))

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS movies (
    tmdb_id INTEGER PRIMARY KEY,
    imdb_id TEXT,
    title_pl TEXT NOT NULL,
    original_title TEXT NOT NULL,
    overview_pl TEXT DEFAULT '',
    release_year INTEGER,
    runtime INTEGER,
    original_language TEXT DEFAULT '',
    genres_json TEXT DEFAULT '[]',
    keywords_json TEXT DEFAULT '[]',
    director TEXT DEFAULT '',
    cast_json TEXT DEFAULT '[]',
    moods_json TEXT DEFAULT '[]',
    poster_path TEXT DEFAULT '',
    backdrop_path TEXT DEFAULT '',
    tmdb_rating REAL DEFAULT 0.0,
    tmdb_votes INTEGER DEFAULT 0,
    imdb_rating REAL,
    imdb_votes INTEGER,
    popularity REAL DEFAULT 0.0,
    is_demo INTEGER DEFAULT 0,
    details_fetched INTEGER DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_movies_imdb_id ON movies(imdb_id);
CREATE INDEX IF NOT EXISTS idx_movies_year ON movies(release_year);

CREATE TABLE IF NOT EXISTS availability (
    tmdb_id INTEGER NOT NULL,
    provider TEXT NOT NULL,
    monetization TEXT NOT NULL DEFAULT 'flatrate',
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (tmdb_id, provider, monetization),
    FOREIGN KEY (tmdb_id) REFERENCES movies(tmdb_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_availability_provider_active
    ON availability(provider, monetization, is_active);

CREATE TABLE IF NOT EXISTS interactions (
    tmdb_id INTEGER PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('loved', 'watched_ok', 'disliked', 'hidden', 'watchlist')),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_db_path() -> Path:
    return Path(os.environ.get("VOD_RADAR_DB", str(DEFAULT_DB_PATH)))


@contextmanager
def get_conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(SCHEMA_SQL)


def set_meta(conn: sqlite3.Connection, key: str, value: Any) -> None:
    serialized = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    conn.execute(
        "INSERT INTO sync_meta(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, serialized),
    )


def get_meta(conn: sqlite3.Connection, key: str, default: Any = None) -> Any:
    row = conn.execute("SELECT value FROM sync_meta WHERE key = ?", (key,)).fetchone()
    if not row:
        return default
    raw = row["value"]
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return raw


def _offer_sort_key(offer: dict[str, str]) -> tuple[int, str]:
    order = {"flatrate": 0, "free": 1, "rent": 2, "buy": 3}
    return (order.get(offer["monetization"], 9), offer["provider"])


def row_to_movie_dict(
    row: sqlite3.Row,
    offers: list[dict[str, str]] | None = None,
    interaction: str | None = None,
) -> dict[str, Any]:
    imdb_rating = row["imdb_rating"]
    imdb_votes = row["imdb_votes"] or 0
    tmdb_rating = row["tmdb_rating"] or 0.0
    tmdb_votes = row["tmdb_votes"] or 0

    if imdb_rating is not None and imdb_votes >= 200:
        primary_rating = float(imdb_rating)
        primary_votes = int(imdb_votes)
        rating_source = "IMDb"
    else:
        primary_rating = float(tmdb_rating)
        primary_votes = int(tmdb_votes)
        rating_source = "TMDB"

    c_prior = 6.7
    m_min = 2500.0
    bayesian_score = (
        (primary_votes / (primary_votes + m_min)) * primary_rating
        + (m_min / (primary_votes + m_min)) * c_prior
        if primary_rating > 0
        else 5.0
    )

    sorted_offers = sorted(offers or [], key=_offer_sort_key)
    unique_providers = list(dict.fromkeys(o["provider"] for o in sorted_offers))
    unique_monetizations = list(dict.fromkeys(o["monetization"] for o in sorted_offers))

    return {
        "tmdb_id": row["tmdb_id"],
        "imdb_id": row["imdb_id"],
        "title_pl": row["title_pl"],
        "original_title": row["original_title"],
        "overview_pl": row["overview_pl"] or "",
        "release_year": row["release_year"],
        "runtime": row["runtime"],
        "original_language": row["original_language"] or "",
        "genres": json.loads(row["genres_json"] or "[]"),
        "keywords": json.loads(row["keywords_json"] or "[]"),
        "director": row["director"] or "",
        "cast": json.loads(row["cast_json"] or "[]"),
        "moods": json.loads(row["moods_json"] or "[]"),
        "poster_path": row["poster_path"] or "",
        "backdrop_path": row["backdrop_path"] or "",
        "tmdb_rating": round(float(tmdb_rating), 1),
        "tmdb_votes": int(tmdb_votes),
        "imdb_rating": round(float(imdb_rating), 1) if imdb_rating is not None else None,
        "imdb_votes": int(imdb_votes) if imdb_votes else None,
        "primary_rating": round(primary_rating, 1),
        "primary_votes": primary_votes,
        "rating_source": rating_source,
        "bayesian_score": round(bayesian_score, 3),
        "popularity": float(row["popularity"] or 0.0),
        "is_demo": bool(row["is_demo"]),
        "offers": sorted_offers,
        "providers": unique_providers,
        "monetizations": unique_monetizations,
        "interaction": interaction,
    }


def load_active_catalog(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all currently available movies in PL with their offers (flatrate/rent/buy) & user interaction."""
    avail_rows = conn.execute(
        "SELECT tmdb_id, provider, monetization, first_seen_at "
        "FROM availability WHERE is_active = 1"
    ).fetchall()
    offers_by_movie: dict[int, list[dict[str, str]]] = {}
    first_seen_by_movie: dict[int, str] = {}
    for r in avail_rows:
        tid = int(r["tmdb_id"])
        offers_by_movie.setdefault(tid, []).append(
            {"provider": r["provider"], "monetization": r["monetization"]}
        )
        existing = first_seen_by_movie.get(tid)
        if existing is None or r["first_seen_at"] > existing:
            first_seen_by_movie[tid] = r["first_seen_at"]

    if not offers_by_movie:
        return []

    inter_rows = conn.execute("SELECT tmdb_id, status, updated_at FROM interactions").fetchall()
    interactions = {int(r["tmdb_id"]): r["status"] for r in inter_rows}

    movie_rows = conn.execute(
        "SELECT * FROM movies WHERE tmdb_id IN ({})".format(
            ",".join(str(tid) for tid in offers_by_movie.keys())
        )
    ).fetchall()

    catalog: list[dict[str, Any]] = []
    for row in movie_rows:
        tid = int(row["tmdb_id"])
        movie = row_to_movie_dict(
            row,
            offers=offers_by_movie.get(tid, []),
            interaction=interactions.get(tid),
        )
        movie["first_seen_at"] = first_seen_by_movie.get(tid, row["updated_at"])
        catalog.append(movie)

    return catalog


def load_interacted_movies(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all movies the user has interacted with (even if currently off-VOD)."""
    rows = conn.execute(
        """
        SELECT m.*, i.status AS interaction_status, i.updated_at AS interaction_updated_at
        FROM interactions i
        JOIN movies m ON m.tmdb_id = i.tmdb_id
        ORDER BY i.updated_at DESC
        """
    ).fetchall()

    avail_rows = conn.execute(
        "SELECT tmdb_id, provider, monetization FROM availability WHERE is_active = 1"
    ).fetchall()
    offers_by_movie: dict[int, list[dict[str, str]]] = {}
    for r in avail_rows:
        offers_by_movie.setdefault(int(r["tmdb_id"]), []).append(
            {"provider": r["provider"], "monetization": r["monetization"]}
        )

    items: list[dict[str, Any]] = []
    for row in rows:
        tid = int(row["tmdb_id"])
        movie = row_to_movie_dict(
            row,
            offers=offers_by_movie.get(tid, []),
            interaction=row["interaction_status"],
        )
        movie["interaction_updated_at"] = row["interaction_updated_at"]
        items.append(movie)
    return items
