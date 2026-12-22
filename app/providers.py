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


class PlaylistRow(BaseModel):
    position: int = Field(ge=1, le=5000)
    title: str
    artist: str = ""
    album: str = ""
    duration: int = 0
    video_id: str = ""
    review: bool = False
    unavailable: bool = False
    warning: str = ""
    provider: str = ""


class PlaylistProvider(Protocol):
    def extract(self, source: Source) -> list[Track] | list[PlaylistRow]: ...


def parse_line(line: str, *, manual: bool = False) -> Track:
    artist, sep, title = re.sub(r"^\d+[.)]\s+", "", line).partition(" - ")
    if not sep or not artist.strip() or not title.strip():
        raise ValueError()
    if manual:
        parts = re.split(r"\s+album\s*:\s*", title, maxsplit=1, flags=re.IGNORECASE)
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


LIMIT = 5000
NOISE = re.compile(
    r"\s*(?:\(|\[)(?:official(?: (?:music |lyric )?(?:video|audio))?|HD)(?:\)|\])\s*$",
    re.IGNORECASE,
)


def entry(data, position):
    title = str(data.get("title") or "").strip()
    row = PlaylistRow(
        position=position,
        title=title or "Unknown title",
        video_id=data.get("videoId") or data.get("id") or "",
    )
    if (
        not data
        or data.get("isAvailable") is False
        or data.get("availability")
        in {"private", "premium_only", "subscriber_only", "needs_auth"}
        or title.lower().strip("[]") in {"deleted video", "private video"}
    ):
        row.unavailable = True
        if not title:
            row.title = "Unavailable"
        return row

    row.title = NOISE.sub("", title).strip() or title
    artists = [
        a["name"]
        for a in data.get("artists") or []
        if isinstance(a, dict) and a.get("name")
    ]
    album = data.get("album")
    row.album = (album.get("name") if isinstance(album, dict) else album) or ""
    seconds = data.get("duration_seconds", data.get("duration"))
    if isinstance(seconds, (int, float)) and 0 < seconds <= 86400:
        row.duration = int(seconds)
    channel = data.get("channel") or data.get("uploader") or ""
    credit = (
        artists[0]
        if artists
        else re.sub(r" - (?:topic|official)$", "", channel, flags=re.IGNORECASE)
    )
    quoted = re.fullmatch(r'([^:]+):\s*["“]([^"”]+)["”](?:\s+#[^\s]+)*', row.title)
    if artists and row.album:
        row.artist = ", ".join(artists)
    elif quoted:
        row.artist, row.title = (part.strip() for part in quoted.groups())
        row.review = True
    elif " - " in row.title:
        left, right = (part.strip() for part in row.title.split(" - ", 1))
        if (
            right.casefold() == credit.casefold()
            and left.casefold() != credit.casefold()
        ):
            row.artist, row.title = right, NOISE.sub("", left).strip()
            row.review = True
        else:
            row.artist, row.title = left, right
            row.review = bool(artists and left.casefold() != credit.casefold())
        if (
            len(row.title) > 2
            and row.title[0] in ("'", '"')
            and row.title[0] == row.title[-1]
        ):
            row.title = row.title[1:-1].strip()
    elif artists:
        row.artist = ", ".join(artists)
    else:
        row.artist = channel.removesuffix(" - Topic").strip()
        row.review = not channel.endswith(" - Topic")
    if (
        not row.artist
        or not row.title
        or len(row.artist) > 150
        or len(row.title) > 200
        or len(row.album) > 200
    ):
        row.review = True
    return row


def music_playlist(playlist_id):
    from ytmusicapi import YTMusic

    result = YTMusic().get_playlist(playlist_id, limit=LIMIT + 1)
    return result["tracks"], result.get("trackCount")


def video_playlist(playlist_id):
    from yt_dlp import YoutubeDL

    options = {
        "extract_flat": "in_playlist",
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
        "cachedir": False,
        "playlistend": LIMIT + 1,
        "socket_timeout": 12,
        "retries": 1,
        "extractor_retries": 1,
        "proxy": "",
    }
    with YoutubeDL(options) as reader:
        result = reader.extract_info(
            "https://www.youtube.com/playlist?list=" + playlist_id, download=False
        )
        return list(result["entries"]), result.get("playlist_count")


