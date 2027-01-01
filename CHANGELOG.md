# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.3.1] - 2027-01-01

### Added
- Automated Android TV APK build script (`android-tv/build.sh`) integrated into GitHub Actions `deploy.yml` (publishes `https://radarvod.pl/tv.apk`) and `release.yml` (attaches `kadr-tv.apk` to GitHub Releases).

## [2.3.0] - 2027-01-01

### Added
- Native Android TV `intent://` deep-link synthesis for Polish VOD platforms without JustWatch Android TV links: CDA Premium (`cdapltv://pl.cda.tv/video/<id>` and `/start`), TVP VOD (`https://vod.tvp.pl/deeplink/...`), CANAL+ (`com.canal.android.canal`), Player, and Polsat Box Go.
- Direct Android TV app launch fallback (`LEANBACK_LAUNCHER`) and Google Play Store fallback (`market://`) in `MainActivity.java` (v1.1.0) so Polish VOD platforms open directly in their native TV apps instead of a web browser.
- Android 11+ `<queries>` declarations in `AndroidManifest.xml` for `LEANBACK_LAUNCHER`, `LAUNCHER`, `cdapltv`, and `market` intents.
- `openExternalWithTitle` JS bridge passing movie titles to the Android TV wrapper for search toast/clipboard hints when no direct title deep link exists.

### Fixed
- Corrected Android TV package names for TVP VOD (`com.tvp.vodtv.tv`) and CANAL+ (`com.canal.android.canal`) in `android-tv/`.
- Switched Prime Video Android TV search fallback to `app.primevideo.com` (matching `com.amazon.amazonvideo.livingroom` intent filter) and added `"wuaki"` mapping for Rakuten TV in `deeplinks.py`.
- Populated default Android TV `tv_url` intents in `recommender._attach_links` and `apply_deeplinks_to_movie` even for cached JustWatch entries or titles without JustWatch offers.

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

[Unreleased]: https://github.com/mmorzywolek/kadr-vod-pl/compare/v2.3.1...HEAD
[2.3.1]: https://github.com/mmorzywolek/kadr-vod-pl/compare/v2.3.0...v2.3.1
[2.3.0]: https://github.com/mmorzywolek/kadr-vod-pl/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/mmorzywolek/kadr-vod-pl/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/mmorzywolek/kadr-vod-pl/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/mmorzywolek/kadr-vod-pl/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/mmorzywolek/kadr-vod-pl/releases/tag/v1.0.0
