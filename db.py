"""SQLite persistence layer for Kadr VOD (multi-user accounts, offers, and TMDB rec graph)."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DEFAULT_DB_PATH = Path(os.environ.get("VOD_RADAR_DB", Path(__file__).parent / "catalog.db"))
TV_ID_OFFSET = 100_000_000


def encode_media_id(raw_id: int, media_type: str = "movie") -> int:
    raw = int(raw_id)
    if media_type == "tv":
        return raw if raw >= TV_ID_OFFSET else TV_ID_OFFSET + raw
    return raw


def decode_media_id(tmdb_id: int, media_type: str | None = None) -> tuple[int, str]:
    tid = int(tmdb_id)
    if media_type == "tv" or tid >= TV_ID_OFFSET:
        return (tid - TV_ID_OFFSET if tid >= TV_ID_OFFSET else tid), "tv"
    return tid, "movie"

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    name TEXT DEFAULT '',
    password_hash TEXT DEFAULT '',
    google_sub TEXT UNIQUE,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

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
    media_type TEXT NOT NULL DEFAULT 'movie',
    tmdb_raw_id INTEGER,
    seasons_count INTEGER,
    episodes_count INTEGER,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_movies_imdb_id ON movies(imdb_id);
CREATE INDEX IF NOT EXISTS idx_movies_year ON movies(release_year);
CREATE INDEX IF NOT EXISTS idx_movies_media_type ON movies(media_type);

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
    user_id INTEGER NOT NULL,
    tmdb_id INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('loved', 'watched_ok', 'disliked', 'hidden', 'watchlist')),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, tmdb_id),
    FOREIGN KEY (tmdb_id) REFERENCES movies(tmdb_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_interactions_user_status
    ON interactions(user_id, status);

CREATE TABLE IF NOT EXISTS movie_recs (
    source_id INTEGER NOT NULL,
    target_id INTEGER NOT NULL,
    rank INTEGER NOT NULL,
    PRIMARY KEY (source_id, target_id)
);

CREATE TABLE IF NOT EXISTS rec_sources (
    tmdb_id INTEGER PRIMARY KEY,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS movie_deeplinks (
    tmdb_id INTEGER NOT NULL,
    provider TEXT NOT NULL,
    monetization TEXT NOT NULL,
    web_url TEXT DEFAULT '',
    tv_deeplink TEXT DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tmdb_id, provider, monetization)
);

CREATE TABLE IF NOT EXISTS deeplink_fetched (
    tmdb_id INTEGER PRIMARY KEY,
    fetched_at TEXT NOT NULL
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


def _migrate_interactions_if_needed(conn: sqlite3.Connection) -> None:
    """Upgrade legacy single-user interactions(tmdb_id) to multi-user interactions(user_id, tmdb_id)."""
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(interactions)").fetchall()]
    if not cols or "user_id" in cols:
        return
    conn.executescript(
        """
        CREATE TABLE interactions_new (
            user_id INTEGER NOT NULL,
            tmdb_id INTEGER NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('loved', 'watched_ok', 'disliked', 'hidden', 'watchlist')),
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, tmdb_id),
            FOREIGN KEY (tmdb_id) REFERENCES movies(tmdb_id) ON DELETE CASCADE
        );
        INSERT INTO interactions_new (user_id, tmdb_id, status, updated_at)
        SELECT 1, tmdb_id, status, updated_at FROM interactions;
        DROP TABLE interactions;
        ALTER TABLE interactions_new RENAME TO interactions;
        CREATE INDEX IF NOT EXISTS idx_interactions_user_status
            ON interactions(user_id, status);
        """
    )


def _migrate_movies_media_type(conn: sqlite3.Connection) -> None:
    """Add TV series columns to existing movies table without touching existing data."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(movies)").fetchall()}
    if not cols:
        return
    if "media_type" not in cols:
        conn.execute("ALTER TABLE movies ADD COLUMN media_type TEXT NOT NULL DEFAULT 'movie'")
    if "tmdb_raw_id" not in cols:
        conn.execute("ALTER TABLE movies ADD COLUMN tmdb_raw_id INTEGER")
    if "seasons_count" not in cols:
        conn.execute("ALTER TABLE movies ADD COLUMN seasons_count INTEGER")
    if "episodes_count" not in cols:
        conn.execute("ALTER TABLE movies ADD COLUMN episodes_count INTEGER")


