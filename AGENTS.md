# Working conventions

- Preserve user files, history and credentials. Do not commit .runtime, databases, tokens, generated bundles or music. Never ask for secrets in chat.
- Read TASKS.md and ARCHITECTURE.md. Keep the app loopback-only and the daemon private. Verify API changes against the exact upstream release and review Section 7 notices before distribution.
- Keep transport details in app/transport.py, metadata providers in app/providers.py and scoring and audio policy in app/music.py. Do not interpolate untrusted strings into shell commands or derive local paths directly from peer filenames.
- Use Python 3.13, uv.lock, Node 24 and package-lock.json. Build the UI before testing the API. Run scripts/test.ps1 on Windows. Use temporary MUSIC_HOME, mock network responses and synthetic audio by default. Label demo results explicitly.
- Live tests need an authorized fixture and locally configured credentials. Keep Windows, live and simulated results distinct. Update the backlog and changelog with changes.
