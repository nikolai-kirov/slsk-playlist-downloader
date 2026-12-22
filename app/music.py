import json
import re
import shutil
import subprocess
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal, Protocol

import mutagen
from pydantic import BaseModel, ConfigDict, Field


class Track(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    artist: str = Field(min_length=1, max_length=150)
    title: str = Field(min_length=1, max_length=200)
    album: str = Field(default="", max_length=200)
    require_album: bool = False
    duration: int = Field(default=0, ge=0, le=86400)
    isrc: str = ""
    position: int | None = Field(default=None, ge=1, le=5000)


class Request(BaseModel):
    tracks: list[Track] = Field(min_length=1, max_length=5000)
    format: Literal["FLAC", "MP3", "Best available"] = "FLAC"
    quality: Literal[
        "Best available",
        "Prefer 16-bit / 44.1 kHz",
        "Prefer 24-bit",
        "Minimum CD quality",
        "320 kbps",
        "Minimum 256 kbps",
        "V0",
    ] = "Best available"
    maximum: int = Field(default=200, ge=1, le=1000)
    threshold: int = Field(default=90, ge=75, le=100)


class Candidate(BaseModel):
    user: str
    filename: str
    size: int
    score: int = 0
    depth: int = 0
    rate: int = 0
    bitrate: int = 0
    seconds: int = 0
    free: bool = False
    queue: int = 0
    speed: int = 0

    @property
    def fmt(self):
        return Path(self.filename).suffix[1:].upper()


@dataclass
class SearchBatch:
    query: str
    files: list[Candidate]
    elapsed: float
    peers: int
    locked: int = 0
    outcome: str = "Complete"


class DownloadProvider(Protocol):
    def online(self) -> bool: ...
    def search(
        self, track: Track, request: Request, update
    ) -> Iterator[SearchBatch]: ...
    def fetch(self, c: Candidate, update) -> Path: ...


def norm(value: str) -> str:
    return " ".join(
        re.findall(
            r"[^\W_]+",
            unicodedata.normalize("NFKD", value.casefold()).translate(
                dict.fromkeys(range(768, 880))
            ),
        )
    )


def versions(s):
    return set(
        re.findall(
            r"\b(?:live|remix|mix|acoustic|instrumental|extended|radio|edit|remaster(?:ed)?|cover|karaoke|demo|sped up|slowed)\b",
            norm(s),
        )
    )


def _match(t: Track, c: Candidate) -> tuple[int, str]:
    path = c.filename.replace("\\", "/").split("/")
    stem = Path(path[-1]).stem
    if not norm(stem).startswith(norm(t.artist) + " "):
        stem = re.sub(r"^\d{1,3}[\s._-]+", "", stem)
    artist = norm(t.artist)
    title = norm(t.title)
    name = norm(stem)
    if not artist or not title:
        return 0, "Missing name"
    folders = [norm(x) for x in path[:-1]]
    album = norm(t.album)
    if t.require_album:
        # Match complete words in one path component, including year-prefixed
        # album folders and filenames that repeat the album before the title.
        phrase = f" {album} "
        in_folder = any(phrase in f" {folder} " for folder in folders)
        if not album or not (in_folder or phrase in f" {name} "):
            return 0, "Album mismatch"
        if phrase in f" {name} ":
            remaining = f" {name} ".replace(phrase, " ", 1).strip()
            if f" {title} " in f" {remaining} ":
                name = remaining
            elif not in_folder and f" {title} " in phrase:
                return 0, "Missing independent title"
    if versions(name) != versions(t.artist + " " + t.title):
        return 0, "Version mismatch"
    found = f" {artist} " in f" {name} "
    if found:
        name = (" " + name + " ").replace(" " + artist + " ", " ", 1).strip()
    if t.require_album:
        found = found or any(f" {artist} " in f" {folder} " for folder in folders)
        name = re.sub(r"^\d{1,3} +", "", name) if name.endswith(" " + title) else name

    def sim(a, b):
        return SequenceMatcher(None, a, b).ratio()

    values = [
        (40, sim(name, title)),
        (30, 1 if found else max([sim(artist, x) for x in folders] + [0])),
    ]
    if t.duration and c.seconds:
        diff = abs(c.seconds - t.duration)
        if diff > max(8, t.duration * 0.06):
            return 0, "Duration mismatch"
        values.append((20, max(0, 1 - diff / 10)))
    if t.album and not t.require_album and len(path) > 1:
        values.append((10, sim(norm(t.album), norm(path[-2]))))
    return round(100 * sum(w * v for w, v in values) / sum(w for w, _ in values)), ""


def confidence(t: Track, c: Candidate) -> int:
    return _match(t, c)[0]


def eligible(c: Candidate, r: Request, verified=False):
    if (
        c.fmt not in ("MP3", "FLAC")
        or r.format not in ("Best available", c.fmt)
        or not 0 < c.size <= r.maximum * 1048576
    ):
        return False
    if c.fmt == "MP3":
        minimum = {"320 kbps": 318, "Minimum 256 kbps": 255}.get(r.quality, 0)
        return c.bitrate >= minimum or (not verified and not c.bitrate)
    if r.quality == "Minimum CD quality":
        return (c.depth >= 16 or (not verified and not c.depth)) and (
            c.rate >= 44100 or (not verified and not c.rate)
        )
    return True


def rank(
    items: list[Candidate], t: Track, r: Request
) -> tuple[list[Candidate], dict[str, int]]:
    counts = Counter()
    matches = []
    for c in items:
        if c.fmt not in ("FLAC", "MP3") or r.format not in ("Best available", c.fmt):
            reason = "Format mismatch"
        elif not 0 < c.size <= r.maximum * 1048576:
            reason = "File size"
        elif len(c.filename) > 1024:
            reason = "Path too long"
        elif not eligible(c, r):
            reason = "Quality"
        else:
            c.score, reason = _match(t, c)
            if not reason:
                if c.score < 75:
                    reason = "Low confidence"
                else:
                    reason = "Auto-match" if c.score >= r.threshold else "Review"
                    matches.append(c)
        counts[reason] += 1

    def priority(c):
        preferred = (
            r.quality.startswith("Prefer 16") and c.depth == 16 and c.rate == 44100
        ) or (r.quality.startswith("Prefer 24") and c.depth == 24)
        return (
            c.score,
            c.fmt == "FLAC",
            preferred,
            c.depth,
            c.rate,
            c.bitrate,
            c.free,
            -c.queue,
            c.speed,
        )

    return sorted(matches, key=priority, reverse=True)[:30], dict(counts)


def review_choices(files: list[Candidate], t: Track, r: Request) -> list[dict]:
    """Describe manual alternatives without changing automatic ranking."""
    choices = {}
    for c in files:
        if (
            c.fmt not in ("FLAC", "MP3")
            or len(c.filename) > 1024
            or not 0 < c.size <= r.maximum * 1048576
        ):
            continue
        key = (c.user, c.filename, c.size)
        if key in choices:
            continue
        score, mismatch = _match(t, c)
        reasons = []
        if r.format not in ("Best available", c.fmt):
            reasons.append("Format mismatch")
        elif not eligible(c, r):
            reasons.append("Quality below minimum")
        if mismatch:
            reasons.append(mismatch)
        elif score < r.threshold:
            reasons.append("Low confidence")
        if (
            t.duration
            and c.seconds
            and abs(t.duration - c.seconds) > max(6, t.duration * 0.04)
            and "Duration mismatch" not in reasons
        ):
            reasons.append("Duration mismatch")
        choices[key] = {
            **c.model_dump(),
            "score": score,
            "format": c.fmt,
            "reasons": reasons,
        }
    return sorted(
        choices.values(),
        key=lambda x: (x["score"], x["format"] == "FLAC", x["bitrate"]),
        reverse=True,
    )[:30]


def approved_request(c: Candidate, r: Request) -> Request:
    """Apply a user's format or quality exception to one selected file."""
    if eligible(c, r):
        return r
    return r.model_copy(update={"format": c.fmt, "quality": "Best available"})


def safe(name: str) -> str:
    value = (
        re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .")[:80].rstrip(" .")
        or "Unknown"
    )
    return (
        "_" + value
        if re.match(r"^(CON|AUX|PRN|NUL|COM[1-9]|LPT[1-9])(\.|$)", value, re.IGNORECASE)
        else value
    )


def validate(path: Path, c: Candidate, t: Track, r: Request):
    fmt = c.fmt.lower()
    if path.is_symlink() or path.stat().st_size != c.size or not eligible(c, r):
        raise ValueError()
    source = ["-protocol_whitelist", "file", "-f", fmt, "-i", str(path)]
    data = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                *source,
                "-show_streams",
                "-show_format",
                "-of",
                "json",
            ],
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
    )
    a = next(s for s in data["streams"] if s["codec_type"] == "audio")
    info = mutagen.File(path).info
    if (
        a["codec_name"] != fmt
        or data["format"]["format_name"] != fmt
        or not 1 <= info.channels <= 8
        or info.length <= 0
    ):
        raise ValueError()
    if t.duration and abs(info.length - t.duration) > max(6, t.duration * 0.04):
        raise ValueError()
    actual = c.model_copy(
        update=dict(
            depth=getattr(info, "bits_per_sample", 0),
            rate=info.sample_rate,
            bitrate=round(info.bitrate / 1000),
        )
    )
    if not eligible(actual, r, True):
        raise ValueError()
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            *source,
            "-map",
            "0:a:0",
            "-f",
            "null",
            "-",
        ],
        check=True,
        stderr=subprocess.DEVNULL,
        timeout=300,
    )
    return (
        f"{actual.rate} Hz · {actual.depth} bit"
        if actual.depth
        else f"{actual.bitrate} kbps"
    )


def output_stem(t: Track) -> str:
    name = safe(t.artist + " - " + t.title)
    if t.require_album:
        name += " [" + safe(t.album) + "]"
    return name


def publish(path: Path, root: Path, t: Track, fmt: str):
    root.mkdir(parents=True, exist_ok=True)
    for i in range(1000):
        target = root / (output_stem(t) + (f" ({i})" if i else "") + "." + fmt.lower())
        try:
            dest = target.open("xb")
        except FileExistsError:
            continue
        try:
            with dest, path.open("rb") as src:
                shutil.copyfileobj(src, dest)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return target
    raise FileExistsError()
