"""YouTube URL parsing and public metadata."""

import logging
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

import httpx

from app.errors import AppError

log = logging.getLogger(__name__)
_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
_PATH_PREFIXES = {"embed", "shorts", "live", "v"}


class InvalidVideoUrl(AppError):
    def __init__(self) -> None:
        super().__init__(
            "invalid_url",
            "That is not a YouTube video link. Try one like https://www.youtube.com/watch?v=…",
            422,
        )


def parse_video_id(value: str) -> str:
    """Return the 11-character video ID from a YouTube URL or a bare ID."""
    value = value.strip()
    if _ID.fullmatch(value):
        return value
    try:
        url = urlsplit(value if "://" in value else f"https://{value}")
        host = (url.hostname or "").lower()
    except ValueError:
        raise InvalidVideoUrl from None
    parts = [p for p in url.path.split("/") if p]
    candidate = ""
    if url.scheme in ("http", "https"):
        if host == "youtu.be" and parts:
            candidate = parts[0]
        elif host in _HOSTS:
            if parts == ["watch"]:
                candidate = parse_qs(url.query).get("v", [""])[0]
            elif len(parts) >= 2 and parts[0] in _PATH_PREFIXES:
                candidate = parts[1]
    if not _ID.fullmatch(candidate):
        raise InvalidVideoUrl
    return candidate


@dataclass(frozen=True)
class VideoMetadata:
    title: str
    channel: str | None
    thumbnail_url: str


class VideoUnavailable(AppError):
    def __init__(self) -> None:
        super().__init__(
            "video_unavailable",
            "YouTube reports that this video does not exist, is private, or cannot be embedded.",
            422,
        )


def fetch_metadata(video_id: str, client: httpx.Client | None = None) -> VideoMetadata | None:
    """Look up the title and channel with oEmbed. Returns None if YouTube cannot be reached."""
    thumbnail = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    http = client or httpx.Client(timeout=8)
    try:
        response = http.get(
            "https://www.youtube.com/oembed",
            params={"format": "json", "url": f"https://www.youtube.com/watch?v={video_id}"},
        )
        if response.status_code in (400, 401, 403, 404):
            raise VideoUnavailable
        response.raise_for_status()
        data = response.json()
        return VideoMetadata(
            title=str(data["title"]), channel=data.get("author_name"), thumbnail_url=thumbnail
        )
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        log.warning("metadata lookup failed: %s", type(exc).__name__)
        return None
    finally:
        if client is None:
            http.close()
