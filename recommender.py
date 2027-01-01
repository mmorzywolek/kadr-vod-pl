"""Fast local Discovery & explainable Recommender engine built on NumPy."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

import numpy as np

from deeplinks import build_android_tv_intent
from providers import MONETIZATION_LABELS, PL_PROVIDERS, PROVIDER_BY_SLUG

TOKEN_RE = re.compile(r"[a-zA-ZąćęłńóśźżĄĆĘŁŃÓŚŹŻ0-9]{2,}")

_PL_FOLD_TABLE = str.maketrans(
    "ąćęłńóśźżĄĆĘŁŃÓŚŹŻōūéèêáàâíìîúùûüöäñç",
    "acelnoszzacelnoszzoueeeaaaiiiuuuooanc",
)


def _fold_pl(text: str) -> str:
    return (text or "").lower().translate(_PL_FOLD_TABLE)


DEFAULT_SEARCH_SUGGESTIONS: list[str] = [
    "mroczny kryminał",
    "plot twist",
    "sci-fi",
    "kameralny",
    "komedia",
    "polski",
    "Christopher Nolan",
    "Denis Villeneuve",
    "satyra",
    "wojenny",
]

STOP_WORDS = {
    # Polish
    "i", "w", "z", "na", "do", "od", "po", "za", "o", "ze", "się", "sie", "nie",
    "to", "jest", "są", "sa", "jak", "że", "ze", "dla", "przez", "przy", "bez",
    "ale", "lub", "czy", "oraz", "jego", "jej", "ich", "ten", "ta", "te", "tym",
    "który", "która", "które", "których", "gdy", "kiedy", "gdzie", "podczas",
    "swoją", "swoje", "swój", "swoich", "by", "aby", "jako", "tylko", "już",
    "film", "filmy", "historia", "opowieść", "życie", "świat",
    # English
    "the", "and", "of", "to", "in", "a", "is", "for", "on", "with", "as", "by",
    "at", "from", "an", "into", "about", "after", "their", "his", "her", "who",
    "that", "this", "it", "be", "are", "was", "were", "movie", "story",
}

# Bilingual mood/vibe expansion so Polish queries match English TMDB keywords & vice versa
VIBE_SYNONYMS: dict[str, list[str]] = {
    "mroczny": ["dark", "noir", "grim", "thriller", "kryminał", "deszczowy", "serial", "killer"],
    "deszczowy": ["rainy", "noir", "dark", "mroczny", "investigation", "detective"],
    "kryminał": ["crime", "detective", "investigation", "murder", "śledztwo", "thriller"],
    "śledztwo": ["investigation", "detective", "crime", "mystery", "tajemnica", "murder"],
    "kameralny": ["minimalist", "single", "location", "character", "study", "indie", "subtle", "intimate"],
    "kosmos": ["space", "planet", "black", "hole", "sci", "fi", "astronaut"],
    "scifi": ["sci", "fi", "science", "fiction", "space", "artificial", "intelligence", "time"],
    "twist": ["plot", "twist", "mind", "bending", "mystery", "whodunit", "surprise"],
    "zagadka": ["whodunit", "mystery", "tajemnica", "detective", "twist"],
    "lekki": ["fun", "witty", "komedia", "comedy", "heartwarming", "rozrywkowy"],
    "ciepły": ["heartwarming", "kindness", "friendship", "family", "coming", "age"],
    "wzruszający": ["heartwarming", "grief", "melancholic", "melancholijny", "family", "dramat"],
    "melancholijny": ["melancholic", "bittersweet", "nostalgia", "subtle", "poetycki", "gorzko"],
    "europejski": ["french", "danish", "german", "polish", "ireland", "europe", "indie"],
    "polski": ["polish", "pl", "poland", "lang_pl"],
    "koreański": ["korean", "ko", "lang_ko", "seoul"],
    "japoński": ["japanese", "ja", "lang_ja", "tokyo"],
    "krótki": ["short", "tight", "pacing", "krótki"],
    "psychologiczny": ["psychological", "mind", "obsession", "paranoia", "manipulation", "thriller"],
    "wojenny": ["war", "world", "soldier", "trenches", "survival", "historyczny"],
    "muzyczny": ["music", "jazz", "drummer", "musician", "muzyczny"],
    "satyra": ["satire", "dark", "comedy", "czarny", "humor", "class"],
    "spokojny": ["calm", "mindfulness", "contemplative", "kontemplacyjny", "slow", "burn", "solitude"],
    "powolny": ["slow", "burn", "atmospheric", "klimatyczny", "kontemplacyjny"],
    "akcja": ["action", "akcja", "chase", "revenge", "survival", "energetic"],
    "klasyk": ["classic", "cult", "kultowy", "klasyk"],
}


def _normalize_token(tok: str) -> str:
    t = tok.lower()
    # Lightweight Polish/English suffix trim for better recall without external libs
    if len(t) > 6:
        for suf in ("owych", "owego", "iami", "ości", "enia", "anie", "ing", "tion", "ment"):
            if t.endswith(suf) and len(t) - len(suf) >= 4:
                return t[: -len(suf)]
    return t


def _tokenize_text(text: str) -> list[str]:
    if not text:
        return []
    tokens = []
    for raw in TOKEN_RE.findall(text.lower()):
        if raw in STOP_WORDS:
            continue
        tokens.append(_normalize_token(raw))
    return tokens


def _movie_weighted_terms(movie: dict[str, Any]) -> Counter[str]:
    """Extract multi-field weighted terms for content similarity & vibe matching."""
    terms: Counter[str] = Counter()

    def add_phrase(prefix: str, text: str, weight: float, also_raw: bool = True) -> None:
        clean = (text or "").strip().lower()
        if not clean:
            return
        if prefix:
            terms[f"{prefix}:{clean}"] += weight
        if also_raw:
            for tok in _tokenize_text(clean):
                terms[tok] += weight * 0.55

    for g in movie.get("genres") or []:
        add_phrase("genre", g, 3.0)

    director = movie.get("director") or ""
    if director:
        for d in director.split(","):
            add_phrase("dir", d, 2.8, also_raw=True)

    for kw in movie.get("keywords") or []:
        add_phrase("kw", kw, 2.4)

    for mood in movie.get("moods") or []:
        add_phrase("mood", mood, 2.4)

    for actor in (movie.get("cast") or [])[:5]:
        add_phrase("cast", actor, 1.5, also_raw=True)

    lang = (movie.get("original_language") or "").lower()
    if lang:
        terms[f"lang:{lang}"] += 1.1

    year = movie.get("release_year")
    if year:
        decade = (int(year) // 10) * 10
        terms[f"decade:{decade}"] += 0.9

    runtime = movie.get("runtime")
    if runtime:
        if runtime <= 100:
            terms["pace:short"] += 0.7
            terms["krótki"] += 0.7
        elif runtime >= 150:
            terms["pace:epic"] += 0.6

    for tok in _tokenize_text(movie.get("overview_pl") or ""):
        terms[tok] += 1.0

    for tok in _tokenize_text(movie.get("title_pl") or ""):
        terms[tok] += 1.4
    for tok in _tokenize_text(movie.get("original_title") or ""):
        terms[tok] += 1.2

    return terms


MIN_LOVED = 3

# Meta labels that describe availability or fame, not taste
NON_TASTE_MOODS = {"ukryta perełka", "nowość", "krótki", "klasyk", "kultowy"}

TASTE_QUOTAS = {"genre": 64, "mood": 256, "dir": 600, "kw": 800, "cast": 200}


def _movie_taste_terms(movie: dict[str, Any]) -> Counter[str]:
    """Structured taste features only: no language, decade or plot words."""
    terms: Counter[str] = Counter()
    for g in movie.get("genres") or []:
        g = g.strip().lower()
        if g:
            terms[f"genre:{g}"] += 1.0
    for d in (movie.get("director") or "").split(","):
        d = d.strip().lower()
        if d:
            terms[f"dir:{d}"] += 3.0
    for kw in movie.get("keywords") or []:
        k = kw.strip().lower()
        if k:
            terms[f"kw:{k}"] += 2.0
    for mood in movie.get("moods") or []:
        md = mood.strip().lower()
        if md and md not in NON_TASTE_MOODS:
            terms[f"mood:{md}"] += 2.0
    for actor in (movie.get("cast") or [])[:5]:
        a = actor.strip().lower()
        if a:
            terms[f"cast:{a}"] += 1.2
    return terms


def _graph_weight(rank: int) -> float:
    return max(0.05, 1.0 - rank / 25.0)


class CatalogEngine:
    """In-memory vectorized index over the active Polish VOD catalog."""

    def __init__(
        self,
        movies: list[dict[str, Any]],
        rec_edges: dict[int, list[tuple[int, int]]] | None = None,
    ) -> None:
        self.movies = movies
        self.id_to_idx: dict[int, int] = {m["tmdb_id"]: i for i, m in enumerate(movies)}
        self.rec_edges = rec_edges or {}
        self.vocab: dict[str, int] = {}
        self.idf: np.ndarray = np.zeros(0, dtype=np.float32)
        self.matrix: np.ndarray = np.zeros((0, 0), dtype=np.float32)
        self.taste_matrix: np.ndarray = np.zeros((len(movies), 1), dtype=np.float32)
        self.order_by_rating: list[int] = []
        self.order_by_new: list[int] = []
        self.order_by_triage: list[int] = []
        self.people_by_popularity: list[tuple[str, str, tuple[str, ...]]] = []
        self.quality_vec: np.ndarray = np.zeros(len(movies), dtype=np.float32)
        self.catalog_stats: dict[str, Any] = {}
        self._build_fast_indexes()
        self._build_index()
        self._build_taste_index()

    def _build_fast_indexes(self) -> None:
        genres_count: dict[str, int] = {}
        providers_count: dict[str, int] = {p.slug: 0 for p in PL_PROVIDERS}
        monetization_count: dict[str, int] = {"flatrate": 0, "free": 0, "rent": 0, "buy": 0}
        media_type_count: dict[str, int] = {"movie": 0, "tv": 0}
        people_scores: dict[str, float] = {}
        people_labels: dict[str, str] = {}
        active_indices: list[int] = []
        qual = np.zeros(len(self.movies), dtype=np.float32)

        for idx, m in enumerate(self.movies):
            qual[idx] = max(0.0, min(1.0, (m["bayesian_score"] - 5.5) / 3.5))
            if m.get("_anchor_only"):
                continue
            active_indices.append(idx)
            mt = m.get("media_type") or "movie"
            media_type_count[mt] = media_type_count.get(mt, 0) + 1
            for g in m.get("genres") or []:
                genres_count[g] = genres_count.get(g, 0) + 1
            for p in m.get("providers") or []:
                if p in providers_count:
                    providers_count[p] += 1
            for mon in m.get("monetizations") or []:
                if mon in monetization_count:
                    monetization_count[mon] += 1

            vis = math.log1p(m.get("primary_votes", 0)) * 0.7 + math.log1p(m.get("popularity", 0.0)) * 0.3
            director = m.get("director") or ""
            if director:
                for d in director.split(","):
                    d_clean = d.strip()
                    if len(d_clean) >= 3:
                        d_key = _fold_pl(d_clean)
                        people_scores[d_key] = people_scores.get(d_key, 0.0) + vis * 1.15
                        people_labels.setdefault(d_key, d_clean)
            for pos, actor in enumerate((m.get("cast") or [])[:6]):
                a_clean = (actor or "").strip()
                if len(a_clean) >= 3:
                    a_key = _fold_pl(a_clean)
                    w = 1.0 if pos < 3 else 0.5
                    people_scores[a_key] = people_scores.get(a_key, 0.0) + vis * w
                    people_labels.setdefault(a_key, a_clean)

        self.people_by_popularity = [
            (people_labels[k], k, tuple(k.split()))
            for k, _ in sorted(people_scores.items(), key=lambda kv: kv[1], reverse=True)
        ]

        self.quality_vec = qual
        self.order_by_rating = sorted(
            active_indices,
            key=lambda i: self.movies[i]["bayesian_score"],
            reverse=True,
        )
        self.order_by_new = sorted(
            active_indices,
            key=lambda i: (self.movies[i].get("release_year") or 2000) * 0.02
            + self.movies[i]["bayesian_score"] * 0.25,
            reverse=True,
        )
        self.order_by_triage = sorted(
            active_indices,
            key=lambda i: math.log1p(self.movies[i].get("primary_votes", 0)) * 0.65
            + math.log1p(self.movies[i].get("popularity", 0.0)) * 0.35,
            reverse=True,
        )
        self.catalog_stats = {
            "total_active": len(active_indices),
            "genres": sorted(genres_count.keys(), key=lambda g: (-genres_count[g], g)),
            "providers_count": providers_count,
            "monetization_count": monetization_count,
            "media_types": media_type_count,
        }

    def _build_taste_index(self) -> None:
        n = len(self.movies)
        if n == 0:
            return
        docs = [_movie_taste_terms(m) for m in self.movies]
        df: Counter[str] = Counter()
        for d in docs:
            df.update(d.keys())

        # A feature shared by fewer than 2 films cannot connect anything
        by_prefix: dict[str, list[str]] = {}
        for term, freq in df.items():
            if freq < 2:
                continue
            by_prefix.setdefault(term.split(":", 1)[0], []).append(term)
        selected: list[str] = []
        for prefix, quota in TASTE_QUOTAS.items():
            terms = sorted(by_prefix.get(prefix, []), key=lambda t: (-df[t], t))
            selected.extend(terms[:quota])
        if not selected:
            return

        vocab = {t: i for i, t in enumerate(selected)}
        mat = np.zeros((n, len(vocab)), dtype=np.float32)
        for row, d in enumerate(docs):
            for term, weight in d.items():
                col = vocab.get(term)
                if col is not None:
                    mat[row, col] = weight * (math.log((1.0 + n) / (1.0 + df[term])) + 1.0)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self.taste_matrix = mat / norms

    def _build_index(self) -> None:
        n = len(self.movies)
        if n == 0:
            return

        doc_terms = [_movie_weighted_terms(m) for m in self.movies]
        df: Counter[str] = Counter()
        for terms in doc_terms:
            for term in terms.keys():
                df[term] += 1

        max_vocab = 2048
        min_df = 2 if n > 200 else 1

        # Prioritize structured cinema metadata (genres, directors, keywords, moods, languages, decades)
        scored_terms: list[tuple[int, int, str]] = []
        for term, freq in df.items():
            is_structured = term.startswith(("genre:", "dir:", "kw:", "mood:", "lang:", "decade:", "pace:"))
            if n > 20 and freq > n * 0.85 and not is_structured:
                continue
            if freq < min_df and not term.startswith(("genre:", "lang:", "decade:")):
                continue
            priority = 2 if term.startswith(("genre:", "mood:", "lang:", "decade:", "pace:")) else (1 if is_structured else 0)
            scored_terms.append((priority, freq, term))

        scored_terms.sort(key=lambda x: (-x[0], -x[1], x[2]))
        vocab: dict[str, int] = {term: i for i, (_, _, term) in enumerate(scored_terms[:max_vocab])}

        v = len(vocab)
        if v == 0:
            return

        idf = np.zeros(v, dtype=np.float32)
        for term, col in vocab.items():
            idf[col] = math.log((1.0 + n) / (1.0 + df[term])) + 1.0

        mat = np.zeros((n, v), dtype=np.float32)
        for row_idx, terms in enumerate(doc_terms):
            for term, weight in terms.items():
                col = vocab.get(term)
                if col is not None:
                    mat[row_idx, col] = math.log1p(weight) * idf[col]

        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        mat = mat / norms

        self.vocab = vocab
        self.idf = idf
        self.matrix = mat

    def _vectorize_query(self, query: str) -> np.ndarray | None:
        if not query or not self.vocab:
            return None

        raw_tokens = TOKEN_RE.findall(query.lower())
        expanded: list[str] = []
        for raw in raw_tokens:
            if raw in STOP_WORDS:
                continue
            expanded.append(_normalize_token(raw))
            if raw in VIBE_SYNONYMS:
                for syn in VIBE_SYNONYMS[raw]:
                    expanded.append(_normalize_token(syn))
            # Check prefix matches in VIBE_SYNONYMS for Polish inflections (e.g. "mrocznego" -> "mroczny")
            for key, syns in VIBE_SYNONYMS.items():
                if len(raw) >= 5 and len(key) >= 5 and raw[:5] == key[:5]:
                    for syn in syns:
                        expanded.append(_normalize_token(syn))

        vec = np.zeros(len(self.vocab), dtype=np.float32)
        q_lower = query.lower().strip()

        # Direct phrase bonus for genres/directors/moods/keywords
        for prefix in ("genre", "dir", "kw", "mood"):
            col = self.vocab.get(f"{prefix}:{q_lower}")
            if col is not None:
                vec[col] += 3.0 * self.idf[col]

        for tok in expanded:
            col = self.vocab.get(tok)
            if col is not None:
                vec[col] += 1.0 * self.idf[col]
            for prefix in ("genre", "mood", "kw"):
                pcol = self.vocab.get(f"{prefix}:{tok}")
                if pcol is not None:
                    vec[pcol] += 1.6 * self.idf[pcol]

        norm = float(np.linalg.norm(vec))
        if norm == 0.0:
            return None
        return vec / norm

    def _shared_traits(self, a: dict[str, Any], b: dict[str, Any]) -> list[str]:
        """Most specific shared features first: director, then mood/keyword, genre last."""
        traits: list[str] = []
        a_dirs = [d.strip() for d in (a.get("director") or "").split(",") if d.strip()]
        b_dirs = {d.strip() for d in (b.get("director") or "").split(",") if d.strip()}
        shared_dirs = [d for d in a_dirs if d in b_dirs]
        if shared_dirs:
            traits.append(f"reż. {shared_dirs[0]}")
        b_moods = set(b.get("moods") or [])
        shared_moods = [
            m for m in (a.get("moods") or [])
            if m in b_moods and m.lower() not in NON_TASTE_MOODS
        ]
        b_kw = set(b.get("keywords") or [])
        shared_kw = [k for k in (a.get("keywords") or []) if k in b_kw]
        for t in shared_moods + shared_kw:
            if len(traits) >= 2:
                break
            t_low = t.lower()
            if any(t_low in x.lower() or x.lower() in t_low for x in traits):
                continue
            traits.append(t)
        if not traits:
            b_genres = set(b.get("genres") or [])
            traits.extend([g for g in (a.get("genres") or []) if g in b_genres][:1])
        return traits[:2]

    def _attach_links(
        self, movie: dict[str, Any], interaction: str | None = None
    ) -> dict[str, Any]:
        enriched = dict(movie)
        if interaction is not None or "interaction" not in enriched:
            enriched["interaction"] = interaction
        else:
            enriched["interaction"] = None
        raw_query = (movie.get("title_pl") or movie.get("original_title") or "").strip()
        query = raw_query.replace(" ", "%20")
        offers = movie.get("offers") or [
            {"provider": slug, "monetization": "flatrate"}
            for slug in (movie.get("providers") or [])
        ]
        # Collapse rent+buy on same provider if flatrate is absent, keeping flatrate > rent > buy clarity
        seen_keys: set[tuple[str, str]] = set()
        links = []
        for offer in offers:
            slug = offer["provider"]
            mon = offer["monetization"]
            if (slug, mon) in seen_keys:
                continue
            seen_keys.add((slug, mon))
            spec = PROVIDER_BY_SLUG.get(slug)
            if spec:
                link_entry: dict[str, Any] = {
                    "slug": spec.slug,
                    "label": spec.label,
                    "short_label": spec.short_label,
                    "monetization": mon,
                    "monetization_label": MONETIZATION_LABELS.get(mon, mon),
                    "url": spec.search_url_template.format(query=query),
                }
                tv_url = build_android_tv_intent(spec.slug, web_url="", query=raw_query)
                if tv_url:
                    link_entry["tv_url"] = tv_url
                links.append(link_entry)
        enriched["provider_links"] = links
        raw_id = movie.get("tmdb_raw_id") or movie["tmdb_id"]
        tmdb_kind = "tv" if movie.get("media_type") == "tv" else "movie"
        enriched["tmdb_url"] = f"https://www.themoviedb.org/{tmdb_kind}/{raw_id}?language=pl-PL"
        if movie.get("imdb_id"):
            enriched["imdb_url"] = f"https://www.imdb.com/title/{movie['imdb_id']}/"
        else:
            enriched["imdb_url"] = None
        return enriched

    def _passes_filters(
        self,
        movie: dict[str, Any],
        providers: set[str] | None = None,
        monetizations: set[str] | None = None,
        media_type: str | None = None,
        genre: str | None = None,
        min_rating: float | None = None,
        max_runtime: int | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        include_interacted: bool = False,
        interaction: str | None = None,
    ) -> bool:
        if movie.get("_anchor_only"):
            return False
        if not include_interacted and interaction in ("loved", "watched_ok", "disliked", "hidden"):
            return False
        if media_type and media_type != "all":
            if (movie.get("media_type") or "movie") != media_type:
                return False
        if providers or monetizations:
            offers = movie.get("offers") or [
                {"provider": p, "monetization": "flatrate"}
                for p in (movie.get("providers") or [])
            ]
            matched_offer = any(
                (not providers or o["provider"] in providers)
                and (not monetizations or o["monetization"] in monetizations)
                for o in offers
            )
            if not matched_offer:
                return False
        if genre:
            if genre.lower() not in [g.lower() for g in (movie.get("genres") or [])]:
                return False
        if min_rating is not None and movie.get("primary_rating", 0.0) < min_rating:
            return False
        if max_runtime is not None:
            rt = movie.get("runtime")
            if rt is None or rt > max_runtime:
                return False
        year = movie.get("release_year")
        if year_from is not None and (year is None or year < year_from):
            return False
        if year_to is not None and (year is None or year > year_to):
            return False
        return True

    def discover(
        self,
        preset: str = "top_unwatched",
        providers: list[str] | None = None,
        monetizations: list[str] | None = None,
        media_type: str | None = None,
        genre: str | None = None,
        min_rating: float | None = None,
        max_runtime: int | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        query: str | None = None,
        include_interacted: bool = False,
        limit: int = 36,
        offset: int = 0,
        user_interactions: dict[int, str] | None = None,
    ) -> dict[str, Any]:
        """Run Discovery or Vibe Search over the catalog."""
        interactions = user_interactions or {}
        q_clean = (query or "").strip()

        if preset == "for_you" and not q_clean:
            return self.recommend_for_user(
                providers=providers,
                monetizations=monetizations,
                media_type=media_type,
                genre=genre,
                min_rating=min_rating,
                max_runtime=max_runtime,
                year_from=year_from,
                year_to=year_to,
                limit=limit,
                offset=offset,
                user_interactions=interactions,
            )

        prov_set = set(providers) if providers else None
        mon_set = set(monetizations) if monetizations else None
        effective_max_runtime = max_runtime
        if preset == "short_tonight" and effective_max_runtime is None:
            effective_max_runtime = 60 if media_type == "tv" else 105

        # Fast path: pre-sorted presets without search query (early exit after offset + limit + 1!)
        if not q_clean and preset in ("top_unwatched", "short_tonight", "new_arrivals"):
            order = self.order_by_new if preset == "new_arrivals" else self.order_by_rating
            need = offset + limit + 1
            matched: list[int] = []
            for idx in order:
                m = self.movies[idx]
                if not self._passes_filters(
                    m,
                    providers=prov_set,
                    monetizations=mon_set,
                    media_type=media_type,
                    genre=genre,
                    min_rating=min_rating,
                    max_runtime=effective_max_runtime,
                    year_from=year_from,
                    year_to=year_to,
                    include_interacted=include_interacted,
                    interaction=interactions.get(m["tmdb_id"]),
                ):
                    continue
                matched.append(idx)
                if len(matched) >= need:
                    break
            has_more = len(matched) > offset + limit
            page = matched[offset : offset + limit]
            items = []
            for idx in page:
                m = self.movies[idx]
                item = self._attach_links(m, interaction=interactions.get(m["tmdb_id"]))
                item["reasons"] = []
                items.append(item)
            return {
                "preset": preset,
                "has_more": has_more,
                "total": len(page) + offset + (1 if has_more else 0),
                "items": items,
            }

        candidates: list[tuple[int, dict[str, Any]]] = []
        for idx in self.order_by_rating:
            m = self.movies[idx]
            if not self._passes_filters(
                m,
                providers=prov_set,
                monetizations=mon_set,
                media_type=media_type,
                genre=genre,
                min_rating=min_rating,
                max_runtime=effective_max_runtime,
                year_from=year_from,
                year_to=year_to,
                include_interacted=include_interacted,
                interaction=interactions.get(m["tmdb_id"]),
            ):
                continue
            if preset == "hidden_gems":
                rating = m.get("primary_rating", 0.0)
                votes = m.get("primary_votes", 0)
                genres_l = {g.lower() for g in (m.get("genres") or [])}
                if not genre and ("dokumentalny" in genres_l and "muzyczny" in genres_l):
                    continue
                if m.get("rating_source") == "IMDb":
                    if rating < 7.2 or votes < 3000 or votes > 300000:
                        continue
                else:
                    if rating < 7.4 or votes < 400 or votes > 5000:
                        continue
            candidates.append((idx, m))

        if q_clean:
            q_vec = self._vectorize_query(q_clean)
            q_lower = q_clean.lower()
            q_folded = _fold_pl(q_clean)
            all_sims = (self.matrix @ q_vec) if (q_vec is not None and self.matrix.shape[0] > 0) else None
            words = [w for w in TOKEN_RE.findall(q_folded) if w not in STOP_WORDS]
            scored: list[tuple[float, int, float]] = []
            for idx, m in candidates:
                sem = float(all_sims[idx]) if all_sims is not None else 0.0
                lex = 0.0
                title_hay = _fold_pl(f"{m['title_pl']} {m['original_title']} {m['director']} {' '.join(m['cast'])}")
                meta_hay = _fold_pl(f"{m['overview_pl']} {' '.join(m['genres'])} {' '.join(m['keywords'])} {' '.join(m['moods'])}")
                if q_folded in title_hay:
                    lex += 0.95
                elif q_folded in meta_hay:
                    lex += 0.45
                elif words:
                    hits = sum(1 for w in words if w in title_hay or w in meta_hay)
                    lex += 0.35 * (hits / len(words))

                relevance = 0.65 * sem + 0.35 * lex
                if relevance > 0.08:
                    quality_norm = float(self.quality_vec[idx])
                    rank_score = (
                        (1.2 + relevance)
                        if q_folded in title_hay
                        else (0.64 * relevance + 0.36 * quality_norm)
                    )
                    scored.append((rank_score, idx, relevance))

            scored.sort(key=lambda x: x[0], reverse=True)
            page = scored[offset : offset + limit]
            items = []
            for _, idx, relevance in page:
                m = self.movies[idx]
                item = self._attach_links(m, interaction=interactions.get(m["tmdb_id"]))
                item["match_score"] = round(min(99.0, relevance * 140.0), 0)
                item["reasons"] = []
                items.append(item)
            return {
                "preset": "vibe_search",
                "has_more": len(scored) > offset + limit,
                "total": len(scored),
                "items": items,
            }

        ranked: list[tuple[float, int]] = []
        for idx, m in candidates:
            if preset == "hidden_gems":
                votes = max(m.get("primary_votes", 1000), 1000)
                imdb_bonus = 0.45 if m.get("rating_source") == "IMDb" else 0.0
                obscurity_bonus = max(0.0, 1.0 - (math.log10(votes) - 3.6) / 2.2)
                score = m["bayesian_score"] * 0.85 + obscurity_bonus * 1.15 + imdb_bonus
            else:
                score = m["bayesian_score"]
            ranked.append((score, idx))

        ranked.sort(key=lambda x: x[0], reverse=True)
        page = ranked[offset : offset + limit]
        items = []
        for _, idx in page:
            m = self.movies[idx]
            item = self._attach_links(m, interaction=interactions.get(m["tmdb_id"]))
            item["reasons"] = []
            items.append(item)
        return {
            "preset": preset,
            "has_more": len(ranked) > offset + limit,
            "total": len(ranked),
            "items": items,
        }

    def recommend_for_user(
        self,
        providers: list[str] | None = None,
        monetizations: list[str] | None = None,
        media_type: str | None = None,
        genre: str | None = None,
        min_rating: float | None = None,
        max_runtime: int | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        limit: int = 36,
        offset: int = 0,
        user_interactions: dict[int, str] | None = None,
    ) -> dict[str, Any]:
        """Taste profile from films marked as great, blended with the TMDB "viewers also liked" graph.

        Only "loved" drives recommendations; "disliked" pushes away; "watched_ok", "hidden"
        and "watchlist" only remove films from the list.
        """
        interactions = user_interactions or {}
        prov_set = set(providers) if providers else None
        mon_set = set(monetizations) if monetizations else None

        loved = [i for i, m in enumerate(self.movies) if interactions.get(m["tmdb_id"]) == "loved"]
        disliked = [i for i, m in enumerate(self.movies) if interactions.get(m["tmdb_id"]) == "disliked"]

        if len(loved) < MIN_LOVED:
            return {
                "preset": "for_you",
                "needs_calibration": True,
                "loved_count": len(loved),
                "min_loved": MIN_LOVED,
                "total": 0,
                "items": [],
            }

        candidates = [
            idx
            for idx, m in enumerate(self.movies)
            if interactions.get(m["tmdb_id"]) is None
            and self._passes_filters(
                m,
                providers=prov_set,
                monetizations=mon_set,
                media_type=media_type,
                genre=genre,
                min_rating=min_rating,
                max_runtime=max_runtime,
                year_from=year_from,
                year_to=year_to,
                include_interacted=False,
                interaction=None,
            )
        ]
        base = {"preset": "for_you", "needs_calibration": False, "loved_count": len(loved)}
        if not candidates:
            return {**base, "total": 0, "items": []}

        T = self.taste_matrix
        cand_mat = T[candidates]
        loved_mat = T[loved]

        # 1. Content: whole-profile similarity (proportions of your taste) + closest single favourite
        anchor_sims = cand_mat @ loved_mat.T
        profile = loved_mat.mean(axis=0)
        if disliked:
            profile = profile - 0.5 * T[disliked].mean(axis=0)
        p_norm = float(np.linalg.norm(profile))
        profile_sim = (cand_mat @ (profile / p_norm)) if p_norm > 0 else np.zeros(len(candidates))
        top_anchor = np.argmax(anchor_sims, axis=1)
        top_sim = anchor_sims[np.arange(len(candidates)), top_anchor]
        content = 0.6 * np.clip(profile_sim, 0.0, None) + 0.4 * top_sim
        c_max = float(content.max())
        content_n = content / c_max if c_max > 0 else content

        penalty = np.zeros(len(candidates), dtype=np.float32)
        if disliked:
            neg = (cand_mat @ T[disliked].T).max(axis=1)
            penalty = np.clip(neg - 0.25, 0.0, None) * 0.8

        # 2. Graph: TMDB "viewers also liked" edges from your favourites
        cand_pos = {self.movies[idx]["tmdb_id"]: pos for pos, idx in enumerate(candidates)}
        graph_raw = np.zeros(len(candidates), dtype=np.float32)
        graph_neg = np.zeros(len(candidates), dtype=np.float32)
        graph_sources: dict[int, list[tuple[float, int]]] = {}
        has_graph = False
        for a_idx in loved:
            edges = self.rec_edges.get(self.movies[a_idx]["tmdb_id"])
            if not edges:
                continue
            has_graph = True
            for target, rank in edges:
                pos = cand_pos.get(target)
                if pos is None:
                    continue
                w = _graph_weight(rank)
                graph_raw[pos] += w
                graph_sources.setdefault(pos, []).append((w, a_idx))
        for d_idx in disliked:
            for target, rank in self.rec_edges.get(self.movies[d_idx]["tmdb_id"], []):
                pos = cand_pos.get(target)
                if pos is not None:
                    graph_neg[pos] += _graph_weight(rank)
        graph = 1.0 - np.exp(-graph_raw)
        graph_pen = 1.0 - np.exp(-graph_neg)

        quality = self.quality_vec[candidates]

        if has_graph:
            scores = 0.45 * graph + 0.35 * content_n + 0.20 * quality - penalty - 0.30 * graph_pen
        else:
            scores = 0.72 * content_n + 0.28 * quality - penalty

        target_n = offset + limit
        pool_size = min(len(candidates), max(target_n * 3, 180))
        if len(candidates) > pool_size:
            top_pos = np.argpartition(scores, -pool_size)[-pool_size:]
            top_pos = top_pos[np.argsort(scores[top_pos])[::-1]]
        else:
            top_pos = np.argsort(scores)[::-1]

        pre_sorted = [candidates[int(p)] for p in top_pos]
        base_scores = {candidates[int(p)]: float(scores[int(p)]) for p in top_pos}
        chosen_all = self._mmr_diversify(pre_sorted, base_scores, limit=target_n, lam=0.8)
        chosen = chosen_all[offset : offset + limit]

        pos_of = {candidates[int(p)]: int(p) for p in top_pos}
        items = []
        for idx in chosen:
            pos = pos_of[idx]
            item = self._attach_links(self.movies[idx])
            sources = sorted(graph_sources.get(pos, []), reverse=True)
            if sources:
                titles = list(dict.fromkeys(self.movies[a]["title_pl"] for _, a in sources))[:2]
                item["reasons"] = [f"Oglądają go fani: {', '.join(titles)}"]
            elif float(top_sim[pos]) > 0.12:
                anchor = self.movies[loved[int(top_anchor[pos])]]
                traits = self._shared_traits(anchor, self.movies[idx])
                suffix = f" ({', '.join(traits)})" if traits else ""
                item["reasons"] = [f"Podobny do: {anchor['title_pl']}{suffix}"]
            else:
                item["reasons"] = []
            items.append(item)

        return {
            **base,
            "has_more": len(candidates) > offset + limit,
            "total": len(candidates),
            "items": items,
        }

    def _mmr_diversify(
        self,
        ranked_indices: list[int],
        base_scores: dict[int, float],
        limit: int,
        lam: float = 0.80,
    ) -> list[int]:
        """Maximal Marginal Relevance to avoid clustering 4 identical movies together."""
        if len(ranked_indices) <= 1 or self.taste_matrix.shape[0] == 0:
            return ranked_indices[:limit]

        selected: list[int] = [ranked_indices[0]]
        remaining = list(ranked_indices[1:])

        while remaining and len(selected) < limit:
            sel_mat = self.taste_matrix[selected]
            best_idx = remaining[0]
            best_mmr = -1e9
            for cand in remaining:
                redundancy = float(np.max(sel_mat @ self.taste_matrix[cand]))
                mmr_score = lam * base_scores[cand] - (1.0 - lam) * redundancy
                if mmr_score > best_mmr:
                    best_mmr = mmr_score
                    best_idx = cand
            selected.append(best_idx)
            remaining.remove(best_idx)

        return selected

    def similar_movies(
        self,
        tmdb_id: int,
        limit: int = 8,
        user_interactions: dict[int, str] | None = None,
    ) -> list[dict[str, Any]]:
        """Unwatched films most related to tmdb_id: TMDB graph first, shared taste features second."""
        interactions = user_interactions or {}
        idx = self.id_to_idx.get(tmdb_id)
        if idx is None or self.taste_matrix.shape[0] == 0:
            return []

        anchor = self.movies[idx]
        sims = self.taste_matrix @ self.taste_matrix[idx]
        graph = {target: _graph_weight(rank) for target, rank in self.rec_edges.get(tmdb_id, [])}
        scored: list[tuple[float, int]] = []
        for other_idx, sim in enumerate(sims):
            if other_idx == idx:
                continue
            other = self.movies[other_idx]
            if other.get("_anchor_only"):
                continue
            if interactions.get(other["tmdb_id"]) in ("loved", "watched_ok", "disliked", "hidden"):
                continue
            quality = max(0.0, min(1.0, (other["bayesian_score"] - 5.5) / 3.5))
            g = graph.get(other["tmdb_id"], 0.0)
            if graph:
                combined = 0.5 * g + 0.35 * float(sim) + 0.15 * quality
            else:
                combined = 0.8 * float(sim) + 0.2 * quality
            scored.append((combined, other_idx))

        scored.sort(key=lambda x: x[0], reverse=True)
        out = []
        for _, other_idx in scored[:limit]:
            m = self.movies[other_idx]
            item = self._attach_links(m, interaction=interactions.get(m["tmdb_id"]))
            traits = self._shared_traits(anchor, m)
            item["reasons"] = [f"Wspólne: {', '.join(traits)}"] if traits else []
            out.append(item)
        return out

    def suggest_queries(
        self,
        query: str = "",
        media_type: str | None = None,
        limit: int = 8,
    ) -> list[str]:
        """Fast autocomplete suggestions (actors, directors, titles, genres, moods) for the TV search screen."""
        q_clean = (query or "").strip()
        if not q_clean:
            return DEFAULT_SEARCH_SUGGESTIONS[:limit]

        q_fold = _fold_pl(q_clean)
        out: list[str] = []
        seen: set[str] = {q_fold}

        def push(label: str) -> bool:
            clean = (label or "").strip()
            if not clean:
                return False
            key = _fold_pl(clean)
            if key in seen:
                return False
            seen.add(key)
            out.append(clean)
            return len(out) >= limit

        # 1. Genres & curated vibe keywords matching prefix (max 2 so people & titles shine)
        vibe_hits = 0
        for g in self.catalog_stats.get("genres") or []:
            if _fold_pl(g).startswith(q_fold):
                if push(g):
                    return out
                vibe_hits += 1
                if vibe_hits >= 2:
                    break
        if vibe_hits < 2:
            for vibe in DEFAULT_SEARCH_SUGGESTIONS + list(VIBE_SYNONYMS.keys()):
                if _fold_pl(vibe).startswith(q_fold):
                    if push(vibe):
                        return out
                    vibe_hits += 1
                    if vibe_hits >= 2:
                        break

        # 2. Popular actors & directors (full-name prefix first, then surname/word prefix)
        person_prefix: list[str] = []
        person_word: list[str] = []
        for label, p_fold, p_words in self.people_by_popularity:
            if p_fold.startswith(q_fold):
                person_prefix.append(label)
            elif any(w.startswith(q_fold) for w in p_words[1:]):
                person_word.append(label)
            if len(person_prefix) >= limit and len(person_word) >= limit:
                break

        person_cap = max(3, limit // 2)
        added_people = 0
        for name in person_prefix + person_word:
            if added_people >= person_cap:
                break
            prev_len = len(out)
            if push(name):
                return out
            if len(out) > prev_len:
                added_people += 1

        # 3. Top-voted matching titles (prefix first, then word-prefix / substring)
        sub_matches: list[str] = []
        checked = 0
        for idx in self.order_by_triage:
            m = self.movies[idx]
            if media_type and media_type != "all" and (m.get("media_type") or "movie") != media_type:
                continue
            checked += 1
            title = m.get("title_pl") or ""
            orig = m.get("original_title") or ""
            t_fold = _fold_pl(title)
            o_fold = _fold_pl(orig)
            if t_fold.startswith(q_fold) or o_fold.startswith(q_fold):
                if push(title):
                    return out
            elif q_fold in t_fold or q_fold in o_fold:
                if len(sub_matches) < limit:
                    sub_matches.append(title)
            if checked >= 4000 and len(out) + len(sub_matches) >= limit:
                break

        # 4. Fill any remaining slots with additional matching people, then title substrings
        for name in person_prefix + person_word:
            if push(name):
                return out
        for sm in sub_matches:
            if push(sm):
                break
        return out

    def triage_queue(
        self,
        providers: list[str] | None = None,
        monetizations: list[str] | None = None,
        media_type: str | None = None,
        limit: int = 30,
        user_interactions: dict[int, str] | None = None,
    ) -> list[dict[str, Any]]:
        """Return highest-visibility unwatched titles for fast calibration."""
        interactions = user_interactions or {}
        prov_set = set(providers) if providers else None
        mon_set = set(monetizations) if monetizations else None
        picked: list[dict[str, Any]] = []
        for idx in self.order_by_triage:
            m = self.movies[idx]
            if interactions.get(m["tmdb_id"]) is not None:
                continue
            if not self._passes_filters(
                m,
                providers=prov_set,
                monetizations=mon_set,
                media_type=media_type,
                include_interacted=False,
                interaction=None,
            ):
                continue
            picked.append(self._attach_links(m))
            if len(picked) >= limit:
                break
        return picked
