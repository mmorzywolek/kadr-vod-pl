# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.2.0] - 2027-01-01

### Added
- Prime Video-style Search view with on-screen micro keyboard, instant suggestion pills, and actor search suggestions.
- TV Spotlight Hero with dual-layer backdrop cross-fade and zero-reflow motion.
- Instant detail modal rendering from in-memory cache with background hydration for watch links and similar titles.
- Smooth scrolling and spatial D-pad focus navigation improvements for TV devices.
- Automated VPS deployment via GitHub Actions (`deploy.yml`) and automatic tag-based GitHub Releases (`release.yml`).
- Project versioning documentation (`CHANGELOG.md`), `.env.example`, and MIT `LICENSE`.

### Changed
- Auto-collapse left sidebar rail and return focus to main content after selecting a view.
- Clear search query when leaving the Search view and remove media type filter from Search.
- Updated `README.md` in English with deployment, environment variables, and release workflow documentation.

## [2.1.0] - 2026-12-31

### Added
- TV series support alongside movies across discovery, catalog sync, and detail views.
- Redesigned TV UI featuring a collapsible left sidebar rail, Prime-style spotlight hero, dense poster grid, and above-the-fold detail modal.

### Changed
- Simplified quick calibration flow and user rating interactions.

## [2.0.0] - 2026-12-31

### Added
- Multi-user authentication with email/password registration, login, and Google OAuth 2.0 support.
- TV device pairing flow via short pairing codes (`/api/auth/tv-code`).
- Direct VOD deep links for supported streaming services.
- Android TV companion app (`android-tv/`).

### Changed
- Updated recommender engine and web UI for multi-user libraries and TV navigation.

## [1.0.0] - 2026-12-30

### Added
- Initial release of KADR — Polish VOD Discovery & Recommender covering 14 Polish platforms (HBO Max, Prime Video, Netflix, Disney+, Apple TV, SkyShowtime, TVP VOD, CANAL+, Player, Polsat Box Go, CDA Premium, Rakuten TV, Arte, MUBI).
- Full PL catalog synchronization via TMDB API (`watch_region=PL`) merged with official IMDb ratings (`title.ratings.tsv.gz`).
- Quick calibration mode, personalized recommendations with explanations, mood search, and platform/monetization filters (`flatrate`, `free`, `rent`, `buy`).

[Unreleased]: https://github.com/mmorzywolek/kadr-vod-pl/compare/v2.2.0...HEAD
[2.2.0]: https://github.com/mmorzywolek/kadr-vod-pl/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/mmorzywolek/kadr-vod-pl/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/mmorzywolek/kadr-vod-pl/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/mmorzywolek/kadr-vod-pl/releases/tag/v1.0.0
