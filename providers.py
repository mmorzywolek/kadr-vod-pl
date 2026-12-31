"""Canonical definitions for Polish VOD streaming, free, and rental providers (14 platforms)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderSpec:
    slug: str
    label: str
    short_label: str
    # Subscription (flatrate) TMDB provider IDs in PL
    default_flatrate_ids: tuple[int, ...]
    flatrate_match_names: tuple[str, ...]
    # Free / ad-supported TMDB provider IDs in PL
    default_free_ids: tuple[int, ...]
    free_match_names: tuple[str, ...]
    # Rental/purchase (rent, buy) store TMDB provider IDs in PL
    default_store_ids: tuple[int, ...]
    store_match_names: tuple[str, ...]
    exclude_substrings: tuple[str, ...]
    search_url_template: str


MONETIZATION_LABELS: dict[str, str] = {
    "flatrate": "Abonament",
    "free": "Darmowe",
    "rent": "Wypożycz",
    "buy": "Kup",
}

MONETIZATION_TYPES: tuple[str, ...] = ("flatrate", "free", "rent", "buy")

PL_PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        slug="hbo_max",
        label="HBO Max",
        short_label="HBO Max",
        default_flatrate_ids=(1899,),
        flatrate_match_names=("hbo max", "max"),
        default_free_ids=(),
        free_match_names=(),
        default_store_ids=(),
        store_match_names=(),
        exclude_substrings=("amazon channel", "addon", "canal", "apple tv channel"),
        search_url_template="https://play.max.com/search?q={query}",
    ),
    ProviderSpec(
        slug="prime_video",
        label="Prime Video",
        short_label="Prime",
        default_flatrate_ids=(119,),
        flatrate_match_names=("amazon prime video", "prime video"),
        default_free_ids=(),
        free_match_names=(),
        default_store_ids=(10,),
        store_match_names=("amazon video",),
        exclude_substrings=("channel", "with ads", "freevee"),
        search_url_template="https://www.primevideo.com/search/ref=atv_nb_sr?phrase={query}",
    ),
    ProviderSpec(
        slug="netflix",
        label="Netflix",
        short_label="Netflix",
        default_flatrate_ids=(8,),
        flatrate_match_names=("netflix",),
        default_free_ids=(),
        free_match_names=(),
        default_store_ids=(),
        store_match_names=(),
        exclude_substrings=("basic with ads", "kids", "standard with ads"),
        search_url_template="https://www.netflix.com/search?q={query}",
    ),
    ProviderSpec(
        slug="disney_plus",
        label="Disney+",
        short_label="Disney+",
        default_flatrate_ids=(337,),
        flatrate_match_names=("disney plus", "disney+"),
        default_free_ids=(),
        free_match_names=(),
        default_store_ids=(),
        store_match_names=(),
        exclude_substrings=("channel",),
        search_url_template="https://www.disneyplus.com/search?q={query}",
    ),
    ProviderSpec(
        slug="apple_tv",
        label="Apple TV",
        short_label="Apple TV",
        default_flatrate_ids=(350,),
        flatrate_match_names=("apple tv+", "apple tv plus", "apple tv"),
        default_free_ids=(),
        free_match_names=(),
        default_store_ids=(2,),
        store_match_names=("apple tv store",),
        exclude_substrings=("channel",),
        search_url_template="https://tv.apple.com/pl/search?term={query}",
    ),
    ProviderSpec(
        slug="skyshowtime",
        label="SkyShowtime",
        short_label="SkyShowtime",
        default_flatrate_ids=(1773,),
        flatrate_match_names=("skyshowtime",),
        default_free_ids=(),
        free_match_names=(),
        default_store_ids=(),
        store_match_names=(),
        exclude_substrings=("channel",),
        search_url_template="https://www.skyshowtime.com/watch/search?q={query}",
    ),
    ProviderSpec(
        slug="tvp_vod",
        label="TVP VOD",
        short_label="TVP VOD",
        default_flatrate_ids=(2658,),
        flatrate_match_names=("tvp",),
        default_free_ids=(2658,),
        free_match_names=("tvp",),
        default_store_ids=(2658,),
        store_match_names=("tvp",),
        exclude_substrings=("channel",),
        search_url_template="https://vod.tvp.pl/szukaj?query={query}",
    ),
    ProviderSpec(
        slug="canal_plus",
        label="CANAL+",
        short_label="CANAL+",
        default_flatrate_ids=(2101,),
        flatrate_match_names=("canal+",),
        default_free_ids=(),
        free_match_names=(),
        default_store_ids=(2102,),
        store_match_names=("premiery canal+",),
        exclude_substrings=("channel",),
        search_url_template="https://www.canalplus.com/pl/szukaj?q={query}",
    ),
    ProviderSpec(
        slug="player",
        label="Player",
        short_label="Player",
        default_flatrate_ids=(505,),
        flatrate_match_names=("player",),
        default_free_ids=(505,),
        free_match_names=("player",),
        default_store_ids=(505,),
        store_match_names=("player",),
        exclude_substrings=("channel", "bbc", "iplayer", "video player"),
        search_url_template="https://player.pl/wyszukiwarka?query={query}",
    ),
    ProviderSpec(
        slug="polsat_box_go",
        label="Polsat Box Go",
        short_label="Polsat Box",
        default_flatrate_ids=(2363,),
        flatrate_match_names=("polsat box go",),
        default_free_ids=(),
        free_match_names=(),
        default_store_ids=(2363,),
        store_match_names=("polsat box go",),
        exclude_substrings=("channel",),
        search_url_template="https://polsatboxgo.pl/szukaj?q={query}",
    ),
    ProviderSpec(
        slug="cda_premium",
        label="CDA Premium",
        short_label="CDA",
        default_flatrate_ids=(2214,),
        flatrate_match_names=("cda premium",),
        default_free_ids=(),
        free_match_names=(),
        default_store_ids=(),
        store_match_names=(),
        exclude_substrings=("channel",),
        search_url_template="https://www.cda.pl/video/show/{query}",
    ),
    ProviderSpec(
        slug="rakuten_tv",
        label="Rakuten TV",
        short_label="Rakuten",
        default_flatrate_ids=(),
        flatrate_match_names=(),
        default_free_ids=(35,),
        free_match_names=("rakuten tv",),
        default_store_ids=(35,),
        store_match_names=("rakuten tv",),
        exclude_substrings=("channel",),
        search_url_template="https://www.rakuten.tv/pl/search?q={query}",
    ),
    ProviderSpec(
        slug="arte",
        label="Arte",
        short_label="Arte",
        default_flatrate_ids=(),
        flatrate_match_names=(),
        default_free_ids=(234,),
        free_match_names=("arte",),
        default_store_ids=(),
        store_match_names=(),
        exclude_substrings=("channel",),
        search_url_template="https://www.arte.tv/pl/search/?q={query}",
    ),
    ProviderSpec(
        slug="mubi",
        label="MUBI",
        short_label="MUBI",
        default_flatrate_ids=(11,),
        flatrate_match_names=("mubi",),
        default_free_ids=(),
        free_match_names=(),
        default_store_ids=(),
        store_match_names=(),
        exclude_substrings=("channel",),
        search_url_template="https://mubi.com/en/search/films?query={query}",
    ),
)

PROVIDER_BY_SLUG: dict[str, ProviderSpec] = {p.slug: p for p in PL_PROVIDERS}


def _name_matches(raw_name: str, candidates: tuple[str, ...]) -> bool:
    exact_names = {
        "max",
        "apple tv",
        "amazon video",
        "apple tv store",
        "tvp",
        "canal+",
        "premiery canal+",
        "player",
        "arte",
        "mubi",
    }
    for candidate in candidates:
        if candidate in exact_names:
            if raw_name == candidate:
                return True
        elif candidate in raw_name:
            return True
    return False


def resolve_tmdb_provider_ids(
    tmdb_providers_payload: list[dict],
) -> dict[str, dict[str, list[int]]]:
    """Map each canonical Polish provider slug to flatrate, free/ads, and store (rent/buy) TMDB IDs."""
    resolved: dict[str, dict[str, list[int]]] = {
        p.slug: {"flatrate": [], "free": [], "store": []} for p in PL_PROVIDERS
    }

    for item in tmdb_providers_payload:
        pid = item.get("provider_id")
        raw_name = (item.get("provider_name") or "").strip().lower()
        if not pid or not raw_name:
            continue

        for spec in PL_PROVIDERS:
            if any(ex in raw_name for ex in spec.exclude_substrings):
                continue
            if spec.flatrate_match_names and _name_matches(raw_name, spec.flatrate_match_names):
                if int(pid) not in resolved[spec.slug]["flatrate"]:
                    resolved[spec.slug]["flatrate"].append(int(pid))
            if spec.free_match_names and _name_matches(raw_name, spec.free_match_names):
                if int(pid) not in resolved[spec.slug]["free"]:
                    resolved[spec.slug]["free"].append(int(pid))
            if spec.store_match_names and _name_matches(raw_name, spec.store_match_names):
                if int(pid) not in resolved[spec.slug]["store"]:
                    resolved[spec.slug]["store"].append(int(pid))

    for spec in PL_PROVIDERS:
        if not resolved[spec.slug]["flatrate"] and spec.default_flatrate_ids:
            resolved[spec.slug]["flatrate"] = list(spec.default_flatrate_ids)
        if not resolved[spec.slug]["free"] and spec.default_free_ids:
            resolved[spec.slug]["free"] = list(spec.default_free_ids)
        if not resolved[spec.slug]["store"] and spec.default_store_ids:
            resolved[spec.slug]["store"] = list(spec.default_store_ids)

    return resolved
