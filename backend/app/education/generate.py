"""Generate study material from complete transcripts.

Unlike chat, a summary must consider the whole lecture, so nothing is retrieved. Transcripts are cut
into small labelled sources. If they exceed one prompt they are handled in parts and combined.
"""

import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Literal

from pydantic import BaseModel

from app.education import prompts
from app.education.schemas import (
    Aspect,
    Comparison,
    ComparisonDraft,
    Definition,
    Example,
    Formula,
    Notes,
    NotesDraft,
    Point,
    PointDraft,
    Question,
    QuestionDraft,
    Quiz,
    QuizDraft,
    Section,
    SectionDraft,
    SourceRef,
    Summary,
    SummaryDraft,
    View,
)
from app.llm.base import LLM, Usage, generate
from app.preprocessing.document import Span, TranscriptDocument
from app.rag.citations import find_quote

Style = Literal["short", "detailed", "sections"]
Difficulty = Literal["easy", "medium", "hard"]
SOURCE_CHARS = 700  # around 45 seconds of speech
MAX_PROMPT_CHARS = 90_000
MAX_OUTPUT_TOKENS = 12_000


@dataclass(frozen=True)
class Lecture:
    video_id: int
    title: str
    document: TranscriptDocument


@dataclass(frozen=True)
class LabelledSource:
    label: str
    video_id: int
    video_label: str
    text: str
    start: float
    end: float
    document: TranscriptDocument
    offset: int


Sources = Sequence[LabelledSource]
Report = Callable[[float], None]


def build_sources(lectures: Sequence[Lecture]) -> list[LabelledSource]:
    """Group sentences into short sources, so that a source's start is close to its content."""
    result: list[LabelledSource] = []
    for number, lecture in enumerate(lectures, 1):
        document = lecture.document
        spans: list[Span] = []
        for sentence in document.sentences():
            if spans and sentence.end - spans[-1].start <= SOURCE_CHARS:
                spans[-1] = Span(spans[-1].start, sentence.end)
            else:
                spans.append(sentence)
        for span in spans:
            start, end = document.time_range(span)
            result.append(
                LabelledSource(
                    f"S{len(result) + 1}",
                    lecture.video_id,
                    f"V{number}",
                    document.text[span.start : span.end],
                    start,
                    end,
                    document,
                    span.start,
                )
            )
    return result


def split(sources: Sources, limit: int = MAX_PROMPT_CHARS) -> Sequence[Sources]:
    """Consecutive parts, each small enough for one prompt."""
    parts: list[list[LabelledSource]] = [[]]
    size = 0
    for source in sources:
        if parts[-1] and size + len(source.text) > limit:
            parts.append([])
            size = 0
        parts[-1].append(source)
        size += len(source.text)
    return parts


def _check_ids(used: Sequence[tuple[str, Sequence[str]]], known: Mapping[str, object]) -> list[str]:
    problems = []
    for where, ids in used:
        if not ids:
            problems.append(f"{where} has no source_ids")
        problems += [f"{where} cites unknown source {i!r}" for i in ids if i not in known]
    return problems


def _points(sections: Sequence[SectionDraft]) -> list[tuple[str, Sequence[str]]]:
    return [
        (f"{s.heading!r} point {i}", p.source_ids)
        for s in sections
        for i, p in enumerate(s.points, 1)
    ]


def _refs(ids: Sequence[str], by_label: Mapping[str, LabelledSource]) -> list[SourceRef]:
    sources = sorted((by_label[i] for i in set(ids)), key=lambda s: (s.video_label, s.start))
    return [
        SourceRef(video_id=s.video_id, quote=s.text, start_s=s.start, end_s=s.end) for s in sources
    ]


def _point(p: PointDraft, by_label: Mapping[str, LabelledSource]) -> Point:
    return Point(text=p.text, sources=_refs(p.source_ids, by_label))


def _sections(
    drafts: Sequence[SectionDraft], by_label: Mapping[str, LabelledSource]
) -> list[Section]:
    return [
        Section(heading=s.heading, points=[_point(p, by_label) for p in s.points])
        for s in drafts
        if s.points
    ]


