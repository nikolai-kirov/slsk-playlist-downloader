# Soundwell

Local Windows-first music downloader, development preview 0.1. Use only material you are authorized to download or share. This repository does not include music or provider credentials.

## Install on Windows 11 x64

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

- Paste one Artist - Title per line or import UTF-8 CSV with artist,title headers. Optional album, duration (integer seconds) and isrc columns are supported.
- For public YouTube and YouTube Music lists, enable YouTube Data API v3 on your Google project, restrict a key to that API and save it under Settings. Requests consume provider quota. Supply a URL with a list parameter. Review inferred artist and title before downloading. Unavailable entries stop extraction with an explanation. Limit 5,000 entries. Private OAuth is pending.
- Spotify and TIDAL links currently show a CSV alternative. No provider password is required for local lists.

## Development and verification

Run .\scripts\dev.ps1 for demo mode with Vite build watch. Refresh after UI edits. Restart for Python changes. .\scripts\test.ps1 builds and runs pytest, Vitest and Playwright Chromium with synthetic files and temporary state. It includes a real offline daemon test using SLSKD_EXE. Only this test requires slskd. For direct development use npm ci, npm run build, uv sync --locked --python 3.13 and uv run python -m app.server --demo. Environment overrides are process variables, not an automatically loaded .env file.

## Troubleshooting and limits

- Check the printed URL if the browser did not open. State defaults to %USERPROFILE%\.music-downloader. MUSIC_HOME overrides it. Use a private local directory. Shutdown before backing up history.sqlite. Secrets are separate.
- Disconnected after saving settings? Verify .runtime\slskd.exe, Windows Credential Manager, credentials, firewall, peer port and other logins. Save settings to restart the managed child. SLSKD_EXE accepts an absolute executable override. No secrets are needed for demo.
- If validation fails, run ffmpeg -version and ffprobe -version. Check available space, path length and file permissions. No lossy source is converted to lossless. A valid FLAC container cannot prove the original recording was lossless.
- One active worker, three eligible source attempts, three-minute no-progress timeout. Restart requeues interrupted work from scratch. Exact output-name and quality checks are provisional duplicate detection. Do not rely on complete indexing or crash cleanup. Abrupt termination may leave staging files or an orphan process.
- Windows installation, Credential Manager and live provider transfers remain unverified. See TASKS.md for the remaining MVP work. Keep both services local. No public deployment or bundled distribution is supported.