def init_db(db_path: Path | None = None) -> None:
    with get_conn(db_path) as conn:
        # Check legacy interactions table BEFORE executescript tries to create an index on user_id
        tbl = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='interactions'"
        ).fetchone()
        if tbl:
            _migrate_interactions_if_needed(conn)
        mtbl = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='movies'"
        ).fetchone()
        if mtbl:
            _migrate_movies_media_type(conn)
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


# --- Users ---

def _row_to_user(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if not row:
        return None
    return {
        "id": int(row["id"]),
        "email": row["email"],
        "name": row["name"] or "",
        "password_hash": row["password_hash"] or "",
        "google_sub": row["google_sub"],
        "is_admin": bool(row["is_admin"]),
        "created_at": row["created_at"],
    }


def count_users(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
    return int(row["cnt"]) if row else 0


def get_user_by_id(conn: sqlite3.Connection, user_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _row_to_user(row)


def get_user_by_email(conn: sqlite3.Connection, email: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
    return _row_to_user(row)


def get_user_by_google_sub(conn: sqlite3.Connection, google_sub: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM users WHERE google_sub = ?", (google_sub,)).fetchone()
    return _row_to_user(row)


def create_user(
    conn: sqlite3.Connection,
    email: str,
    password_hash: str = "",
    name: str = "",
    google_sub: str | None = None,
) -> dict[str, Any]:
    clean_email = email.strip().lower()
    is_admin = 1 if count_users(conn) == 0 else 0
    now = utc_now_iso()
    cur = conn.execute(
        """
        INSERT INTO users (email, name, password_hash, google_sub, is_admin, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (clean_email, (name or "").strip(), password_hash, google_sub, is_admin, now),
    )
    user = get_user_by_id(conn, int(cur.lastrowid))
    assert user is not None
    return user


def link_google_sub(
    conn: sqlite3.Connection, user_id: int, google_sub: str, name: str = ""
) -> dict[str, Any] | None:
    conn.execute(
        """
        UPDATE users
        SET google_sub = ?,
            name = CASE WHEN name = '' AND ? != '' THEN ? ELSE name END
        WHERE id = ?
        """,
        (google_sub, name.strip(), name.strip(), user_id),
    )
    return get_user_by_id(conn, user_id)


# --- Recommendations graph ---

def store_recs(
    conn: sqlite3.Connection,
    source_id: int,
    results: list[dict[str, Any]],
    fetched_at: str,
) -> int:
    """Replace the TMDB "viewers also liked" edges for one source movie."""
    conn.execute("DELETE FROM movie_recs WHERE source_id = ?", (source_id,))
    count = 0
    for rank, item in enumerate(results[:20]):
        target = item.get("id")
        if not target or int(target) == int(source_id):
            continue
        conn.execute(
            "INSERT OR IGNORE INTO movie_recs(source_id, target_id, rank) VALUES (?, ?, ?)",
            (int(source_id), int(target), rank),
        )
        count += 1
    conn.execute(
        "INSERT INTO rec_sources(tmdb_id, fetched_at) VALUES (?, ?) "
        "ON CONFLICT(tmdb_id) DO UPDATE SET fetched_at = excluded.fetched_at",
        (int(source_id), fetched_at),
    )
    return count


def load_rec_edges(conn: sqlite3.Connection) -> dict[int, list[tuple[int, int]]]:
    edges: dict[int, list[tuple[int, int]]] = {}
    for r in conn.execute("SELECT source_id, target_id, rank FROM movie_recs").fetchall():
        edges.setdefault(int(r["source_id"]), []).append((int(r["target_id"]), int(r["rank"])))
    return edges


def missing_rec_sources(conn: sqlite3.Connection, tmdb_ids: list[int]) -> list[int]:
    if not tmdb_ids:
        return []
    fetched = {
        int(r["tmdb_id"])
        for r in conn.execute("SELECT tmdb_id FROM rec_sources").fetchall()
    }
    return [tid for tid in tmdb_ids if tid not in fetched]


# --- Direct VOD deep links cache ---

def load_movie_deeplinks(
    conn: sqlite3.Connection, tmdb_id: int
) -> tuple[dict[tuple[str, str], dict[str, str]], str | None]:
    meta = conn.execute(
        "SELECT fetched_at FROM deeplink_fetched WHERE tmdb_id = ?", (tmdb_id,)
    ).fetchone()
    fetched_at = meta["fetched_at"] if meta else None
    rows = conn.execute(
        "SELECT provider, monetization, web_url, tv_deeplink FROM movie_deeplinks WHERE tmdb_id = ?",
        (tmdb_id,),
    ).fetchall()
    links = {
        (r["provider"], r["monetization"]): {
            "web_url": r["web_url"] or "",
            "tv_deeplink": r["tv_deeplink"] or "",
        }
        for r in rows
    }
    return links, fetched_at


def store_movie_deeplinks(
    conn: sqlite3.Connection,
    tmdb_id: int,
    links: dict[tuple[str, str], dict[str, str]],
    fetched_at: str,
) -> None:
    conn.execute("DELETE FROM movie_deeplinks WHERE tmdb_id = ?", (tmdb_id,))
    for (provider, monetization), urls in links.items():
        conn.execute(
            """
            INSERT OR REPLACE INTO movie_deeplinks(tmdb_id, provider, monetization, web_url, tv_deeplink, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                int(tmdb_id),
                provider,
                monetization,
                urls.get("web_url") or "",
                urls.get("tv_deeplink") or "",
                fetched_at,
            ),
        )
    conn.execute(
        "INSERT INTO deeplink_fetched(tmdb_id, fetched_at) VALUES (?, ?) "
        "ON CONFLICT(tmdb_id) DO UPDATE SET fetched_at = excluded.fetched_at",
        (int(tmdb_id), fetched_at),
    )


# --- Catalog & Interactions ---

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

    row_keys = set(row.keys())
    media_type = (row["media_type"] if "media_type" in row_keys else "movie") or "movie"
    raw_id_col = row["tmdb_raw_id"] if "tmdb_raw_id" in row_keys else None
    raw_id, inferred_type = decode_media_id(int(row["tmdb_id"]), media_type)
    if raw_id_col is not None:
        raw_id = int(raw_id_col)
    seasons_count = row["seasons_count"] if "seasons_count" in row_keys else None
    episodes_count = row["episodes_count"] if "episodes_count" in row_keys else None

    return {
        "tmdb_id": row["tmdb_id"],
        "tmdb_raw_id": raw_id,
        "media_type": inferred_type,
        "seasons_count": int(seasons_count) if seasons_count is not None else None,
        "episodes_count": int(episodes_count) if episodes_count is not None else None,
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
    """Return all currently available movies in PL (shared across users) plus any off-VOD anchor movies."""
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

    anchor_ids = {
        int(r["tmdb_id"])
        for r in conn.execute("SELECT DISTINCT tmdb_id FROM interactions").fetchall()
    }
    needed_ids = set(offers_by_movie.keys()) | anchor_ids
    if not needed_ids:
        return []

    movie_rows = conn.execute(
        "SELECT * FROM movies WHERE tmdb_id IN ({})".format(
            ",".join(str(tid) for tid in needed_ids)
        )
    ).fetchall()

    catalog: list[dict[str, Any]] = []
    for row in movie_rows:
        tid = int(row["tmdb_id"])
        offers = offers_by_movie.get(tid, [])
        movie = row_to_movie_dict(row, offers=offers, interaction=None)
        movie["first_seen_at"] = first_seen_by_movie.get(tid, row["updated_at"])
        if not offers:
            movie["_anchor_only"] = True
        catalog.append(movie)

    return catalog


def load_user_interactions(conn: sqlite3.Connection, user_id: int) -> dict[int, str]:
    rows = conn.execute(
        "SELECT tmdb_id, status FROM interactions WHERE user_id = ?", (user_id,)
    ).fetchall()
    return {int(r["tmdb_id"]): r["status"] for r in rows}


def load_interacted_movies(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """Return all movies this user has interacted with (even if currently off-VOD)."""
    rows = conn.execute(
        """
        SELECT m.*, i.status AS interaction_status, i.updated_at AS interaction_updated_at
        FROM interactions i
        JOIN movies m ON m.tmdb_id = i.tmdb_id
        WHERE i.user_id = ?
        ORDER BY i.updated_at DESC
        """,
        (user_id,),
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
