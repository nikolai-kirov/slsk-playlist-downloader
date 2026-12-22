from uuid import uuid4

import httpx
import pytest

from app.music import Request, Track
from app.providers import Source, preview
from app.queue import Cancel
from app.transport import Soulseek


@pytest.mark.parametrize("cancel", [True, False])
def test_transport(tmp_path, monkeypatch, cancel):
    daemon = Soulseek(tmp_path)
    daemon.stage = tmp_path
    monkeypatch.setattr("app.transport.time.sleep", lambda *_: None)
    search = "searches/" + str(uuid4())
    transfer = "transfers/downloads/test%20peer/" + str(uuid4())
    file = {
        "filename": "Echo - Rain.flac",
        "size": 4,
        "bitDepth": 16,
        "sampleRate": 44100,
        "length": 180,
    }
    calls = []

    def call(method, path, **options):
        calls.append((method, path))
        if method in ("PUT", "DELETE"):
            return
        if path == "server":
            return {"isLoggedIn": True}
        if path == "searches":
            assert options["json"]["searchText"] == "Echo Rain"
            return {"id": search.split("/")[-1]}
        if path == search:
            return {"isComplete": True, "endedAt": "2026-12-22T00:00:00Z"}
        if path == search + "/responses":
            return [{"username": "test peer", "files": [file]}]
        if method == "POST":
            assert options["json"] == [{"filename": file["filename"], "size": 4}]
            return {"enqueued": [{"id": transfer.split("/")[-1]}]}
        assert path == transfer
        (tmp_path / "Rain.flac").write_bytes(b"fLaC")
        return {
            "state": "Completed, Succeeded",
            "bytesTransferred": 4,
            "averageSpeed": 2,
        }

    monkeypatch.setattr(daemon, "call", call)
    t = Track(artist="Echo", title="Rain")
    matches = next(daemon.search(t, Request(tracks=[t]), lambda *_, **kw: None)).files
    assert matches[0].seconds == 180
    assert ("DELETE", search) in calls

    def update(*_):
        if cancel:
            raise Cancel()

    if cancel:
        with pytest.raises(Cancel):
            daemon.fetch(matches[0], update)
        assert ("DELETE", transfer) in calls
    else:
        assert daemon.fetch(matches[0], update) == tmp_path / "Rain.flac"


def test_pagination(monkeypatch):
    monkeypatch.setattr("app.providers.music_playlist", lambda _: ([], None))
    monkeypatch.setattr("app.providers.video_playlist", lambda _: ([], None))
    monkeypatch.setattr("app.providers.keyring.get_password", lambda *_: "fixture")

    def get(self, url, params):
        assert url == "https://www.googleapis.com/youtube/v3/playlistItems"
        page = params["pageToken"]
        return httpx.Response(
            200,
            json={
                "items": [{"snippet": {"title": "Echo - " + (page or "One")}}],
                "nextPageToken": "" if page else "Two",
            },
        )

    monkeypatch.setattr(httpx.Client, "get", get)
    assert [
        x.title
        for x in preview(Source(value="https://music.youtube.com/playlist?list=abcdef"))
    ] == ["One", "Two"]


def test_wait_for_persisted_results(tmp_path, monkeypatch):
    from app.music import rank

    daemon = Soulseek(tmp_path)
    monkeypatch.setattr("app.transport.time.sleep", lambda *_: None)
    polls = 0
    queries = []

    def call(method, path, **options):
        nonlocal polls
        if method == "DELETE":
            return
        if path == "server":
            return {"isLoggedIn": True}
        if path == "searches":
            assert options["json"]["searchTimeout"] == 15_000
            queries.append(options["json"]["searchText"])
            return {"id": str(uuid4())}
        if path.endswith("/responses"):
            assert polls == 18
            return [
                {
                    "username": "peer",
                    "files": [
                        {"filename": name, "size": 35000000, "length": 296}
                        for name in [
                            "She Past Away - Rituel.flac",
                            r"She Past Away\Music\02. Rituel.flac",
                            "She Past Away - Rituel (Aahan Remix).flac",
                            "She Past Away - Rituel.mp3",
                        ]
                    ],
                }
            ]
        polls += 1
        return {
            "isComplete": polls >= 16,
            "endedAt": "done" if polls == 18 else None,
            "fileCount": 4,
        }

    monkeypatch.setattr(daemon, "call", call)
    t = Track(artist="She Past Away", title="Rituel")
    r = Request(tracks=[t])
    batch = next(daemon.search(t, r, lambda *_, **kw: None))
    matches, counts = rank(batch.files, t, r)
    assert [c.score for c in matches] == [100, 100]
    assert counts == {"Auto-match": 2, "Version mismatch": 1, "Format mismatch": 1}
    assert queries == ["She Past Away Rituel"]


@pytest.mark.parametrize("timeout", [False, True])
def test_search_retry_and_diagnostics(tmp_path, monkeypatch, timeout):
    from app.queue import Queue

    daemon = Soulseek(tmp_path)
    monkeypatch.setattr("app.transport.time.sleep", lambda *_: None)
    queries = []

    def call(method, path, **options):
        if method in ("PUT", "DELETE"):
            return
        if path == "server":
            return {"isLoggedIn": True}
        if path == "searches":
            assert options["json"]["searchTimeout"] == 15_000
            queries.append(options["json"]["searchText"])
            return {"id": str(uuid4())}
        if path.endswith("/responses"):
            assert not timeout
            return [
                {
                    "username": "peer",
                    "lockedFileCount": 2,
                    "files": [{"filename": "02. Rituel.flac", "size": 30000000}],
                }
            ]
        return {"isComplete": not timeout, "endedAt": None if timeout else "done"}

    monkeypatch.setattr(daemon, "call", call)
    q = Queue(tmp_path, daemon)
    q.add(Request(tracks=[Track(artist="She Past Away", title="Rituel")]), tmp_path)
    row = next(iter(q.rows.values()))
    row["status"] = "Searching"
    q.process(row)
    if timeout:
        assert row["status"] == "Failed"
        assert len(queries) == 1
        assert "timed out" in row["error"]
    else:
        assert queries == ["She Past Away Rituel", "She Past Away Rituel flac"]
        assert row["status"] == "Awaiting review"
        assert len(row["choices"]) == 1
        assert row["choices"][0]["reasons"] == ["Low confidence"]
        assert row["searches"][1]["counts"] == {"Low confidence": 1}
        assert row["searches"][0]["locked"] == 2
    q.db.dispose()
