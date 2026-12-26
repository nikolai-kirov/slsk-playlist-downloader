# EZslsk

Local Windows-first music downloader, development preview 0.1. Use only material you are authorized to download or share. This repository does not include music or provider credentials.

## Install on Linux

Use Bash on a glibc-based x86_64 or ARM64 system. Install Node.js 24 LTS with npm, uv, FFmpeg (including ffprobe), curl, unzip and coreutils. For live credentials, unlock a Secret Service keyring such as GNOME Keyring in your desktop session. Enter an absolute download path in Settings. The native folder picker is Windows-only.

From the project directory, run:

```bash
./scripts/install.sh
./scripts/start.sh --demo
```

The installer syncs Python 3.13, builds the UI and verifies the Linux slskd release before extracting it under .runtime/linux. Stop with Ctrl+C or run `./scripts/stop.sh` from another terminal. Then run `./scripts/start.sh` for normal operation. Add `--no-browser` to print the local URL without opening it.

Use `./scripts/dev.sh` for demo mode with frontend build watch and `./scripts/test.sh` for the full suite. The test script installs Playwright Chromium unless CHROME points to an existing compatible executable.

## Windows 11 x64 setup preview

Double-click `release\EZslsk-Setup.exe` on Windows. This unsigned online installer uses WinGet (Microsoft App Installer) to install missing uv and Gyan.FFmpeg for the current user, accepting their package and source agreements. It uses uv to provision Python 3.13 and locked dependencies, verifies the upstream slskd archive and creates Desktop and Start menu shortcuts. Keep the console open while using the app. Stop with Ctrl+C before reinstalling.

Each run creates a separate folder in `%LOCALAPPDATA%\Programs\EZslsk` and redirects the shortcuts. To uninstall, stop the app and remove the two EZslsk shortcuts and the installation folders. Keep any music stored there. Settings and history in `%USERPROFILE%\.music-downloader`, credentials, and shared tools remain.

To build from a local Windows checkout with Node 24 and npm, run `.\scripts\package.ps1`. The output is ignored by Git. Run `.\release\EZslsk-Setup.exe --smoke-test` with tools installed and uv dependencies cached to exercise a temporary offline demo without installing shortcuts or downloading slskd. Review licensing and signing before distribution.

## Developer install on Windows 11 x64

Install Node.js 24 LTS with npm, uv and a current FFmpeg build with ffprobe and MP3 encoding on PATH. For example, from PowerShell with Windows Package Manager:

```powershell
winget install OpenJS.NodeJS.LTS
winget install astral-sh.uv
winget install Gyan.FFmpeg
```

Open a new PowerShell in this checkout and run:

```powershell
.\scripts\install.ps1
.\scripts\start.ps1 -Demo
```

Installation syncs Python 3.13 and locked dependencies, builds the browser bundle and downloads the official unmodified slskd 0.26.2 Windows archive, checking its SHA-256 before extraction. No separate desktop client or Docker is required. Keep the console running. The app opens the default browser on 127.0.0.1 port 8765 or a free port. A second launch opens the running instance, even if a different mode was requested.

**Demo** uses a separate database and simulated search and progress. Preview the prefilled list, deselect tracks and start a download. Saved files are real three-second synthesized tones. Use short examples without duration constraints. To switch to real transfers, in a second PowerShell:

```powershell
.\scripts\stop.ps1
.\scripts\start.ps1
```

Wait for the first console to exit before restarting. Closing a tab leaves the queue running. Ctrl+C also stops the server.

## Live configuration

1. Open Settings. Choose a writable, short local folder. Enter your Soulseek username and password. Leave sharing blank unless you intend to share every file beneath a dedicated music folder. Avoid junctions and links. The peer port is distinct from the private web interface. Limits are in KiB/s.
2. Save and wait for Connected. The app stores secrets through Python keyring (Windows Credential Manager on Windows) and passes the Soulseek password to its child via the environment. Leave password fields empty to reuse saved values. Do not send credentials in bug reports. The local user account and local processes are trusted.
3. Try a single authorized track as Artist - Title. Select format and quality, preview and start. Search attributes and confidence are estimates. Saved file properties come from validation. Queue pause holds subsequent tracks. Cancellation is cooperative. Choose a result for an ambiguous match or retry a missing track.
4. Use History for per-batch JSON reports and UTF-8 M3U8 exports in selection order. The library lists app-known paths. It does not scan arbitrary folders.

