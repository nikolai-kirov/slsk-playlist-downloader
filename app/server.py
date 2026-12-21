import json
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

import keyring
import uvicorn
from fastapi import Body, FastAPI, HTTPException
from fastapi import Request as BrowserRequest
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from filelock import FileLock, Timeout
from pydantic import BaseModel, Field

from .music import Request
from .providers import preview
from .queue import TERMINAL, Queue
from .transport import Demo, Soulseek, listener


class Settings(BaseModel):
    root: str
    user: str = Field(default="", max_length=100)
    share: str = ""
    port: int = Field(default=50300, ge=1024, le=65535)
    upload: int = Field(default=1000, ge=1, le=2147483647)
    download: int = Field(default=10000, ge=1, le=2147483647)


def directory(value):
    p = Path(value)
    if (
        not p.is_absolute()
        or ".." in p.parts
        or len(p.parts) < 2
        or value.startswith(("\\\\", "//"))
    ):
        raise HTTPException(400, "Choose an absolute local folder.")
    return p.resolve()


def application(home: Path, demo: bool, origin: str, token: str):
    home.mkdir(parents=True, exist_ok=True)
    file = home / "settings.json"
    config = (
        Settings.model_validate_json(file.read_text())
        if file.exists()
        else Settings(
            root=str(home / "Music" if demo else Path.home() / "Music" / "Downloads")
        )
    )
    provider = Demo(home) if demo else Soulseek(home)
    queue = Queue(home, provider)
    problem = ""

    def connect(password=""):
        nonlocal problem
        problem = ""
        if demo:
            return
        provider.stop()
        if not config.user:
            return
        try:
            if password:
                keyring.set_password("MusicDownloader", config.user, password)
            secret = keyring.get_password("MusicDownloader", config.user)
            if not secret:
                problem = "Enter your Soulseek password."
            else:
                provider.start(config, secret)
        except OSError:
            problem = "Cannot start slskd. Check installation and credential store."
        except Exception:
            problem = "Credential store unavailable. Check Windows Credential Manager."

    @asynccontextmanager
    async def lifespan(app):
        connect()
        queue.worker.start()
        try:
            yield
        finally:
            queue.quit.set()
            queue.worker.join(16)
            provider.stop()
            queue.db.dispose()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc):
        return JSONResponse(
            {"detail": "Check required fields and numeric limits."}, 422
        )

    @app.middleware("http")
    async def guard(req: BrowserRequest, next):
        if (
            req.headers.get("host") != origin.split("//")[1]
            or req.headers.get("origin", origin) != origin
            or (req.method != "GET" and req.headers.get("x-music") != "local")
        ):
            return Response(status_code=403)
        response = await next(req)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    @app.get("/api/state")
    def state():
        with queue.lock:
            rows = [r.copy() for r in queue.rows.values()]
        return dict(
            demo=demo,
            config=config,
            online=provider.online(),
            problem=problem,
            rows=rows,
            paused=queue.pause,
        )

    app.post("/api/preview")(preview)

    @app.post("/api/folder")
    def folder():
        if os.name != "nt":
            raise HTTPException(400, "Enter the absolute path manually.")
        command = """
        Add-Type -AssemblyName System.Windows.Forms
        [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
        $picker = New-Object System.Windows.Forms.FolderBrowserDialog
        if ($picker.ShowDialog() -eq 'OK') { Write-Output $picker.SelectedPath }
        """
        try:
            return subprocess.check_output(
                ["powershell.exe", "-NoProfile", "-STA", "-Command", command],
                timeout=180,
                encoding="utf-8",
            ).strip()
        except (OSError, subprocess.SubprocessError):
            raise HTTPException(
                400, "Folder picker unavailable. Enter a path manually."
            )

    @app.post("/api/settings")
    def settings(
        settings: Settings,
        password: str = Body(default=""),
        youtube: str = Body(default=""),
    ):
        nonlocal config
        with queue.lock:
            if any(
                x["status"] not in TERMINAL | {"Awaiting review", "Pending"}
                for x in queue.rows.values()
            ):
                raise HTTPException(
                    409, "Wait for the current transfer before reconnecting."
                )
            root = directory(settings.root)
            if settings.share:
                share = directory(settings.share)
                if (
                    not share.is_dir()
                    or share in (Path.home(), home)
                    or share in home.parents
                    or home in share.parents
                    or any(s in settings.share for s in ";,*?[]")
                ):
                    raise HTTPException(
                        400, "Choose a dedicated existing music folder."
                    )
            try:
                root.mkdir(parents=True, exist_ok=True)
            except OSError:
                raise HTTPException(400, "Cannot create the selected folder.")
            settings.root = str(root)
            if settings.share:
                settings.share = str(share)
            if youtube and not demo:
                try:
                    keyring.set_password("Soundwell.providers", "youtube", youtube)
                except Exception:
                    raise HTTPException(400, "Credential store unavailable.")
            config = settings
            file.write_text(config.model_dump_json())
            connect(password)
            if problem:
                raise HTTPException(400, problem)

    @app.post("/api/jobs")
    def add(req: Request):
        if not provider.online():
            raise HTTPException(409, "Connect Soulseek in Settings first.")
        queue.add(req, directory(config.root))

    @app.get("/api/export/{batch}/{kind}")
    def export(batch: str, kind: str):
        with queue.lock:
            rows = [r.copy() for r in queue.rows.values() if r["batch"] == batch]
        if not rows or kind not in {"m3u8", "json"}:
            raise HTTPException(404)
        headers = {
            "Content-Disposition": f'attachment; filename="soundwell-{batch}.{kind}"'
        }
        if kind == "json":
            return JSONResponse(
                [
                    {
                        "position": r["position"],
                        "track": r["track"],
                        "status": r["status"],
                        "error": r["error"],
                    }
                    for r in rows
                ],
                headers=headers,
            )
        paths = [
            r["path"]
            for r in rows
            if r.get("path") and not set("\r\n").intersection(r["path"])
        ]
        return Response(
            "#EXTM3U\n" + "\n".join(paths) + "\n",
            media_type="audio/x-mpegurl",
            headers=headers,
        )

    @app.post("/api/control/{action}")
    def control(action: str, id: str = "", index: int = -1):
        if action in ("pause", "resume"):
            queue.pause = action == "pause"
        elif action == "open" and os.name == "nt":
            folder = directory(config.root)
            if not folder.is_dir():
                raise HTTPException(400, "Download folder is missing.")
            os.startfile(str(folder))
        else:
            try:
                queue.command(id, action, index)
            except (ValueError, KeyError):
                raise HTTPException(409, "Action unavailable.")

    @app.post("/api/stop")
    def stop(req: BrowserRequest):
        if not secrets.compare_digest(req.headers.get("x-stop", ""), token):
            raise HTTPException(403)
        app.state.server.should_exit = True

    app.mount("/", StaticFiles(directory="dist", html=True))
    return app


