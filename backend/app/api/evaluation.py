"""Serves recorded experiments. Results are files, so they are versioned with the code."""

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field, ValidationError

from app.api.deps import Config, CurrentUser

log = logging.getLogger(__name__)
router = APIRouter(prefix="/evaluation", tags=["evaluation"])


class Estimate(BaseModel):
    """A mean with its 95% bootstrap interval."""

    mean: float
    low: float | None = None
    high: float | None = None


class DatasetInfo(BaseModel):
    name: str
    version: str
    content_hash: str
    split: str
    questions: int
    videos: int
    review_status: str


class Variant(BaseModel):
    name: str
    config: dict[str, Any]
    questions: int
    metrics: dict[str, Estimate]


class Experiment(BaseModel):
    id: str
    title: str
    question: str = Field(description="What the experiment set out to learn")
    created_at: datetime
    git_commit: str
    dataset: DatasetInfo
    models: dict[str, str]
    environment: dict[str, str]
    primary_metric: str
    variants: list[Variant]
    notes: list[str] = []


@router.get("/experiments")
def list_experiments(settings: Config, _: CurrentUser) -> list[Experiment]:
    """Every recorded experiment, in order. Empty until one has been run."""
    found = []
    for path in sorted(settings.experiments_dir.glob("E*.json")):
        try:
            found.append(Experiment.model_validate_json(path.read_bytes()))
        except (OSError, ValidationError):
            log.exception("skipping unreadable experiment %s", path.name)
    return found
