import json
import shutil
import threading
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine, text

from .music import (
    Candidate,
    DownloadProvider,
    Request,
    Track,
    output_stem,
    publish,
    rank,
    validate,
)
from .transport import Offline

TERMINAL = {"Completed", "Cancelled", "Already exists", "Failed", "Unavailable"}


class Cancel(Exception):
    pass


class Queue:
    def __init__(self, home: Path, provider: DownloadProvider):
        self.provider = provider
        self.lock = threading.RLock()
        self.db = create_engine("sqlite:///" + str(home / "history.sqlite"))
        self.rows = {}
        self.pause = False
        self.quit = threading.Event()
        self.worker = threading.Thread(target=self.run, daemon=True)
        with self.db.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, data TEXT NOT NULL)"
                )
            )
            for id, data in conn.execute(
                text("SELECT id,data FROM jobs ORDER BY rowid")
            ):
                row = json.loads(data)
                if row["status"] not in TERMINAL | {"Awaiting review"}:
                    row.update(status="Pending", progress=0, speed=0)
                self.rows[id] = row

    def save(self, row, **changes):
        with self.lock:
            row.update(changes)
            with self.db.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO jobs VALUES (:id,:data) ON CONFLICT(id) DO UPDATE SET data=excluded.data"
                    ),
                    dict(id=row["id"], data=json.dumps(row)),
                )
            self.rows[row["id"]] = row

    def add(self, r: Request, root: Path):
        batch = uuid.uuid4().hex
        for i, t in enumerate(r.tracks):
            self.save(
                dict(
                    id=uuid.uuid4().hex,
                    batch=batch,
                    position=t.position or i + 1,
                    root=str(root),
                    track=t.model_dump(),
                    settings=r.model_dump(exclude={"tracks"}),
                    status="Pending",
                    progress=0,
                    speed=0,
                    error="",
                    choices=[],
                    date=datetime.now().isoformat(timespec="seconds"),
                )
            )

    def command(self, id, action, index):
        with self.lock:
            row = self.rows[id]
            if action == "cancel" and row["status"] not in TERMINAL:
                self.save(row, status="Cancelled", speed=0, searchProgress=None)
            elif action == "retry" and row["status"] in {
                "Failed",
                "Unavailable",
                "Cancelled",
            }:
                self.save(
                    row,
                    status="Pending",
                    error="",
                    progress=0,
                    chosen=None,
                    choices=[],
                    searches=[],
                    searchProgress=None,
                )
            elif (
                action == "choose"
                and row["status"] == "Awaiting review"
                and 0 <= index < len(row["choices"])
            ):
                self.save(row, status="Pending", chosen=row["choices"][index])
            else:
                raise ValueError()

    def run(self):
        while not self.quit.wait(0.25):
            with self.lock:
                if self.pause:
                    continue
                row = next(
                    (x for x in self.rows.values() if x["status"] == "Pending"), None
                )
                if not row:
                    continue
            # Recovered jobs must wait for the managed service to finish login.
            if not self.provider.online():
                self.quit.wait(2)
                continue
            with self.lock:
                if self.pause or row["status"] != "Pending":
                    continue
                self.save(row, status="Searching")
            try:
                self.process(row)
            except Cancel:
                continue
            except Exception as exc:
                with self.lock:
                    if row["status"] not in ("Cancelled", "Pending"):
                        self.save(
                            row,
                            status="Failed",
                            searchProgress=None,
                            speed=0,
                            error="Check Soulseek connection and credentials."
                            if isinstance(exc, Offline)
                            else "Search or file operation failed. Check connection, folder permissions and audio tools.",
                        )
            self.quit.wait(1)

    def process(self, row):
        def update(status, progress=0, speed=0, **more):
            with self.lock:
                if self.quit.is_set() or row["status"] in ("Cancelled", "Pending"):
                    raise Cancel()
                self.save(row, status=status, progress=progress, speed=speed, **more)

        t = Track(**row["track"])
        r = Request(tracks=[t], **row["settings"])
        root = Path(row["root"])
        if not all(shutil.which(x) for x in ["ffmpeg", "ffprobe"]):
            return update("Failed", error="Install FFmpeg and ffprobe on PATH.")
        for fmt in ["FLAC", "MP3"]:
            existing = root / (output_stem(t) + "." + fmt.lower())
            if (
                existing.is_file()
                and not existing.is_symlink()
                and r.format in (fmt, "Best available")
            ):
                try:
                    quality = validate(
                        existing,
                        Candidate(
                            user="",
                            filename=existing.name,
                            size=existing.stat().st_size,
                        ),
                        t,
                        r,
                    )
                except Exception:
                    continue
                return update(
                    "Already exists", 100, path=str(existing), verified=quality
                )
        if row.get("chosen"):
            items = [Candidate(**row["chosen"])]
        else:
            reports = []
            update("Searching", searches=[], searchProgress=None)
            for batch in self.provider.search(t, r, update):
                items, counts = rank(batch.files, t, r)
                reports.append(
                    dict(
                        query=batch.query,
                        seconds=batch.elapsed,
                        peers=batch.peers,
                        files=len(batch.files),
                        locked=batch.locked,
                        outcome=batch.outcome,
                        counts=counts,
                        best=items[0].score if items else None,
                    )
                )
                update("Matching", searches=reports.copy(), searchProgress=None)
                if batch.outcome in ("Search failed", "Finalization timed out"):
                    return update("Failed", error=batch.outcome + ". Retry the search.")
                if items:
                    break
            else:
                if any(x["files"] for x in reports):
                    reason = "No files passed the filters. See search details."
                elif any(x["locked"] for x in reports):
                    reason = "Only locked files returned."
                else:
                    reason = "No files returned by the search service."
                return update("Unavailable", error=reason)
            if items[0].score < r.threshold:
                return update(
                    "Awaiting review", choices=[c.model_dump() for c in items]
                )
            items = [c for c in items if c.score >= r.threshold]
        for attempt, c in enumerate(items[:3]):
            update("Queued", score=c.score, source=c.user, size=c.size)
            try:
                path = self.provider.fetch(c, update)
                update("Validating", 99)
                quality = validate(path, c, t, r)
            except Cancel:
                raise
            except Exception:
                if attempt + 1 < min(3, len(items)):
                    self.quit.wait(2**attempt)
                continue
            with self.lock:
                update("Saving", 99)
                target = publish(path, root, t, c.fmt)
                update(
                    "Completed",
                    100,
                    path=str(target),
                    verified=quality,
                    finished=datetime.now().isoformat(timespec="seconds"),
                )
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass  # private staging is also cleaned at shutdown
            return
        update(
            "Failed", error="Sources failed transfer or audio validation. Retry later."
        )
