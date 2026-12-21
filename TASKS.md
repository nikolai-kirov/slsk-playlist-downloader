# Implementation status · 2026-12-21

## Completed and checked locally
- [x] Manual album filter, matching tests and Chromium demo with the Dark / Nightmare EP example. Live album search remains unverified.
- [x] Verify search timeout units in Soulseek.NET 10.0.2 and assert the 15,000 ms payload for both queries.
- [x] Search finalization, conditional format retry, and per-attempt diagnostics with synthetic Rituel fixtures. Live peer verification remains pending.
- [x] Phase 0 research, architecture decision and roadmap. Upstream links are in ARCHITECTURE.md.
- [x] React build, desktop and tablet Chromium inspection, isolated demo preview through history, second-launch reuse and stop.
- [x] Manual lists and CSV, basic matching and version checks, FLAC and MP3 synthetic decode, exclusive publication, exact-name skip and queue recovery.
- [x] Real Linux x64 slskd 0.26.2 offline startup, authenticated server state, invalid-key rejection and shutdown.
- [x] Mocked search, transfer, cancellation and YouTube pagination. API origin checks, JSON report and M3U8 routes.

Latest Linux run passed 25 pytest cases, 1 Vitest test and 1 Playwright scenario. Starlette warns about the httpx test client transition. No live peer data or personal credentials were used.

## In progress
- [ ] Phase 1 acceptance on Windows 11 x64. Exercise PowerShell scripts, browser launch, folder dialog, keyring, login and peer availability. Test a known authorized track with an independent authorized peer. Compare byte counters, cancellation, retry, on-disk quality and daemon exit. Confirm loopback-only administration and explicit shares.
- [ ] Phase 2 public YouTube adapter needs a real restricted key and authorized playlist. Verify large batches, failed rows and metadata quality before declaring support.

## Pending
- [ ] Spotify and TIDAL authorization, pagination, provider identifiers, artwork and complete metadata. Preserve original positions across deselection.
- [ ] Separate concurrency limits, richer error categories, retry/backoff tests, service restart supervision, crash-safe staging, Windows job ownership, per-playlist progress and scalable delta updates.
- [ ] V0 evidence, alternative lossless codecs, fallback controls, sample rate preferences, configurable review threshold, richer version matching and manual source browsing.
- [ ] Library scan and quality/hash/ISRC deduplication, templates, tagging, artwork, long paths, storage totals and folder actions per file.
- [ ] Setup wizard, defaults, connection diagnostics, logs, accessibility review and packaging review. No installer or EXE yet.
