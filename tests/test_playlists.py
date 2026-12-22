from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.providers import Source, preview
from app.server import application

MUSIC = "https://music.youtube.com/playlist?list=PLabcde"
VIDEO = "https://youtu.be/example?list=PLabcde&index=3"


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setattr("app.providers.keyring.get_password", lambda *_: None)


def test_music_without_login(tmp_path):
    origin = "http://127.0.0.1:8000"
    song = {
        "title": "Rain (Live)",
        "artists": [{"name": "Echo"}],
        "album": {"name": "Sky"},
        "duration_seconds": 186,
        "videoId": "video",
    }
    data = {
        "tracks": [song, {"title": "Lost", "isAvailable": False}, song],
        "trackCount": 3,
    }
    with (
        patch("ytmusicapi.YTMusic") as music,
        TestClient(
            application(tmp_path, False, origin, "test"), base_url=origin
        ) as client,
    ):
        music.return_value.get_playlist.return_value = data
        assert not client.get("/api/state").json()["online"]
        response = client.post(
            "/api/preview", headers={"x-music": "local"}, json={"value": MUSIC}
        )
        music.return_value.get_playlist.assert_called_once_with("PLabcde", limit=5001)
        rows = response.json()
        assert [x["position"] for x in rows] == [1, 2, 3]
        assert rows[1]["unavailable"]
        assert rows[0]["video_id"] == rows[2]["video_id"] == "video"
        assert rows[0]["album"] == "Sky" and rows[0]["duration"] == 186
        assert rows[0]["title"] == "Rain (Live)" and rows[0]["artist"] == "Echo"


@pytest.mark.parametrize("url", [VIDEO, MUSIC])
def test_flat_preview(url):
    with (
        patch("app.providers.music_playlist", side_effect=TimeoutError),
        patch("yt_dlp.YoutubeDL") as video,
    ):
        reader = video.return_value.__enter__.return_value
        reader.extract_info.return_value = {
            "entries": [
                {"title": "Echo - Rain (Remix) [HD]", "duration": 199.5},
                None,
                {"title": "[Private video]"},
                {"title": "Glow", "channel": "Music Blog"},
            ]
        }
        rows = preview(Source(value=url))
        reader.extract_info.assert_called_once_with(
            "https://www.youtube.com/playlist?list=PLabcde", download=False
        )
        assert video.call_args.args[0]["skip_download"]
        assert rows[0].title == "Rain (Remix)" and rows[0].duration == 199
        assert rows[1].unavailable and rows[2].unavailable
        assert rows[3].review and rows[3].artist == "Music Blog"


def test_truncated_fallback():
    song = {"title": "Echo - Rain"}
    with (
        patch("app.providers.music_playlist", return_value=([song], 3)),
        patch("app.providers.video_playlist", return_value=([song] * 2, 2)),
    ):
        rows = preview(Source(value=MUSIC))
        assert len(rows) == 2 and "2 of 3" in rows[0].warning


def test_over_limit():
    with (
        patch("app.providers.video_playlist", return_value=([], 5001)),
        pytest.raises(HTTPException, match="5,000"),
    ):
        preview(Source(value=VIDEO))


def test_safe_error():
    with patch("app.providers.video_playlist", side_effect=RuntimeError("sensitive")):
        with pytest.raises(HTTPException, match="visibility") as exc:
            preview(Source(value=VIDEO))
        assert "sensitive" not in str(exc.value)


def test_full_playlist_and_queue_positions(tmp_path):
    from app.music import Request
    from app.queue import Queue
    from app.transport import Demo

    items = [{"title": "Echo - Rain"}] * 5000
    with patch("app.providers.video_playlist", return_value=(items, 5000)):
        rows = preview(Source(value=VIDEO))
    assert len(rows) == 5000
    queue = Queue(tmp_path, Demo(tmp_path))
    try:
        queue.add(
            Request(tracks=[rows[9].model_dump(), rows[-1].model_dump()]), tmp_path
        )
        assert [row["position"] for row in queue.rows.values()] == [10, 5000]
    finally:
        queue.db.dispose()


@pytest.mark.parametrize(
    "title,channel,expected,review",
    [
        ("Rain (Official) - Echo", "Echo - OFFICIAL", "Rain", True),
        ('Echo: "Rain" #label #genre', "Label", "Rain", True),
        ("Echo - 'Rain' (Official Video)", "Label", "Rain", False),
        ("Echo - Rain (Live) (Official Lyric Video)", "Echo", "Rain (Live)", False),
    ],
)
def test_video_titles(title, channel, expected, review):
    from app.providers import entry

    row = entry({"title": title, "channel": channel}, 1)
    assert (row.artist, row.title, row.review) == ("Echo", expected, review)


def test_missing_reader_returns_repair_instructions(tmp_path):
    origin = "http://127.0.0.1:8000"
    with (
        TestClient(
            application(tmp_path, False, origin, "test"), base_url=origin
        ) as client,
        patch.dict("sys.modules", {"yt_dlp": None, "ytmusicapi": None}),
    ):
        response = client.post(
            "/api/preview", headers={"x-music": "local"}, json={"value": VIDEO}
        )
        assert response.status_code == 503
        assert "uv sync --locked" in response.json()["detail"]


def test_music_import_failure_does_not_block_video():
    with (
        patch.dict("sys.modules", {"ytmusicapi": None}),
        patch(
            "app.providers.video_playlist", return_value=([{"title": "Echo - Rain"}], 1)
        ),
    ):
        assert preview(Source(value=MUSIC))[0].title == "Rain"
