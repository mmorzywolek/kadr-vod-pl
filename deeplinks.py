"""On-demand direct VOD deep-link resolver (Web + Android TV intents) via JustWatch PL GraphQL."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from db import get_conn, load_movie_deeplinks, store_movie_deeplinks, utc_now_iso

logger = logging.getLogger(__name__)

JUSTWATCH_GRAPHQL_URL = "https://apis.justwatch.com/graphql"
CACHE_TTL_SECONDS = 7 * 24 * 3600  # 7 days

JW_QUERY = """
query ($s: String!, $c: Country!, $types: [ObjectType!]) {
  popularTitles(country: $c, first: 6, filter: {searchQuery: $s, objectTypes: $types}) {
    edges {
      node {
        content(country: $c, language: "pl") {
          title
          originalTitle
          originalReleaseYear
          externalIds { tmdbId imdbId }
        }
        offers(country: $c, platform: WEB) {
          monetizationType
          standardWebURL
          deeplinkURL(platform: ANDROID_TV)
          package { clearName technicalName }
        }
      }
    }
  }
}
"""

MONETIZATION_MAP: dict[str, str] = {
    "FLATRATE": "flatrate",
    "FREE": "free",
    "ADS": "free",
    "RENT": "rent",
    "BUY": "buy",
}


def _map_package_to_slug(technical_name: str, clear_name: str) -> str | None:
    tech = (technical_name or "").strip().lower()
    clear = (clear_name or "").strip().lower()
    combined = f"{tech} {clear}"

    if "channel" in combined and "prime" not in tech:
        return None

    exact_map = {
        "max": "hbo_max",
        "hbomax": "hbo_max",
        "amazonprimevideo": "prime_video",
        "amazon": "prime_video",
        "netflix": "netflix",
        "netflixstandardwithads": "netflix",
        "disneyplus": "disney_plus",
        "appletvplus": "apple_tv",
        "appletv": "apple_tv",
        "itunes": "apple_tv",
        "skyshowtime": "skyshowtime",
        "tvp": "tvp_vod",
        "canalplus": "canal_plus",
        "premierycanalplus": "canal_plus",
        "player": "player",
        "polsatboxgo": "polsat_box_go",
        "cdapremium": "cda_premium",
        "rakutentv": "rakuten_tv",
        "arte": "arte",
        "mubi": "mubi",
    }
    if tech in exact_map:
        return exact_map[tech]

    if "hbo" in clear or clear == "max":
        return "hbo_max"
    if "prime video" in clear or clear == "amazon video":
        return "prime_video"
    if "netflix" in clear:
        return "netflix"
    if "disney" in clear:
        return "disney_plus"
    if "apple tv" in clear:
        return "apple_tv"
    if "skyshowtime" in clear:
        return "skyshowtime"
    if "tvp" in clear:
        return "tvp_vod"
    if "canal+" in clear or "canal plus" in clear:
        return "canal_plus"
    if clear == "player" or "player.pl" in clear:
        return "player"
    if "polsat box" in clear:
        return "polsat_box_go"
    if "cda" in clear:
        return "cda_premium"
    if "rakuten" in clear:
        return "rakuten_tv"
    if clear == "arte":
        return "arte"
    if clear == "mubi":
        return "mubi"
    return None


def _pick_matching_node(
    edges: list[dict[str, Any]], movie: dict[str, Any]
) -> dict[str, Any] | None:
    target_tmdb = str(movie.get("tmdb_raw_id") or movie.get("tmdb_id") or "")
    target_imdb = (movie.get("imdb_id") or "").strip().lower()
    target_year = movie.get("release_year")
    target_titles = {
        (movie.get("title_pl") or "").strip().lower(),
        (movie.get("original_title") or "").strip().lower(),
    }
    target_titles.discard("")

    # Pass 1: exact external ID match (100% reliable)
    for edge in edges:
        node = edge.get("node") or {}
        content = node.get("content") or {}
        ext = content.get("externalIds") or {}
        if target_tmdb and str(ext.get("tmdbId") or "") == target_tmdb:
            return node
        if target_imdb and str(ext.get("imdbId") or "").strip().lower() == target_imdb:
            return node

    # Pass 2: exact title + release year match (±1 year)
    for edge in edges:
        node = edge.get("node") or {}
        content = node.get("content") or {}
        node_titles = {
            (content.get("title") or "").strip().lower(),
            (content.get("originalTitle") or "").strip().lower(),
        }
        node_year = content.get("originalReleaseYear")
        if node_titles & target_titles:
            if not target_year or not node_year or abs(int(node_year) - int(target_year)) <= 1:
                return node

    return None


def _is_cache_fresh(fetched_at: str | None) -> bool:
    if not fetched_at:
        return False
    try:
        dt = datetime.fromisoformat(fetched_at.replace("Z", "+00:00"))
        age = time.time() - dt.timestamp()
        return age < CACHE_TTL_SECONDS
    except Exception:
        return False


async def resolve_movie_deeplinks(
    movie: dict[str, Any],
) -> dict[tuple[str, str], dict[str, str]]:
    """Return {(provider_slug, monetization): {'web_url': ..., 'tv_deeplink': ...}} cached in SQLite."""
    tmdb_id = int(movie["tmdb_id"])

    with get_conn() as conn:
        cached_links, fetched_at = load_movie_deeplinks(conn, tmdb_id)
    if _is_cache_fresh(fetched_at):
        return cached_links

    search_terms = []
    for candidate in (movie.get("original_title"), movie.get("title_pl")):
        clean = (candidate or "").strip()
        if clean and clean not in search_terms:
            search_terms.append(clean)

    matched_node: dict[str, Any] | None = None
    jw_types = ["SHOW"] if movie.get("media_type") == "tv" else ["MOVIE"]
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            for term in search_terms:
                resp = await client.post(
                    JUSTWATCH_GRAPHQL_URL,
                    json={"query": JW_QUERY, "variables": {"s": term, "c": "PL", "types": jw_types}},
                    headers={"User-Agent": "Mozilla/5.0"},
                )
                if resp.status_code != 200:
                    continue
                edges = (
                    resp.json()
                    .get("data", {})
                    .get("popularTitles", {})
                    .get("edges", [])
                )
                matched_node = _pick_matching_node(edges, movie)
                if matched_node:
                    break
    except Exception as exc:
        logger.debug("JustWatch deep-link lookup failed for %s: %s", tmdb_id, exc)
        return cached_links

    resolved: dict[tuple[str, str], dict[str, str]] = {}
    if matched_node:
        for offer in matched_node.get("offers") or []:
            pkg = offer.get("package") or {}
            slug = _map_package_to_slug(
                pkg.get("technicalName") or "", pkg.get("clearName") or ""
            )
            mon = MONETIZATION_MAP.get((offer.get("monetizationType") or "").upper())
            if not slug or not mon:
                continue
            web_url = (offer.get("standardWebURL") or "").strip()
            tv_url = (offer.get("deeplinkURL") or "").strip()
            if not web_url and not tv_url:
                continue
            key = (slug, mon)
            existing = resolved.get(key)
            # Prefer an offer that has an Android TV intent deeplink
            if not existing or (tv_url and not existing.get("tv_deeplink")):
                resolved[key] = {"web_url": web_url, "tv_deeplink": tv_url}

    now = utc_now_iso()
    with get_conn() as conn:
        store_movie_deeplinks(conn, tmdb_id, resolved, now)

    return resolved


def apply_deeplinks_to_movie(
    movie: dict[str, Any],
    deeplinks: dict[tuple[str, str], dict[str, str]],
) -> dict[str, Any]:
    """Upgrade provider_links on a movie dict with direct web URLs and Android TV intent URIs."""
    if not deeplinks:
        return movie

    # Also build per-provider fallback (e.g. if flatrate/rent share the same detail page)
    by_slug: dict[str, dict[str, str]] = {}
    for (slug, _mon), urls in deeplinks.items():
        cur = by_slug.get(slug)
        if not cur or (urls.get("tv_deeplink") and not cur.get("tv_deeplink")):
            by_slug[slug] = urls

    upgraded_links = []
    for link in movie.get("provider_links") or []:
        item = dict(link)
        slug = item["slug"]
        mon = item["monetization"]
        match = deeplinks.get((slug, mon)) or by_slug.get(slug)
        if match:
            if match.get("web_url"):
                item["url"] = match["web_url"]
                item["is_direct"] = True
            if match.get("tv_deeplink"):
                item["tv_url"] = match["tv_deeplink"]
                item["is_direct"] = True
        upgraded_links.append(item)

    movie["provider_links"] = upgraded_links
    return movie