def official_playlist(playlist_id):
    key = keyring.get_password("Soundwell.providers", "youtube")
    if not key:
        return [], None
    token = ""
    rows = []
    total = None
    with httpx.Client(timeout=12, trust_env=False) as client:
        for _ in range(100):
            try:
                response = client.get(
                    "https://www.googleapis.com/youtube/v3/playlistItems",
                    params={
                        "part": "snippet",
                        "playlistId": playlist_id,
                        "maxResults": 50,
                        "pageToken": token,
                        "key": key,
                    },
                )
            except httpx.HTTPError:
                if rows:
                    return rows, max(total or 0, len(rows) + 1)
                raise
            if response.status_code != 200:
                if rows:
                    return rows, total or len(rows) + 1
                raise HTTPException(
                    400, "YouTube denied access. Check visibility, key and quota."
                )
            data = response.json()
            total = data.get("pageInfo", {}).get("totalResults", total)
            for item in data["items"]:
                s = item.get("snippet") or {}
                rows.append(
                    {
                        "title": s.get("title"),
                        "channel": s.get("videoOwnerChannelTitle"),
                        "id": (s.get("resourceId") or {}).get("videoId"),
                        "position": s.get("position", len(rows)) + 1,
                    }
                    if s
                    else {}
                )
            token = data.get("nextPageToken")
            if not token:
                return rows, total
    raise HTTPException(400, "Split playlists over 5,000 tracks.")


class Youtube:
    def extract(self, source: Source) -> list[PlaylistRow]:
        url = urlsplit(source.value.strip())
        playlist_id = parse_qs(url.query).get("list", [""])[0]
        if not re.fullmatch("[a-zA-Z0-9_-]{5,100}", playlist_id):
            raise HTTPException(400, "Paste a YouTube playlist link containing list=.")
        readers = [("yt-dlp", video_playlist)]
        if url.hostname == "music.youtube.com":
            readers.insert(0, ("YouTube Music", music_playlist))
        readers.append(("YouTube Data API", official_playlist))
        failures = []
        partial = []
        expected = 0
        from yt_dlp.utils import YoutubeDLError
        from ytmusicapi.exceptions import YTMusicError

        for provider, read in readers:
            try:
                items, total = read(playlist_id)
                expected = max(expected, total or 0, len(items))
                if expected > LIMIT:
                    raise HTTPException(400, "Split playlists over 5,000 tracks.")
                rows = []
                for i, item in enumerate(items, 1):
                    try:
                        item = item or {}
                        position = (
                            item.get("position") or item.get("playlist_index") or i
                        )
                        row = entry(item, position)
                    except (ValueError, TypeError, AttributeError, KeyError):
                        row = PlaylistRow(
                            position=i, title="Unrecognized entry", review=True
                        )
                    rows.append(row)
                if not rows:
                    continue
                rows[0].provider = provider
                if len(rows) == expected:
                    return rows
                if len(rows) > len(partial):
                    partial = rows
            except HTTPException:
                if not partial or expected > LIMIT:
                    raise
            except (
                YoutubeDLError,
                YTMusicError,
                keyring.errors.KeyringError,
                httpx.HTTPError,
                OSError,
                RuntimeError,
                ValueError,
                LookupError,
                TypeError,
                AttributeError,
            ) as exc:
                # Third-party messages can contain URLs or credentials.
                failures.append(f"{provider} ({type(exc).__name__})")
        if partial:
            partial[0].warning = (
                f"Incomplete playlist. Received {len(partial)} of {expected} entries. "
                "Check the order before downloading."
            )
            return partial
        raise HTTPException(
            400,
            "No playlist entries could be read. Check the link, public visibility and connection. Private playlists require sign-in, which is not supported."
            + (" Failed readers: " + ", ".join(failures) if failures else ""),
        )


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
        if not 1 <= len(rows) <= LIMIT:
            raise ValueError()
        return rows
    except HTTPException:
        raise
    except (ValueError, TypeError, csv.Error, AttributeError):
        raise HTTPException(
            400,
            "Cannot read all tracks. Use Artist - Title lines, CSV with artist,title headers or check playlist access.",
        )
