"""What the model must return, and what is stored after its sources are checked.

The model refers to sources by label. `resolve` replaces each label with the video, quote, and
times that the server knows, so no time ever comes from the model.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

SourceIds = Annotated[list[str], Field(description="Labels of the supporting sources, such as S3")]


class PointDraft(BaseModel):
    text: str
    source_ids: SourceIds


class SectionDraft(BaseModel):
    heading: str
    points: list[PointDraft]


class SummaryDraft(BaseModel):
    overview: PointDraft
    sections: list[SectionDraft]


class DefinitionDraft(BaseModel):
    term: str
    text: str
    source_ids: SourceIds


class FormulaDraft(BaseModel):
    name: str
    expression: str = Field(description="Plain text, such as C = (a - y)^2")
    text: str = Field(description="What it means and what each symbol stands for")
    source_ids: SourceIds


class ExampleDraft(BaseModel):
    title: str
    text: str
    source_ids: SourceIds


class NotesDraft(BaseModel):
    topics: list[SectionDraft]
    definitions: list[DefinitionDraft]
    formulas: list[FormulaDraft]
    examples: list[ExampleDraft]
    applications: list[PointDraft]


class ViewDraft(BaseModel):
    video: str = Field(description="The video's label, such as V1")
    text: str
    source_ids: SourceIds


class AspectDraft(BaseModel):
    aspect: str
    views: list[ViewDraft]


class ComparisonDraft(BaseModel):
    overview: PointDraft
    aspects: list[AspectDraft]


class EvidenceDraft(BaseModel):
    source_id: str
    quote: str = Field(description="5 to 30 consecutive words copied exactly from the source")


class QuestionDraft(BaseModel):
    topic: str
    question: str
    options: list[str] = Field(description="Exactly four different options")
    correct_index: int = Field(description="Position of the correct option, 0 to 3")
    explanation: str
    evidence: EvidenceDraft


class QuizDraft(BaseModel):
    questions: list[QuestionDraft]


class SourceRef(BaseModel):
    video_id: int
    quote: str
    start_s: float
    end_s: float


class Point(BaseModel):
    text: str
    sources: list[SourceRef]


class Section(BaseModel):
    heading: str
    points: list[Point]


class Summary(BaseModel):
    kind: Literal["summary"] = "summary"
    overview: Point
    sections: list[Section]


class Definition(Point):
    term: str


class Formula(Point):
    name: str
    expression: str


class Example(Point):
    title: str


class Notes(BaseModel):
    kind: Literal["notes"] = "notes"
    topics: list[Section]
    definitions: list[Definition]
    formulas: list[Formula]
    examples: list[Example]
    applications: list[Point]


class View(Point):
    video_id: int


class Aspect(BaseModel):
    aspect: str
    views: list[View]


class Comparison(BaseModel):
    kind: Literal["comparison"] = "comparison"
    overview: Point
    aspects: list[Aspect]


class Question(BaseModel):
    topic: str
    question: str
    options: list[str]
    correct_index: int
    explanation: str
    source: SourceRef


class Quiz(BaseModel):
    kind: Literal["quiz"] = "quiz"
    questions: list[Question]