### Inputs

- For a strict album filter, enter `dark - nightmare album: nightmare EP`. Each line can have its own filter. The album phrase must appear in a remote folder or filename after punctuation and case normalization. Search details shows album mismatches. Missing album information can exclude valid files. Omit the flag for a broader search. Filtered filenames include the album in brackets to distinguish releases.
- Paste one Artist - Title per line or import UTF-8 CSV with artist,title headers. Optional album, duration (integer seconds) and isrc columns are supported.
- Paste a public YouTube or YouTube Music link containing `list=` and click **Preview**. No API key or Soulseek login is needed for preview. YouTube Music links use ytmusicapi first. Ordinary links and Music fallback use yt-dlp for metadata only. Both are unofficial readers and can break when YouTube changes. Private playlists are unsupported.
- Check **Review** rows and edit artist, title or album before selecting them. Unavailable entries stay disabled. Large lists are limited to 5,000 entries. The app warns about missing entries when the provider supplies a larger total. Providers can silently omit entries. Check the order against the original playlist.
- Previews can be reused for two minutes in the current tab. **Reload preview** fetches a fresh copy and resets edits and selections. To enable the optional last fallback, save a YouTube Data API v3 key restricted to that API under Settings. Fallback requests consume Google project quota.
- Spotify and TIDAL links currently show a CSV alternative. No provider password is required for local lists.

## Development and verification

Run .\scripts\dev.ps1 for demo mode with Vite build watch. Refresh after UI edits. Restart for Python changes. .\scripts\test.ps1 builds and runs pytest, Vitest and Playwright Chromium with synthetic files and temporary state. It includes a real offline daemon test using SLSKD_EXE. Only this test requires slskd. For direct development use npm ci, npm run build, uv sync --locked --python 3.13 and uv run python -m app.server --demo. Environment overrides are process variables, not an automatically loaded .env file.

## Troubleshooting and limits

- When public files are found but none qualifies automatically, the track waits in **Queue → Awaiting review** while other tracks continue. Compare up to 30 unique sources from both attempts. Choose **Use MP3** or **Use FLAC** to accept the listed differences for this track only, or **Skip track** to move it to History. Retry an older Unavailable row to run the new search.
- Check the artist, album, version, reported quality and duration before approving. For an approved duration mismatch the reported source length becomes the validation target. Full decoding, file-size limits and transport safety checks still apply. Unsupported formats and excessively large or long-path files cannot be selected. Locked-only or empty searches stay Unavailable.
- Expand **Search details** in Queue or History after a new search to compare attempts, public and locked file counts, returned formats and rejection reasons. Retry older unavailable rows to generate a report. A FLAC or MP3 request with no eligible match gets one additional search with the format appended.

- Check the printed URL if the browser did not open. State defaults to %USERPROFILE%\.music-downloader. MUSIC_HOME overrides it. Use a private local directory. Shutdown before backing up history.sqlite. Secrets are separate.
- Disconnected after saving settings? Verify .runtime\slskd.exe, Windows Credential Manager, credentials, firewall, peer port and other logins. Save settings to restart the managed child. SLSKD_EXE accepts an absolute executable override. No secrets are needed for demo.
- If validation fails, run ffmpeg -version and ffprobe -version. Check available space, path length and file permissions. No lossy source is converted to lossless. A valid FLAC container cannot prove the original recording was lossless.
- One active worker, three eligible source attempts, three-minute no-progress timeout. Restart requeues interrupted work from scratch. Exact output-name and quality checks are provisional duplicate detection. Do not rely on complete indexing or crash cleanup. Abrupt termination may leave staging files or an orphan process.
- Clean Windows installation, Credential Manager and live provider transfers remain unverified. See TASKS.md for the remaining MVP work. Keep both services local. No public deployment or bundled distribution is supported.
