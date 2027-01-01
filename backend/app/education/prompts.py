"""Change VERSION whenever a prompt changes, so stored material can be traced."""

import re
from collections.abc import Sequence
from typing import Any

from app.llm.base import ChatMessage
from app.rag.prompts import SOURCE_RULES

VERSION = "education-1"

_COMMON = f"""\
You prepare study material from lecture transcripts for a student.

{SOURCE_RULES}

Use only what the sources say. Do not add facts or examples of your own. Every item needs \
source_ids: the labels of the one to three sources that support it best. Use only labels that \
appear in the material."""

SUMMARY = {
    "short": "Write a short summary: a one or two sentence overview, then one section with three "
    "to six points covering the most important ideas.",
    "detailed": "Write a detailed summary: a three to five sentence overview, then sections by "
    "topic. Explain each idea and the reasoning behind it. Cover the whole lecture.",
    "sections": "Summarise the lecture in the order it was given: a short overview, then one "
    "section for each part of the lecture, each with two to four points.",
}
NOTES = (
    "Write study notes: topics with concise points in teaching order; definitions of the technical "
    "terms the lecture explains; formulas that are stated, with the meaning of each symbol; "
    "worked examples from the lecture, step by step; and real-world applications it mentions. "
    "Leave a list empty if the lecture has nothing for it."
)
COMPARISON = (
    "Compare the videos. Give an overview of how they relate, then two to six aspects. For each "
    "aspect, say what each relevant video contributes, in a separate view. A view may only cite "
    "sources of its own video. Omit a video from an aspect it does not discuss, but include every "
    "video at least once."
)
FROM_DIGEST = (
    "The lecture is long, so the material is a list of points already extracted from it. Each "
    "begins with the labels of its sources. Reuse those labels."
)
_DIFFICULTY = {
    "easy": "Test recall and recognition of the main ideas.",
    "medium": "Test understanding: why something works, or what follows from it.",
    "hard": "Test application and reasoning that connects several ideas from the lecture.",
}


def quiz(count: int, difficulty: str) -> str:
    return (
        f"Write exactly {count} multiple-choice questions. {_DIFFICULTY[difficulty]}\n"
        "Each has four different options with exactly one correct. Wrong options must be plausible "
        "but clearly wrong according to the lecture. Do not use 'all of the above'. Do not refer "
        "to 'the source' or 'the transcript'. The explanation says why the answer is right. The "
        "evidence quote must support the correct answer. Spread questions across the lecture."
    )


def _clean(text: str) -> str:
    return re.sub(r"<(/?)\s*source", r"‹\1source", text, flags=re.I)


def sources(items: Sequence[Any]) -> str:
    return "\n".join(
        f'<source id="{s.label}" video="{s.video_label}">{_clean(s.text)}</source>' for s in items
    )


def messages(task: str, material: str, titles: Sequence[str]) -> list[ChatMessage]:
    videos = "\n".join(f"V{i}: {_clean(t)}" for i, t in enumerate(titles, 1))
    return [
        {"role": "system", "content": f"{_COMMON}\n\n{task}"},
        {"role": "user", "content": f"Videos:\n{videos}\n\n{material}"},
    ]
