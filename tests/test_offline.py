import os
import time

import pytest

from app.server import Settings
from app.transport import Soulseek


@pytest.mark.skipif(not os.getenv("SLSKD_EXE"), reason="Needs upstream binary")
def test_managed_daemon(tmp_path):
    daemon = Soulseek(tmp_path)
    try:
        daemon.start(
            Settings(root=str(tmp_path), user="offline-fixture"), "unused", offline=True
        )
        for _ in range(60):
            try:
                state = daemon.call("GET", "server")
                break
            except Exception:
                time.sleep(0.25)
        else:
            pytest.fail("No authenticated response")
        assert state["isLoggedIn"] is False
        assert daemon.client.get(
            "server", headers={"X-API-Key": "invalid"}
        ).status_code in (401, 403)
        process = daemon.process
    finally:
        daemon.stop()
    assert process.poll() is not None
