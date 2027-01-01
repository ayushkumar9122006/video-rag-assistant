"""Parse uploaded transcripts: SRT, WebVTT, or JSON.

Only format syntax is removed (cue numbers, timing lines, markup tags). Words are never changed.
"""

import html
import json
import math
import re
from collections.abc import Iterable

from app.errors import AppError
from app.preprocessing.types import Segment

_TIME = r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
_CUE = re.compile(rf"^\s*{_TIME}\s*-->\s*{_TIME}")
_TAG = re.compile(r"</?(?:[ibucv]|font|ruby|rt|lang)(?:[.\s][^<>]*)?>|<\d[\d:.]*>", re.I)
_INLINE_TIMING = re.compile(r"<\d{2}:\d{2}[\d:.]*>")


class InvalidTranscript(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("invalid_transcript", message, 422)


def _seconds(h: str | None, m: str, s: str, frac: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(frac.ljust(3, "0")) / 1000


def _plain(line: str) -> str:
    return html.unescape(_TAG.sub("", line)).replace("\xa0", " ").strip()


def _parse_cues(text: str) -> list[Segment]:
    """SRT and VTT share a cue structure: a timing line, then text up to a blank line."""
    rolling = bool(_INLINE_TIMING.search(text))
    segments: list[Segment] = []
    last_line = None
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        match = _CUE.match(lines[i])
        i += 1
        if not match:
            continue
        start = _seconds(*match.groups()[:4])
        end = _seconds(*match.groups()[4:])
        body: list[str] = []
        while i < len(lines) and lines[i].strip() and not _CUE.match(lines[i]):
            # A cue number directly above the next timing line belongs to that cue.
            if lines[i].strip().isdigit() and i + 1 < len(lines) and _CUE.match(lines[i + 1]):
                break
            line = _plain(lines[i])
            i += 1
            # YouTube's automatic VTT repeats the previous line in each new cue.
            if not line or (rolling and line == last_line):
                continue
            body.append(line)
            last_line = line
        if body:
            # Some published captions have a cue that ends before it starts. Starts are reliable, so
            # keep the start and claim no duration.
            segments.append(Segment(" ".join(body), start, max(0.0, end - start)))
    return segments


def _parse_json(text: str) -> list[Segment]:
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError):
        raise InvalidTranscript("The file is not valid JSON.") from None
    if isinstance(data, dict):
        data = data.get("segments")
    if not isinstance(data, list):
        raise InvalidTranscript("Expected a JSON list of segments.")
    segments = []
    for number, item in enumerate(data, 1):
        try:
            text_, start, duration = item["text"], float(item["start"]), float(item["duration"])
            if not isinstance(text_, str):
                raise TypeError
        except (KeyError, TypeError, ValueError):
            raise InvalidTranscript(f"Segment {number} needs text, start, and duration.") from None
        segments.append(Segment(text_, start, duration))
    return segments


def validate(segments: Iterable[Segment], max_segments: int) -> list[Segment]:
    result = [s for s in segments if s.text.strip()]
    if not result:
        raise InvalidTranscript("No timed text was found. Upload an SRT, VTT, or JSON transcript.")
    if len(result) > max_segments:
        raise InvalidTranscript(f"The transcript has more than {max_segments} segments.")
    for number, s in enumerate(result, 1):
        if not (math.isfinite(s.start) and math.isfinite(s.duration)):
            raise InvalidTranscript(f"Segment {number} has an invalid time.")
        if s.start < 0 or s.duration < 0:
            raise InvalidTranscript(
                f"Segment {number} has a negative time or ends before it starts."
            )
        if "\x00" in s.text:
            raise InvalidTranscript(f"Segment {number} contains invalid characters.")
    return sorted(result, key=lambda s: s.start)


def parse_transcript(raw: bytes, max_segments: int = 50_000) -> list[Segment]:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InvalidTranscript("The file must be UTF-8 text.") from None
    parse = _parse_json if text.lstrip()[:1] in ("[", "{") else _parse_cues
    return validate(parse(text), max_segments)
