import csv
import io
import re
from typing import Protocol
from urllib.parse import parse_qs, urlsplit

import httpx
import keyring
from fastapi import HTTPException
from pydantic import BaseModel, Field

from .music import Track


class Source(BaseModel):
    value: str = Field(min_length=1, max_length=1000000)
    csv: bool = False


class PlaylistProvider(Protocol):
    def extract(self, source: Source) -> list[Track]: ...


def parse_line(line: str, *, manual: bool = False) -> Track:
    artist, sep, title = re.sub(r"^\d+[.)]\s+", "", line).partition(" - ")
    if not sep or not artist.strip() or not title.strip():
        raise ValueError()
    if manual:
        parts = re.split(r"\s+album\s*:\s*", title, maxsplit=1, flags=re.I)
        if len(parts) == 2:
            title, album = parts
            if len(album) >= 2 and album[0] == album[-1] == '"':
                album = album[1:-1].strip()
            if not title.strip() or not any(c.isalnum() for c in album):
                raise HTTPException(400, "Use Artist - Title album: Album Name.")
            return Track(artist=artist, title=title, album=album, require_album=True)
    return Track(artist=artist, title=title)


class Local:
    def extract(self, source: Source) -> list[Track]:
        if source.csv:
            reader = csv.DictReader(
                io.StringIO(source.value.lstrip("\ufeff")), strict=True
            )
            return [
                Track(**{k.strip().lower(): v for k, v in row.items() if k and v})
                for row in reader
            ]
        return [
            parse_line(x.strip(), manual=True)
            for x in source.value.splitlines()
            if x.strip()
        ]


class Youtube:
    def extract(self, source: Source) -> list[Track]:
        id = parse_qs(urlsplit(source.value).query).get("list", [""])[0]
        if not re.fullmatch("[a-zA-Z0-9_-]{5,100}", id):
            raise ValueError()
        try:
            key = keyring.get_password("Soundwell.providers", "youtube")
        except Exception:
            key = None
        if not key:
            raise HTTPException(
                400, "Add a YouTube Data API key in Settings or import CSV."
            )
        token = ""
        rows = []
        with httpx.Client(timeout=12, trust_env=False) as client:
            for _ in range(100):
                response = client.get(
                    "https://www.googleapis.com/youtube/v3/playlistItems",
                    params=dict(
                        part="snippet",
                        playlistId=id,
                        maxResults=50,
                        pageToken=token,
                        key=key,
                    ),
                )
                if response.status_code != 200:
                    raise HTTPException(
                        400,
                        "YouTube denied access. Check visibility, key and quota or use CSV.",
                    )
                data = response.json()
                for item in data["items"]:
                    s = item["snippet"]
                    try:
                        if s["title"] in ("Deleted video", "Private video"):
                            raise ValueError()
                        if " - " in s["title"]:
                            track = parse_line(s["title"])
                        else:
                            track = Track(
                                artist=s["videoOwnerChannelTitle"].removesuffix(
                                    " - Topic"
                                ),
                                title=s["title"],
                            )
                    except (KeyError, ValueError):
                        raise HTTPException(
                            400,
                            f"Cannot identify YouTube item {len(rows) + 1}. Import a corrected CSV.",
                        )
                    rows.append(track)
                token = data.get("nextPageToken")
                if not token:
                    return rows
        raise HTTPException(400, "Split playlists over 5,000 tracks.")


def detect(s: Source) -> PlaylistProvider:
    if s.csv or not s.value.strip().lower().startswith(("https://", "http://")):
        return Local()
    host = urlsplit(s.value.strip()).hostname
    if host in {
        "youtube.com",
        "www.youtube.com",
        "music.youtube.com",
        "youtu.be",
        "m.youtube.com",
    }:
        return Youtube()
    if host in {"open.spotify.com", "tidal.com", "listen.tidal.com", "www.tidal.com"}:
        raise HTTPException(
            400,
            "This provider is not connected yet. Import artist,title CSV or paste Artist - Title lines.",
        )
    raise HTTPException(400, "Unsupported URL. Try a public YouTube playlist or CSV.")


def preview(source: Source):
    try:
        rows = detect(source).extract(source)
        if not 1 <= len(rows) <= 5000:
            raise ValueError()
        return rows
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            400,
            "Cannot read all tracks. Use Artist - Title lines, CSV with artist,title headers or check playlist access.",
        )