class _Generator:
    def __init__(self, llm: LLM, lectures: Sequence[Lecture], report: Report) -> None:
        self.llm = llm
        self.lectures = lectures
        self.report = report
        self.usage = Usage()
        self.sources = build_sources(lectures)
        self.by_label = {s.label: s for s in self.sources}
        self.parts = split(self.sources)

    def call[T: BaseModel](
        self, task: str, material: str, output: type[T], check: Callable[[T], list[str]]
    ) -> T:
        return generate(
            self.llm,
            prompts.messages(task, material, [x.title for x in self.lectures]),
            output,
            check=check,
            usage=self.usage,
            max_tokens=MAX_OUTPUT_TOKENS,
        )

    def each_part[T: BaseModel](
        self, task: str, output: type[T], check: Callable[..., list[str]]
    ) -> list[T]:
        results = []
        for i, part in enumerate(self.parts, 1):
            known = {s.label: s for s in part}
            results.append(
                self.call(task, prompts.sources(part), output, partial(check, known=known))
            )
            self.report(i / (len(self.parts) + 1))
        return results

    def missing_videos(self, used: Sequence[tuple[str, Sequence[str]]]) -> list[str]:
        cited = {self.by_label[i].video_label for _, ids in used for i in ids if i in self.by_label}
        labels = [f"V{n}" for n in range(1, len(self.lectures) + 1)]
        return [f"nothing cites a source from {v}" for v in labels if v not in cited]


def _check_summary(d: SummaryDraft, known: Mapping[str, object]) -> list[str]:
    problems = _check_ids([("overview", d.overview.source_ids), *_points(d.sections)], known)
    return problems if any(s.points for s in d.sections) else [*problems, "there are no points"]


def make_summary(
    llm: LLM, lectures: Sequence[Lecture], style: Style, report: Report = lambda _: None
) -> tuple[Summary, Usage]:
    g = _Generator(llm, lectures, report)

    def check_all(d: SummaryDraft) -> list[str]:
        problems = _check_summary(d, g.by_label)
        used = [("", d.overview.source_ids), *_points(d.sections)]
        return problems or g.missing_videos(used)

    if len(g.parts) == 1:
        draft = g.call(prompts.SUMMARY[style], prompts.sources(g.sources), SummaryDraft, check_all)
    else:
        drafts = g.each_part(prompts.SUMMARY["sections"], SummaryDraft, _check_summary)
        # The digest keeps the labels, so the final summary still cites the transcript itself.
        digest = "\n".join(
            f"[{', '.join(p.source_ids)}] {p.text}"
            for d in drafts
            for s in d.sections
            for p in s.points
        )
        draft = g.call(
            prompts.SUMMARY[style] + "\n" + prompts.FROM_DIGEST, digest, SummaryDraft, check_all
        )
    summary = Summary(
        overview=_point(draft.overview, g.by_label), sections=_sections(draft.sections, g.by_label)
    )
    if style == "sections":
        summary.sections.sort(key=_first_moment)
    return summary, g.usage


def _first_moment(section: Section) -> tuple[int, float]:
    return min((s.video_id, s.start_s) for p in section.points for s in p.sources)


def make_notes(
    llm: LLM, lectures: Sequence[Lecture], report: Report = lambda _: None
) -> tuple[Notes, Usage]:
    g = _Generator(llm, lectures, report)

    def check(d: NotesDraft, known: Mapping[str, object]) -> list[str]:
        used = _points(d.topics)
        used += [(f"definition {x.term!r}", x.source_ids) for x in d.definitions]
        used += [(f"formula {x.name!r}", x.source_ids) for x in d.formulas]
        used += [(f"example {x.title!r}", x.source_ids) for x in d.examples]
        used += [(f"application {i}", x.source_ids) for i, x in enumerate(d.applications, 1)]
        problems = _check_ids(used, known)
        return problems if d.topics else [*problems, "topics is empty"]

    drafts = g.each_part(prompts.NOTES, NotesDraft, check)
    refs = g.by_label
    seen: set[str] = set()
    definitions = []
    for x in (x for d in drafts for x in d.definitions):
        if x.term.casefold() not in seen:  # a later part may define the same term again
            seen.add(x.term.casefold())
            definitions.append(
                Definition(term=x.term, text=x.text, sources=_refs(x.source_ids, refs))
            )
    notes = Notes(
        topics=[s for d in drafts for s in _sections(d.topics, refs)],
        definitions=definitions,
        formulas=[
            Formula(
                name=x.name, expression=x.expression, text=x.text, sources=_refs(x.source_ids, refs)
            )
            for d in drafts
            for x in d.formulas
        ],
        examples=[
            Example(title=x.title, text=x.text, sources=_refs(x.source_ids, refs))
            for d in drafts
            for x in d.examples
        ],
        applications=[_point(x, refs) for d in drafts for x in d.applications],
    )
    return notes, g.usage


