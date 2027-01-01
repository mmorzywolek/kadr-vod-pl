# KADR — Polish VOD Discovery & Recommender

[![Latest Release](https://img.shields.io/github/v/release/mmorzywolek/kadr-vod-pl)](https://github.com/mmorzywolek/kadr-vod-pl/releases)
[![Deploy](https://github.com/mmorzywolek/kadr-vod-pl/actions/workflows/deploy.yml/badge.svg)](https://github.com/mmorzywolek/kadr-vod-pl/actions/workflows/deploy.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A web and Android TV application for discovering unwatched movies and TV series across **14 Polish VOD platforms**, powered by **TMDB** (`watch_region=PL`) and official **IMDb** ratings.

Live instance: **[radarvod.pl](https://radarvod.pl)**

## Supported Platforms (Poland)

HBO Max · Prime Video · Netflix · Disney+ · Apple TV · SkyShowtime · TVP VOD · CANAL+ · Player · Polsat Box Go · CDA Premium · Rakuten TV · Arte · MUBI

Covers **subscription (`flatrate`)**, **free / ad-supported (`free`)**, **rental (`rent`)**, and **purchase (`buy`)** availability with direct VOD deep links.

## Key Features

- **TMDB + IMDb Catalog Sync** — pulls the full Polish streaming catalog via TMDB API and enriches it with IMDb scores (`title.ratings.tsv.gz`).
- **Explainable Recommendations** — combines TMDB similarity graphs with a personal taste profile (directors, cast, genres, themes, and mood).
- **Fast Calibration & Discovery** — quick triage mode to hide watched titles and calibrate preferences, plus curated tabs (*For You*, *Hidden Gems*, *Top Unwatched*, *Short*, *New*).
- **TV-First Interface & Android TV App** — collapsible sidebar rail, cross-fade Spotlight Hero, Prime Video-style Search with micro keyboard & actor suggestions, spatial D-pad navigation, and an `android-tv/` companion app.
- **Multi-User Auth & TV Pairing** — email/password accounts, optional Google OAuth 2.0, and one-time pairing codes for TV sign-in.

## Tech Stack

- **Backend:** Python, FastAPI, Uvicorn, SQLite, NumPy, HTTPX
- **Frontend:** Vanilla HTML/CSS/JS (zero build step)
- **TV Client:** Android TV WebView wrapper (`android-tv/`)

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env and set at least TMDB_TOKEN and KADR_SECRET_KEY

uvicorn app:app --reload --port 8000
```

Open `http://localhost:8000` in your browser.

### Catalog Synchronization

Set `TMDB_TOKEN` (API Read Access Token from [TMDB API settings](https://www.themoviedb.org/settings/api)) and run:

```bash
# Full catalog sync
python sync.py

# Quick test sync (10 pages per provider)
python sync.py --max-pages 10
```

You can also trigger synchronization directly from the app UI. User interactions and watchlists are stored by `tmdb_id` in SQLite (`catalog.db`) and persist across catalog refreshes.

## Environment Variables

See [`.env.example`](.env.example) for all supported variables:

| Variable | Required | Description |
|---|---|---|
| `TMDB_TOKEN` | Recommended | TMDB v4 Read Access Token for catalog & recommendation graph sync |
| `KADR_SECRET_KEY` | Recommended | Secret key for signing session cookies |
| `KADR_PUBLIC_URL` | Optional | Public URL used for OAuth callbacks and TV pairing links |
| `KADR_ALLOW_SIGNUP` | Optional | Enable/disable new account registration (`true` / `false`) |
| `GOOGLE_CLIENT_ID` | Optional | Google OAuth 2.0 client ID |
| `GOOGLE_CLIENT_SECRET` | Optional | Google OAuth 2.0 client secret |
| `VOD_RADAR_DB` | Optional | Custom path to SQLite database (defaults to `./catalog.db`) |

## Versioning & Releases

This project follows [Semantic Versioning](https://semver.org/) and documents changes in [`CHANGELOG.md`](CHANGELOG.md).

- Pushing to `main` automatically deploys to the production server via [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml).
- Pushing a version tag (e.g. `git tag -a v2.3.0 -m "Release v2.3.0" && git push origin v2.3.0`) automatically publishes a GitHub Release via [`.github/workflows/release.yml`](.github/workflows/release.yml).

## License

[MIT](LICENSE)