def main():
    demo = "--demo" in sys.argv
    home = Path(
        os.environ.get("MUSIC_HOME") or Path.home() / ".music-downloader"
    ).resolve()
    home.mkdir(parents=True, exist_ok=True)
    info = home / "instance.json"
    if "--stop" in sys.argv:
        import httpx

        data = json.loads(info.read_text())
        httpx.post(
            data["url"] + "/api/stop",
            headers={"x-music": "local", "x-stop": data["token"]},
            trust_env=False,
        ).raise_for_status()
        return
    lock = FileLock(home / "instance.lock")
    try:
        lock.acquire(timeout=0)
    except Timeout:
        for _ in range(100):
            try:
                url = json.loads(info.read_text())["url"]
                if "--no-browser" not in sys.argv:
                    webbrowser.open(url)
                print(url, flush=True)
                break
            except (FileNotFoundError, json.JSONDecodeError):
                time.sleep(0.1)
        return
    with listener(8765) as sock:
        url = "http://127.0.0.1:" + str(sock.getsockname()[1])
        token = secrets.token_urlsafe()
        app = application(home / "demo" if demo else home, demo, url, token)
        server = uvicorn.Server(uvicorn.Config(app, access_log=False))
        app.state.server = server

        def announce():
            while not server.started:
                if server.should_exit:
                    return
                time.sleep(0.05)
            info.write_text(json.dumps(dict(url=url, token=token)))
            print(url, flush=True)
            if "--no-browser" not in sys.argv:
                webbrowser.open(url)

        threading.Thread(target=announce, daemon=True).start()
        try:
            server.run(sockets=[sock])
        finally:
            info.unlink(missing_ok=True)
            lock.release()


if __name__ == "__main__":
    main()
