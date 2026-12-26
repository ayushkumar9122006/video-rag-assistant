"""Optional automatic captions. Off by default: see TECHNICAL_DECISIONS.md, TD-03.

No proxies, cookies, or other workarounds are used. If YouTube refuses, the user can upload.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api import _errors as yt

from app.errors import AppError
from app.preprocessing.types import Segment


@dataclass(frozen=True)
class FetchedTranscript:
    segments: list[Segment]
    language: str
    is_generated: bool


def _error(code: str, message: str, status: int = 422) -> AppError:
    return AppError(code, message, status)


def fetch_transcript(video_id: str, languages: Sequence[str], api: Any = None) -> FetchedTranscript:
    api = api or YouTubeTranscriptApi()
    try:
        # find_transcript prefers manually written captions over generated ones.
        found = api.list(video_id).find_transcript(languages)
        fetched = found.fetch()
    except yt.TranscriptsDisabled:
        raise _error("no_captions", "This video has no captions. Upload a transcript.") from None
    except yt.NoTranscriptFound:
        raise _error(
            "unsupported_language",
            f"No captions in: {', '.join(languages)}. Upload a transcript.",
        ) from None
    except (yt.VideoUnavailable, yt.VideoUnplayable, yt.AgeRestricted, yt.InvalidVideoId):
        raise _error(
            "video_unavailable", "This video is private, restricted, or unavailable."
        ) from None
    except yt.RequestBlocked:  # includes IpBlocked
        raise _error(
            "fetch_blocked", "YouTube refused the request from this server. Upload a transcript."
        ) from None
    except yt.CouldNotRetrieveTranscript:
        raise _error(
            "fetch_failed", "YouTube did not return captions. Upload a transcript."
        ) from None
    except OSError:
        raise _error("network", "YouTube could not be reached.", 503) from None
    return FetchedTranscript(
        [Segment(s.text, float(s.start), float(s.duration)) for s in fetched],
        found.language_code,
        found.is_generated,
    )
