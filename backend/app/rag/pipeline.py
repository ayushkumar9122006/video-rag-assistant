"""Question → retrieval → grounded answer with verified citations."""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

from app.llm.base import LLM, InvalidOutput, Usage, generate
from app.rag import prompts
from app.rag.citations import Citation, Source, cite_quote, format_sources, label_sources
from app.retrieval.engine import has_evidence
from app.retrieval.types import Hit, Passage, RetrievalConfig, RetrievalResult

Outcome = Literal["answered", "insufficient_evidence"]
Reason = Literal["low_relevance", "model_declined", "unverified_citations"]
NO_EVIDENCE = "The selected videos do not contain enough evidence to answer this question."
_MARKER = re.compile(r"\[\^\d+\]")


class Evidence(BaseModel):
    source_id: str
    quote: str


class Claim(BaseModel):
    text: str
    evidence: list[Evidence]


class AnswerDraft(BaseModel):
    answerable: bool
    claims: list[Claim]
    not_covered: str | None = Field(description="What the sources leave unanswered, or null")


class StandaloneQuestion(BaseModel):
    question: str


@dataclass
class Answer:
    outcome: Outcome
    content: str  # Markdown, with [^n] pointing to citations[n - 1]
    citations: list[Citation] = field(default_factory=list)
    hits: list[Hit] = field(default_factory=list)
    query: str = ""
    reason: Reason | None = None
    not_covered: str | None = None
    usage: Usage = field(default_factory=Usage)
    timings_ms: dict[str, float] = field(default_factory=dict)


def rewrite_question(
    llm: LLM, history: Sequence[tuple[str, str]], question: str, usage: Usage
) -> str:
    """Make a follow-up searchable. Falls back to the original if rewriting fails validation."""
    if not history:
        return question
    try:
        data = generate(
            llm,
            prompts.rewrite_messages(history, question),
            StandaloneQuestion,
            check=lambda d: [] if d.question.strip() else ["question is empty"],
            usage=usage,
            max_tokens=300,
        )
    except InvalidOutput:
        return question
    return data.question.strip()[:1000]


def select_context(hits: Sequence[Hit], budget: int, titles: Mapping[int, str]) -> list[Source]:
    """Take passages in rank order until the token budget is spent. Always takes the first."""
    chosen: list[tuple[Passage, str]] = []
    spent = 0
    for hit in hits:
        if chosen and spent + hit.passage.tokens > budget:
            continue
        chosen.append((hit.passage, titles[hit.passage.video_id]))
        spent += hit.passage.tokens
    return label_sources(chosen)


def check_draft(draft: AnswerDraft, sources: Mapping[str, Source]) -> list[str]:
    """Reasons to reject a draft. These are sent back to the model once."""
    if not draft.answerable:
        return []
    if not draft.claims:
        return ["answerable is true but there are no claims"]
    problems = []
    for i, claim in enumerate(draft.claims, 1):
        if not claim.text.strip():
            problems.append(f"claim {i} has no text")
        if not claim.evidence:
            problems.append(f"claim {i} has no evidence; support it or remove it")
        for e in claim.evidence:
            if e.source_id not in sources:
                problems.append(f"claim {i} cites unknown source {e.source_id!r}")
            elif cite_quote(sources[e.source_id], e.quote) is None:
                problems.append(
                    f"claim {i}: this quote is not in {e.source_id}, copy one exactly: {e.quote!r}"
                )
    return problems


def _render(claims: Sequence[tuple[str, list[Citation]]]) -> tuple[str, list[Citation]]:
    citations: list[Citation] = []
    content = ""
    previous_was_item = False
    for text, cited in claims:
        marks = ""
        for citation in cited:
            # Two quotes from the same moment share one marker.
            moments = [(c.video_id, c.start) for c in citations]
            if (citation.video_id, citation.start) not in moments:
                citations.append(citation)
                moments.append((citation.video_id, citation.start))
            mark = f"[^{moments.index((citation.video_id, citation.start)) + 1}]"
            if mark not in marks:
                marks += mark
        is_item = text.startswith("- ")
        if content:
            content += "\n" if is_item and previous_was_item else "\n\n"
        content += f"{text} {marks}" if marks else text
        previous_was_item = is_item
    return content, citations


def answer_question(
    question: str,
    *,
    search: Callable[[str], RetrievalResult],
    config: RetrievalConfig,
    llm: LLM,
    titles: Mapping[int, str],
    history: Sequence[tuple[str, str]] = (),
    level: prompts.Level = "intermediate",
    prompt: prompts.PromptName = "grounded",
    verify: bool = True,
) -> Answer:
    """`prompt` and `verify` exist for experiment E7. The app always uses the defaults."""
    usage = Usage()
    query = rewrite_question(llm, history, question, usage)
    result = search(query)

    def insufficient(reason: Reason) -> Answer:
        return Answer(
            "insufficient_evidence",
            NO_EVIDENCE,
            hits=result.hits,
            query=query,
            reason=reason,
            usage=usage,
            timings_ms=result.timings_ms,
        )

    if verify and not has_evidence(result, config):
        return insufficient("low_relevance")
    if not result.hits:
        return insufficient("low_relevance")
    sources = {s.label: s for s in select_context(result.hits, config.context_tokens, titles)}
    messages = prompts.answer_messages(
        query,
        format_sources(list(sources.values())),
        level=level,
        titles=list(titles.values()),
        prompt=prompt,
    )
    try:
        draft = generate(
            llm,
            messages,
            AnswerDraft,
            check=lambda d: check_draft(d, sources) if verify else [],
            usage=usage,
        )
    except InvalidOutput:
        return insufficient("unverified_citations")
    if not draft.answerable or not draft.claims:
        return insufficient("model_declined")

    claims = []
    for claim in draft.claims:
        cited = [
            c
            for e in claim.evidence
            if e.source_id in sources and (c := cite_quote(sources[e.source_id], e.quote))
        ]
        claims.append((_MARKER.sub("", claim.text).strip(), cited))
    content, citations = _render(claims)
    return Answer(
        "answered",
        content,
        citations,
        result.hits,
        query,
        not_covered=(draft.not_covered or "").strip() or None,
        usage=usage,
        timings_ms=result.timings_ms,
    )
