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
            return {"isComplete": True}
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
    matches = daemon.search(t, Request(tracks=[t]), lambda *_: None)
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
