import pytest
from fastapi import HTTPException

from app.music import Candidate, Request, Track, output_stem, rank
from app.providers import Source, preview
from app.transport import Soulseek


def test_manual_album_search(tmp_path, monkeypatch):
    t, plain = preview(
        Source(value="dark - nightmare album: nightmare EP\nShe Past Away - Rituel")
    )
    assert t == Track(
        artist="dark", title="nightmare", album="nightmare EP", require_album=True
    )
    assert not plain.require_album
    assert output_stem(t) == "dark - nightmare [nightmare EP]"
    assert output_stem(plain) == "She Past Away - Rituel"
    daemon = Soulseek(tmp_path)
    monkeypatch.setattr(daemon, "_search_once", lambda query, update: query)
    assert list(daemon.search(t, Request(tracks=[t]), lambda *_: None)) == [
        "dark nightmare EP",
        "dark nightmare EP flac",
    ]


def test_album_filter():
    t = preview(Source(value='Dark - Nightmare ALBUM: "Nightmare EP"'))[0]
    files = [
        Candidate(filename=f, user="peer", size=5000)
        for f in [
            r"Dark\2020 - Nightmare_EP [FLAC]\CD1\01 - Nightmare.flac",
            "Dark - Nightmare EP - 01 - Nightmare.flac",
            "Other Album/Dark - Nightmare.flac",
            "Nightmare Epitaph/Dark - Nightmare.flac",
            "Nightmare EP/Dark - Nightmare (Live).flac",
            "Dark - Nightmare EP.flac",
        ]
    ]
    matches, counts = rank(files, t, Request(tracks=[t]))
    assert matches == files[:2]
    assert counts == {
        "Auto-match": 2,
        "Album mismatch": 2,
        "Version mismatch": 1,
        "Missing independent title": 1,
    }


def test_empty_album():
    with pytest.raises(HTTPException, match="Artist - Title"):
        preview(Source(value="Dark - Nightmare album:"))
