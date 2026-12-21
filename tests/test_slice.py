import time

import pytest

from app.music import Request, Track
from app.queue import Queue
from app.transport import Demo


@pytest.mark.parametrize("fmt", ["FLAC", "MP3"])
def test_slice(tmp_path, fmt):
    q = Queue(tmp_path, Demo(tmp_path))
    req = Request(tracks=[Track(artist="River", title="Glow")], format=fmt)
    q.add(req, tmp_path / "Music")
    q.worker.start()
    row = next(iter(q.rows.values()))
    for i in range(100):
        if row["status"] in ["Completed", "Failed"]:
            break
        time.sleep(0.15)
    q.quit.set()
    q.worker.join()
    assert row["status"] == "Completed", row
    assert (tmp_path / "Music" / ("River - Glow." + fmt.lower())).stat().st_size > 100
    q.db.dispose()
    q = Queue(tmp_path, Demo(tmp_path))
    assert q.rows[row["id"]]["verified"]
    q.add(req, tmp_path / "Music")
    item = list(q.rows.values())[-1]
    item["status"] = "Searching"
    q.process(item)
    assert item["status"] == "Already exists"
    q.db.dispose()
