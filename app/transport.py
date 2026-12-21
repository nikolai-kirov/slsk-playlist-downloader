import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import suppress
from pathlib import Path
from urllib.parse import quote
from uuid import UUID

import httpx

from .music import Candidate, Request, SearchBatch, Track


class Offline(Exception):
    pass


def listener(port=0):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
    except OSError:
        s.bind(("127.0.0.1", 0))
    return s


def show_notices(stream):
    """Preserve upstream startup attribution without forwarding runtime logs."""
    banner = True
    with stream:
        for line in stream:
            if line.startswith(b"["):
                banner = False
            if banner:
                with suppress(OSError, UnicodeError):
                    sys.stdout.write(line.decode("utf-8", errors="replace"))
                    sys.stdout.flush()


def search_query(track: Track) -> str:
    query = f"{track.artist} {track.title}"
    if track.require_album:
        # A title can also be the first word of the album, e.g. Nightmare EP.
        seen = {word.casefold() for word in query.split()}
        extra = [word for word in track.album.split() if word.casefold() not in seen]
        query = " ".join([query, *extra])
    return query


class Soulseek:
    process = None
    client = None

    def __init__(self, home: Path):
        self.home = home

    def start(self, config, password, *, offline=False):
        self.stop()
        with listener() as sock:
            port = sock.getsockname()[1]
        key = secrets.token_hex(32)
        self.session = tempfile.TemporaryDirectory(
            dir=self.home, ignore_cleanup_errors=True
        )
        base = Path(self.session.name)
        self.stage = base / "finished"
        self.stage.mkdir()
        options = dict(
            HTTP_PORT=port,
            HTTP_IP_ADDRESS="127.0.0.1",
            NO_HTTPS="true",
            PASSWORD=secrets.token_hex(32),
            API_KEY=key,
            NO_DISK_LOGGER="true",
            NO_VERSION_CHECK="true",
            NO_CONNECT=str(offline).lower(),
            SLSK_USERNAME=config.user,
            SLSK_PASSWORD=password,
            SLSK_LISTEN_PORT=config.port,
            UPLOAD_SPEED_LIMIT=config.upload,
            DOWNLOAD_SPEED_LIMIT=config.download,
            DOWNLOADS_DIR=self.stage,
            INCOMPLETE_DIR=base / "incomplete",
        )
        if config.share:
            options["SHARED_DIR"] = config.share
        env = {
            k: v for k, v in os.environ.items() if not k.upper().startswith("SLSKD_")
        }
        env.update({"SLSKD_" + k: str(v) for k, v in options.items()})
        binary = "slskd.exe" if os.name == "nt" else "linux/slskd"
        exe = os.getenv("SLSKD_EXE") or str(Path.cwd() / ".runtime" / binary)
        self.process = subprocess.Popen(
            [exe, "--app-dir", str(base)],
            cwd=base,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
        threading.Thread(
            target=show_notices, args=(self.process.stdout,), daemon=True
        ).start()
        self.client = httpx.Client(
            base_url=f"http://127.0.0.1:{port}/api/v0/",
            headers={"X-API-Key": key},
            trust_env=False,
            timeout=12,
        )

    def stop(self):
        p = self.process
        if p and p.poll() is None:
            with suppress(OSError, subprocess.TimeoutExpired):
                p.send_signal(
                    signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM
                )
                p.wait(8)
            if p.poll() is None:
                p.kill()
                p.wait()
        if self.client:
            self.client.close()
        self.process = None
        if hasattr(self, "session"):
            self.session.cleanup()

    def call(self, method, path, **options):
        if not self.process or self.process.poll() is not None:
            raise Offline()
        response = self.client.request(method, path, **options)
        response.raise_for_status()
        return response.json() if response.content and method != "DELETE" else None

    def online(self):
        try:
            return self.call("GET", "server", timeout=1)["isLoggedIn"]
        except Exception:
            return False

    def search(self, track: Track, request: Request, update):
        query = search_query(track)
        yield self._search_once(query, update)
        # The queue requests another batch only if the first had no eligible matches.
        if request.format in ("FLAC", "MP3"):
            update("Searching")
            yield self._search_once(f"{query} {request.format.lower()}", update)

    def _search_once(self, query, update):
        if not self.online():
            raise Offline()
        started = time.monotonic()
        result = self.call(
            "POST",
            "searches",
            json={
                "searchText": query,
                "fileLimit": 500,
                "responseLimit": 100,
                # slskd forwards this directly to Soulseek.NET in milliseconds.
                "searchTimeout": 15_000,
            },
        )
        route = "searches/" + str(UUID(result["id"]))
        finalized = False
        stopped = False
        try:
            # slskd 0.26.2 persists responses together with endedAt, after
            # isComplete may already have become true. Never read a partial list.
            for tick in range(36):
                state = self.call("GET", route)
                elapsed = round(time.monotonic() - started, 1)
                update(
                    "Searching",
                    searchProgress={
                        "query": query,
                        "seconds": elapsed,
                        "files": state.get("fileCount", 0),
                        "responses": state.get("responseCount", 0),
                    },
                )
                if state["isComplete"] and state.get("endedAt"):
                    finalized = True
                    break
                if not stopped and (elapsed >= 30 or tick >= 30):
                    self.call("PUT", route)
                    stopped = True
                time.sleep(1)
            if not finalized or "Errored" in state.get("state", ""):
                return SearchBatch(
                    query,
                    [],
                    elapsed,
                    0,
                    outcome="Search failed" if finalized else "Finalization timed out",
                )
            rows = self.call("GET", route + "/responses")
            files = [
                Candidate(
                    user=u["username"],
                    filename=f["filename"],
                    size=f["size"],
                    depth=f.get("bitDepth") or 0,
                    rate=f.get("sampleRate") or 0,
                    bitrate=f.get("bitRate") or 0,
                    seconds=f.get("length") or 0,
                    free=u.get("hasFreeUploadSlot", False),
                    queue=u.get("queueLength", 0),
                    speed=u.get("uploadSpeed", 0),
                )
                for u in rows
                for f in u["files"]
            ]
            return SearchBatch(
                query,
                files,
                elapsed,
                len({u["username"] for u in rows}),
                sum(u.get("lockedFileCount", 0) for u in rows),
                "Time limit reached" if stopped else "Complete",
            )
        finally:
            if not finalized and not stopped:
                with suppress(Exception):
                    self.call("PUT", route)
            with suppress(Exception):
                self.call("DELETE", route)

    def fetch(self, c, update):
        if (
            c.user in ("", ".", "..")
            or any(x in c.filename.replace("\\", "/").split("/") for x in ("..", "."))
            or ":" in c.filename
        ):
            raise ValueError()
        before = {p: p.stat().st_mtime_ns for p in self.stage.rglob("*") if p.is_file()}
        route = "transfers/downloads/" + quote(c.user, safe="")
        result = self.call("POST", route, json=[dict(filename=c.filename, size=c.size)])
        route += "/" + str(UUID(result["enqueued"][0]["id"]))
        last = time.monotonic()
        count = 0
        try:
            while time.monotonic() - last < 180:
                d = self.call("GET", route)
                if d["bytesTransferred"] > count:
                    count = d["bytesTransferred"]
                    last = time.monotonic()
                update(
                    "Downloading" if count else "Queued",
                    min(99, int(100 * count / c.size)),
                    d.get("averageSpeed") or 0,
                )
                state = d["state"]
                if "Succeeded" in state:
                    for _ in range(10):
                        files = [
                            p
                            for p in self.stage.rglob("*")
                            if p.is_file()
                            and p.resolve().is_relative_to(self.stage)
                            and p.suffix.lower() == "." + c.fmt.lower()
                            and p.stat().st_size == c.size
                            and before.get(p) != p.stat().st_mtime_ns
                        ]
                        if len(files) == 1:
                            return files[0]
                        time.sleep(0.3)
                    raise ValueError()
                if any(
                    x in state
                    for x in (
                        "Completed",
                        "Errored",
                        "Cancelled",
                        "Rejected",
                        "TimedOut",
                    )
                ):
                    raise Offline()
                time.sleep(1)
            raise TimeoutError()
        except BaseException:
            with suppress(Exception):
                self.call("DELETE", route)
            raise


class Demo:
    def __init__(self, home):
        self.home = home

    def stop(self):
        pass

    def online(self):
        return True

    def search(self, track, request, update):
        time.sleep(0.5)
        files = [
            Candidate(
                user="studio" + str(i),
                filename=(track.album + "/" if track.require_album else "")
                + f"{track.artist} - {track.title}.{fmt}",
                size=100000,
                depth=16,
                rate=44100,
                bitrate=320,
            )
            for i in range(2)
            for fmt in ("flac", "mp3")
        ]

        yield SearchBatch(search_query(track), files, 0.5, 2, outcome="Simulated")

    def fetch(self, c, update):
        for i in range(0, 100, 5):
            update("Downloading", i, 20000)
            time.sleep(0.15)
        path = self.home / ("tone." + c.fmt.lower())
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=330:duration=3",
                "-ac",
                "2",
                "-b:a",
                "320k",
                str(path),
            ],
            check=True,
        )
        c.size = path.stat().st_size
        return path
