import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.music import Candidate, Request, Track, confidence, eligible, safe, validate
from app.providers import Source, Youtube, detect, preview
from app.queue import Queue
from app.server import application
from app.transport import Demo

track = Track(artist="Écho", title="Rain")
req = Request(tracks=[track])


def item(name):
    return Candidate(filename=name, user="test", size=123)


@pytest.mark.parametrize(
    "version",
    [
        "Live",
        "Remix",
        "Acoustic",
        "Radio Edit",
        "Instrumental",
        "Extended Mix",
        "Cover",
        "Remastered",
    ],
)
def test_versions(version):
    assert confidence(track, item(f"Echo - Rain ({version}).flac")) == 0
    assert confidence(track, item("01 Echo - Rain.flac")) == 100


def test_quality():
    assert not eligible(item("Rain.mp3"), req)
    assert not eligible(item("Rain.exe"), req)
    assert not eligible(
        item("Rain.flac"), Request(tracks=[track], quality="Minimum CD quality"), True
    )
    assert safe("CON") == "_CON"
    assert "/" not in safe("../foo")
    assert safe("A:B?") == "A_B_"


def test_import():
    assert isinstance(
        detect(Source(value="https://music.youtube.com/playlist?list=abcdef")), Youtube
    )
    assert preview(Source(csv=True, value="Artist,Title\nÉcho,Rain")) == [track]
    with pytest.raises(HTTPException):
        preview(Source(value="Good - Title\nBad"))
    with pytest.raises(HTTPException):
        preview(Source(value="https://youtube.com.evil.example/playlist?list=abcdef"))


def test_api(tmp_path):
    origin = "http://127.0.0.1:8000"
    with TestClient(
        application(tmp_path, True, origin, "unused"), base_url=origin
    ) as client:
        assert client.post("/api/preview").status_code == 403
        assert (
            client.get(
                "/api/state", headers={"origin": "https://example.com"}
            ).status_code
            == 403
        )
        client.headers["x-music"] = "local"
        assert client.post("/api/preview", json={"value": "Écho - Rain"}).json() == [
            track.model_dump()
        ]
        assert client.post("/api/control/pause").is_success
        assert client.post("/api/jobs", json=req.model_dump()).is_success
        row = client.get("/api/state").json()["rows"][0]
        assert client.post("/api/control/cancel?id=" + row["id"]).is_success
        assert (
            client.get("/api/export/" + row["batch"] + "/json").json()[0]["status"]
            == "Cancelled"
        )
        assert client.get("/api/export/" + row["batch"] + "/m3u8").text.startswith(
            "#EXTM3U"
        )
        assert client.post("/api/control/retry?id=" + row["id"]).is_success
        assert client.get("/api/state").json()["rows"][0]["status"] == "Pending"


def test_corrupt(tmp_path):
    path = tmp_path / "bad.flac"
    path.write_bytes(b"X" * 123)
    with pytest.raises(Exception):
        validate(path, item("bad.flac"), track, req)


def test_recovery(tmp_path):
    q = Queue(tmp_path, Demo(tmp_path))
    q.add(req, tmp_path)
    row = next(iter(q.rows.values()))
    q.save(row, status="Downloading", progress=45)
    q.db.dispose()
    restart = Queue(tmp_path, Demo(tmp_path))
    assert restart.rows[row["id"]]["status"] == "Pending"
    restart.db.dispose()
