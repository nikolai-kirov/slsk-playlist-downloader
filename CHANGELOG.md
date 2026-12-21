# Changelog

## 2026-12-22
- Added an optional `album:` filter to manual track lists, with album-aware queries, matching and output names.

- Fix premature empty searches by sending the 15-second idle timeout in milliseconds on both attempts.

- Wait for finalized slskd results, retry empty matches once with the selected format, and show search details in Queue and History.

## 0.1.0 development preview · 2026-12-21

- Added Bash scripts for Linux installation, launch, development, shutdown and tests.
- Added local launcher, managed slskd adapter, credential settings and offline test.
- Added manual, CSV and public YouTube metadata adapters, preview, track selection, confidence ranking, queue controls, history exports and FLAC/MP3 validation.
- Added isolated synthetic demo and Windows scripts. Live acceptance is pending.
