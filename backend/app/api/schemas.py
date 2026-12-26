"""Shapes shared by several routes."""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
VideoIds = Annotated[list[int], Field(min_length=1, max_length=50)]


class Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class StageScoreOut(BaseModel):
    rank: int
    score: float


class PassageOut(BaseModel):
    chunk_id: int
    video_id: int
    youtube_id: str
    title: str
    text: str
    start_s: float
    end_s: float
    scores: dict[str, StageScoreOut]


class CitationOut(BaseModel):
    ordinal: int
    video_id: int
    youtube_id: str
    title: str
    quote: str
    start_s: float
    end_s: float


Json = dict[str, Any]