def make_comparison(
    llm: LLM, lectures: Sequence[Lecture], report: Report = lambda _: None
) -> tuple[Comparison, Usage]:
    g = _Generator(llm, lectures, report)
    videos = {f"V{n}": x.video_id for n, x in enumerate(lectures, 1)}

    def check(d: ComparisonDraft) -> list[str]:
        used = [("overview", d.overview.source_ids)]
        used += [(f"{a.aspect!r} {v.video}", v.source_ids) for a in d.aspects for v in a.views]
        problems = _check_ids(used, g.by_label)
        for aspect in d.aspects:
            for view in aspect.views:
                if view.video not in videos:
                    problems.append(f"{aspect.aspect!r} names unknown video {view.video!r}")
                    continue
                # A statement about one video may only cite that video.
                problems += [
                    f"{aspect.aspect!r}: {i} does not belong to {view.video}"
                    for i in view.source_ids
                    if i in g.by_label and g.by_label[i].video_label != view.video
                ]
        if not d.aspects:
            problems.append("aspects is empty")
        return problems or g.missing_videos(used)

    if len(g.parts) == 1:
        material = prompts.sources(g.sources)
        task = prompts.COMPARISON
    else:
        drafts = g.each_part(prompts.SUMMARY["sections"], SummaryDraft, _check_summary)
        material = "\n".join(
            f"[{', '.join(f'{g.by_label[i].video_label} {i}' for i in p.source_ids)}] {p.text}"
            for d in drafts
            for s in d.sections
            for p in s.points
        )
        task = prompts.COMPARISON + "\n" + prompts.FROM_DIGEST
    draft = g.call(task, material, ComparisonDraft, check)
    aspects = [
        Aspect(
            aspect=a.aspect,
            views=[
                View(video_id=videos[v.video], text=v.text, sources=_refs(v.source_ids, g.by_label))
                for v in a.views
            ],
        )
        for a in draft.aspects
    ]
    return Comparison(overview=_point(draft.overview, g.by_label), aspects=aspects), g.usage


def _question_problems(q: QuestionDraft, known: Mapping[str, LabelledSource]) -> list[str]:
    problems = []
    if len(q.options) != 4 or len({o.strip().casefold() for o in q.options}) != 4:
        problems.append("needs exactly four different options")
    if not 0 <= q.correct_index < len(q.options):
        problems.append("correct_index is out of range")
    if not (q.question.strip() and q.explanation.strip() and all(o.strip() for o in q.options)):
        problems.append("has empty text")
    source = known.get(q.evidence.source_id)
    if source is None:
        problems.append(f"cites unknown source {q.evidence.source_id!r}")
    elif find_quote(q.evidence.quote, source.text) is None:
        problems.append(f"quotes words that are not in {source.label}: {q.evidence.quote!r}")
    return problems


def _question(q: QuestionDraft, source: LabelledSource, shuffle: random.Random) -> Question:
    match = find_quote(q.evidence.quote, source.text)
    assert match is not None  # checked above
    start, end = source.document.time_range(
        Span(source.offset + match[0], source.offset + match[1])
    )
    # Models favour certain positions for the correct answer.
    order = shuffle.sample(range(4), 4)
    return Question(
        topic=q.topic,
        question=q.question,
        options=[q.options[i] for i in order],
        correct_index=order.index(q.correct_index),
        explanation=q.explanation,
        source=SourceRef(
            video_id=source.video_id,
            quote=source.text[match[0] : match[1]],
            start_s=start,
            end_s=end,
        ),
    )


def make_quiz(
    llm: LLM,
    lectures: Sequence[Lecture],
    count: int,
    difficulty: Difficulty,
    report: Report = lambda _: None,
    seed: int | None = None,
) -> tuple[Quiz, Usage]:
    g = _Generator(llm, lectures, report)
    # With one part per lecture, a long lecture cannot take every question.
    groups = [[s for s in g.sources if s.video_id == lecture.video_id] for lecture in lectures]
    parts = [p for group in groups for p in split(group)]
    if len(parts) > count:
        parts = random.Random(seed).sample(parts, count)
    shares = [count // len(parts) + (i < count % len(parts)) for i in range(len(parts))]
    shuffle = random.Random(seed)
    questions: list[Question] = []
    for n, (part, share) in enumerate(zip(parts, shares, strict=True), 1):
        known = {s.label: s for s in part}

        def check(d: QuizDraft, known=known, share=share) -> list[str]:
            problems = [
                f"question {i} {p}"
                for i, q in enumerate(d.questions, 1)
                for p in _question_problems(q, known)
            ]
            if len({q.question.strip().casefold() for q in d.questions}) != len(d.questions):
                problems.append("two questions are the same")
            if len(d.questions) != share:
                problems.append(f"expected {share} questions, got {len(d.questions)}")
            return problems

        draft = g.call(prompts.quiz(share, difficulty), prompts.sources(part), QuizDraft, check)
        questions += [_question(q, known[q.evidence.source_id], shuffle) for q in draft.questions]
        report(n / (len(parts) + 1))
    return Quiz(questions=questions), g.usage
