from unittest.mock import Mock

import pytest

from app.music import Candidate, Request, SearchBatch, Track, review_choices
from app.queue import Queue
from app.transport import Demo

track = Track(artist="DANCING PLAGUE", title="Fall Apart With You")
name = "Dancing Plague - Fall Apart With You"


def source(user="one", fmt="mp3", **kwargs):
    return Candidate(user=user, filename=name + "." + fmt, size=123456, **kwargs)


def run(queue, row):
    row["status"] = "Searching"
    queue.process(row)


def test_review_survives_restart_and_approves_only_one_file(tmp_path, monkeypatch):
    provider = Demo(tmp_path)
    monkeypatch.setattr("app.transport.time.sleep", lambda _: None)
    provider.search = Mock(
        return_value=[
            SearchBatch(name, [source(bitrate=320), source("two", bitrate=192)], 1, 2),
            SearchBatch(name + " flac", [], 1, 0),
        ]
    )
    provider.fetch = Mock(wraps=provider.fetch)
    queue = Queue(tmp_path, provider)
    queue.add(Request(tracks=[track, track]), tmp_path / "Music")
    row, other = queue.rows.values()
    run(queue, row)
    assert row["status"] == "Awaiting review"
    assert len(row["searches"]) == 2
    assert row["searches"][0]["formats"] == {"MP3": 2}
    assert [c["bitrate"] for c in row["choices"]] == [320, 192]
    assert row["choices"][0]["reasons"] == ["Format mismatch"]
    provider.fetch.assert_not_called()
    queue.db.dispose()
    queue = Queue(tmp_path, provider)
    row, other = queue.rows.values()
    queue.command(row["id"], "choose", 0)
    run(queue, row)
    assert row["status"] == "Completed"
    assert row["savedFormat"] == "MP3" and row["path"].endswith(".mp3")
    assert row["settings"]["format"] == other["settings"]["format"] == "FLAC"
    provider.fetch.assert_called_once()
    provider.search.assert_called_once()
    queue.db.dispose()


@pytest.mark.parametrize("kind", ["empty", "unsupported", "retry failure", "quality"])
def test_review_or_no_results(tmp_path, kind):
    provider = Demo(tmp_path)

    def search(*args):
        files = {
            "empty": [],
            "unsupported": [source(fmt="wav")],
            "retry failure": [source()],
            "quality": [source(bitrate=128)],
        }
        yield SearchBatch(name, files[kind], 1, 1)
        if kind == "retry failure":
            raise TimeoutError()

    provider.search = search
    provider.fetch = Mock()
    queue = Queue(tmp_path, provider)
    req = (
        Request(tracks=[track], format="MP3", quality="320 kbps")
        if kind == "quality"
        else Request(tracks=[track])
    )
    queue.add(req, tmp_path)
    row = next(iter(queue.rows.values()))
    run(queue, row)
    if kind == "empty":
        assert row["status"] == "Unavailable"
    else:
        assert row["status"] == "Awaiting review"
        if kind == "unsupported":
            assert not row["choices"]
            with pytest.raises(ValueError):
                queue.command(row["id"], "choose", 0)
        elif kind == "quality":
            assert row["choices"][0]["reasons"] == ["Quality below minimum"]
        else:
            assert row["choices"][0]["format"] == "MP3"
        queue.command(row["id"], "skip", -1)
        assert row["status"] == "Unavailable" and not row["choices"]
    provider.fetch.assert_not_called()
    queue.db.dispose()


def test_size_limit_and_deduplication():
    result = review_choices(
        [source(), source(), source().model_copy(update={"size": 999999999})],
        track,
        Request(tracks=[track]),
    )
    assert len(result) == 1
