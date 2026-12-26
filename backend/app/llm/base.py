"""What the rest of the app needs from a language model."""

import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, TypedDict

from pydantic import BaseModel, ValidationError

from app.errors import AppError

log = logging.getLogger(__name__)


class ChatMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class Completion:
    text: str
    model: str  # as reported by the provider, not as requested
    input_tokens: int
    output_tokens: int
    latency_ms: float


class LLM(Protocol):
    def complete(
        self, messages: Sequence[ChatMessage], schema: dict[str, Any], max_tokens: int
    ) -> Completion:
        """Return JSON text that should follow the schema. Raises AppError on failure."""


@dataclass
class Usage:
    """Totals over every call made for one request, including repairs."""

    model: str | None = None
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0

    def add(self, c: Completion) -> None:
        self.model = c.model
        self.calls += 1
        self.input_tokens += c.input_tokens
        self.output_tokens += c.output_tokens
        self.latency_ms += c.latency_ms


class InvalidOutput(AppError):
    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__(
            "invalid_model_output",
            "The language model returned an unusable result twice. Try again.",
            502,
        )
        self.problems = list(problems)


def inline_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON schema with references expanded, since providers differ in their support for $ref."""
    schema = model.model_json_schema()
    definitions = schema.pop("$defs", {})

    def expand(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return expand(definitions[node["$ref"].rsplit("/", 1)[-1]])
            return {
                k: expand(v)
                for k, v in node.items()
                if k not in ("title", "default")
                or not isinstance(v, str | int | float | bool | None | list)
            }
        if isinstance(node, list):
            return [expand(v) for v in node]
        return node

    return expand(schema)


@dataclass
class Generation[T]:
    data: T
    usage: Usage = field(default_factory=Usage)


def generate[T: BaseModel](
    llm: LLM,
    messages: Sequence[ChatMessage],
    output: type[T],
    *,
    check: Callable[[T], list[str]] = lambda _: [],
    usage: Usage | None = None,
    max_tokens: int = 4096,
) -> T:
    """Get validated output. If it is invalid, explain why and ask once more."""
    usage = usage if usage is not None else Usage()
    schema = inline_schema(output)
    conversation = list(messages)
    problems: list[str] = []
    for _ in range(2):
        completion = llm.complete(conversation, schema, max_tokens)
        usage.add(completion)
        try:
            data = output.model_validate_json(completion.text)
            problems = check(data)
            if not problems:
                return data
        except ValidationError as exc:
            problems = [
                f"{'.'.join(map(str, e['loc'])) or 'output'}: {e['msg']}" for e in exc.errors()[:8]
            ]
        log.warning("model output rejected", extra={"fields": {"problems": problems}})
        conversation += [
            {"role": "assistant", "content": completion.text},
            {
                "role": "user",
                "content": "That output is invalid. Fix these problems and return the complete "
                "corrected JSON:\n" + json.dumps(problems, ensure_ascii=False),
            },
        ]
    raise InvalidOutput(problems)
