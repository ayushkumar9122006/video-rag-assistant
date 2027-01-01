"""Join caption segments into one text while keeping the link from any character to its time."""

import re
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass

from app.preprocessing.types import Segment

# Part of every index's identity. Increase it when a change here alters the text or sentences.
PREPROCESS_VERSION = 1

_NON_SPEECH = re.compile(r"^\W*(?:[\[(][^\])]*[\])]|♪.*♪?)\W*$")
_SENTENCE_END = re.compile(r"[.?!…]+[\"'”’)\]]*(?=\s|$)")
_ABBREVIATION = re.compile(
    r"(?:\b(?:e\.g|i\.e|etc|vs|cf|dr|mr|mrs|ms|prof|fig|eq|no|st|approx)|\b[A-Z])\.$", re.I
)
PAUSE_S = 1.5
MIN_WORDS_BEFORE_PAUSE = 6
MAX_SENTENCE_WORDS = 60


@dataclass(frozen=True, slots=True)
class Span:
    """A range of characters in a document."""

    start: int
    end: int


class TranscriptDocument:
    """Readable text built from segments.

    Cleaning is limited to whitespace and cues with no speech, such as "[Music]". Words are never
    changed, so any span of `text` can be shown to a user as a quotation.
    """

    def __init__(self, segments: Sequence[Segment]) -> None:
        self.segments = list(segments)
        self._starts: list[int] = []  # character where each kept segment begins
        self._ends: list[int] = []
        self._index: list[int] = []  # its position in the original transcript
        parts: list[str] = []
        cursor = 0
        for i, segment in enumerate(self.segments):
            text = " ".join(segment.text.split())
            if not text or _NON_SPEECH.match(text):
                continue
            self._starts.append(cursor)
            self._ends.append(cursor + len(text))
            self._index.append(i)
            parts.append(text)
            cursor += len(text) + 1
        self.text = " ".join(parts)

    def segment_range(self, span: Span) -> tuple[int, int]:
        """Original indexes of the first and last segment that a span touches."""
        if not 0 <= span.start < span.end <= len(self.text):
            raise ValueError(f"{span} is outside the document")
        first = bisect_right(self._ends, span.start)
        last = bisect_left(self._starts, span.end) - 1
        first = min(first, len(self._index) - 1)
        last = max(first, last)
        return self._index[first], self._index[last]

    def time_range(self, span: Span) -> tuple[float, float]:
        first, last = self.segment_range(span)
        start = self.segments[first].start
        return start, max(start, self.segments[last].end)

    def sentences(self) -> list[Span]:
        """Split at punctuation. Unpunctuated captions also split at pauses and a length limit."""
        cuts = {
            m.end()
            for m in _SENTENCE_END.finditer(self.text)
            if not _ABBREVIATION.search(self.text, max(0, m.start() - 8), m.end())
        }
        spans: list[Span] = []
        begin = 0

        def close(end: int) -> None:
            nonlocal begin
            if self.text[begin:end].strip():
                spans.append(Span(begin, end))
                begin = end + 1

        for k, (seg_start, seg_end) in enumerate(zip(self._starts, self._ends, strict=True)):
            for cut in sorted(c for c in cuts if seg_start < c <= seg_end):
                close(cut)
            if begin >= seg_end or k + 1 == len(self._starts):
                continue
            words = self.text.count(" ", begin, seg_end) + 1
            gap = self.segments[self._index[k + 1]].start - self.segments[self._index[k]].end
            if (gap >= PAUSE_S and words >= MIN_WORDS_BEFORE_PAUSE) or words >= MAX_SENTENCE_WORDS:
                close(seg_end)
        close(len(self.text))
        return spans
