"""Check that the model's citations are real, and find the moment each one refers to."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from app.retrieval.types import Passage

_WORD = re.compile(r"\w+")
MIN_QUOTE_WORDS = 3
MIN_SIMILARITY = 0.8


@dataclass(frozen=True)
class Source:
    """A passage as shown to the model. The model knows it only by its label."""

    label: str
    passage: Passage
    title: str


@dataclass(frozen=True)
class Citation:
    video_id: int
    chunk_id: int
    quote: str  # the transcript's own words
    start: float
    end: float


def find_quote(quote: str, text: str) -> tuple[int, int] | None:
    """Locate a quote in a text, ignoring case and punctuation and allowing small slips.

    Returns the character range of the matching words, or None.
    """
    wanted = [w.lower() for w in _WORD.findall(quote)]
    found = list(_WORD.finditer(text))
    words = [m.group().lower() for m in found]
    n = len(wanted)
    if n < min(MIN_QUOTE_WORDS, len(words)) or n == 0 or n > len(words) * 1.25:
        return None
    for i in range(len(words) - n + 1):
        if words[i : i + n] == wanted:
            return found[i].start(), found[i + n - 1].end()

    best, where = 0.0, 0
    matcher = SequenceMatcher(autojunk=False)
    matcher.set_seq2(wanted)
    span = min(n, len(words))
    for i in range(len(words) - span + 1):
        matcher.set_seq1(words[i : i + span])
        if matcher.real_quick_ratio() > best and matcher.quick_ratio() > best:
            ratio = matcher.ratio()
            if ratio > best:
                best, where = ratio, i
    if best < MIN_SIMILARITY:
        return None
    return found[where].start(), found[where + span - 1].end()


def cite_quote(source: Source, quote: str) -> Citation | None:
    """A citation for the exact transcript segments that contain the quote."""
    match = find_quote(quote, source.passage.text)
    if match is None:
        return None
    start, end = source.passage.locate(*match)
    p = source.passage
    return Citation(p.video_id, p.chunk_id, p.text[match[0] : match[1]], start, end)


def label_sources(ranked: Sequence[tuple[Passage, str]]) -> list[Source]:
    """Number sources by video, then time, so the model reads each lecture in order."""
    ordered = sorted(ranked, key=lambda item: (item[0].video_id, item[0].start, item[0].chunk_id))
    return [Source(f"S{i}", p, title) for i, (p, title) in enumerate(ordered, 1)]


def format_sources(sources: Sequence[Source]) -> str:
    """Transcripts are untrusted, so they cannot close their own tag."""

    def clean(value: str) -> str:
        return re.sub(r"<(/?)\s*source", r"‹\1source", value, flags=re.I).replace('"', "'")

    return "\n\n".join(
        f'<source id="{s.label}" video="{clean(s.title)}">\n{clean(s.passage.text)}\n</source>'
        for s in sources
    )
