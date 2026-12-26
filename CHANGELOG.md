# Changelog

## 2026-12-26
- Add an unsigned Windows x64 setup preview with embedded UI, WinGet dependency checks, locked Python setup, verified slskd download and shortcuts.
- Renamed Soundwell to EZslsk, including report filenames. Existing credentials and settings remain in place.

## 2026-12-22
- Ask before rejecting public search results when automatic matching fails. Queue offers a one-file exception or Skip track. Search details includes format counts and completed rows show the saved format.
- Load playlist readers independently and show dependency repair instructions when unavailable. The UI now handles non-JSON server errors.
- Correct reversed YouTube credits when the channel confirms the artist, recognize quoted titles with hashtags and strip official lyric video labels. Flag inferred reversals and quoted colon entries for review.
- Preview public YouTube and YouTube Music links without a key. Added editable track metadata, review and unavailable states, incomplete-list warnings, short-lived preview caching and original playlist positions in queue reports. The configured Data API is an optional fallback.
- Scope Windows Playwright discovery to tests/ so it skips the Vitest suite.
- Added an optional `album:` filter to manual track lists, with album-aware queries, matching and output names.

- Fix premature empty searches by sending the 15-second idle timeout in milliseconds on both attempts.

- Wait for finalized slskd results, retry empty matches once with the selected format, and show search details in Queue and History.

## 0.1.0 development preview · 2026-12-21

- Added Bash scripts for Linux installation, launch, development, shutdown and tests.
- Added local launcher, managed slskd adapter, credential settings and offline test.
- Added manual, CSV and public YouTube metadata adapters, preview, track selection, confidence ranking, queue controls, history exports and FLAC/MP3 validation.
- Added isolated synthetic demo and Windows scripts. Live acceptance is pending.
