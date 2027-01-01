"""Adapter for any provider with an OpenAI-compatible chat API. Gemini is the default."""

import contextlib
import logging
import time
from collections.abc import Sequence
from functools import lru_cache
from typing import Any

import httpx
from pydantic import SecretStr

from app.config import get_settings
from app.errors import AppError
from app.llm.base import LLM, ChatMessage, Completion

log = logging.getLogger(__name__)
_RETRY_STATUS = {429, 500, 502, 503, 504}
_MAX_WAIT_S = 20.0


class OpenAICompatibleLLM:
    def __init__(
        self,
        base_url: str,
        api_key: SecretStr,
        model: str,
        timeout_s: float = 60,
        attempts: int = 3,
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._key = api_key
        self._attempts = attempts
        self._client = client or httpx.Client(timeout=timeout_s)

    def complete(
        self, messages: Sequence[ChatMessage], schema: dict[str, Any], max_tokens: int
    ) -> Completion:
        body = {
            "model": self.model,
            "messages": list(messages),
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "output", "strict": True, "schema": schema},
            },
        }
        started = time.perf_counter()
        response = self._post(body)
        try:
            data = response.json()
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
            usage = data.get("usage") or {}
        except (ValueError, LookupError, TypeError, AttributeError):
            raise AppError(
                "llm_error", "The language model returned an unreadable response.", 502
            ) from None
        if choice.get("finish_reason") == "content_filter":
            raise AppError("llm_refused", "The language model declined this request.", 422)
        return Completion(
            text=text,
            model=str(data.get("model") or self.model),
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            latency_ms=(time.perf_counter() - started) * 1000,
        )

    def _post(self, body: dict[str, Any]) -> httpx.Response:
        """Send with retries. Only the status is logged: never headers, prompts, or the key."""
        wait = 1.0
        for attempt in range(1, self._attempts + 1):
            last = attempt == self._attempts
            try:
                response = self._client.post(
                    self._url,
                    json=body,
                    headers={"Authorization": f"Bearer {self._key.get_secret_value()}"},
                )
            except httpx.TimeoutException:
                raise AppError(
                    "llm_timeout", "The language model took too long to answer.", 504
                ) from None
            except httpx.HTTPError as exc:
                log.warning("llm connection failed: %s", type(exc).__name__)
                if last:
                    raise AppError(
                        "llm_unavailable", "The language model could not be reached.", 503
                    ) from None
            else:
                status = response.status_code
                if status == 200:
                    return response
                log.warning("llm returned status %d", status)
                if status in (401, 403):
                    raise AppError(
                        "llm_auth", "The language model provider rejected the API key.", 502
                    )
                if status not in _RETRY_STATUS:
                    raise AppError(
                        "llm_error", f"The language model request failed ({status}).", 502
                    )
                if last:
                    if status == 429:
                        raise AppError(
                            "llm_rate_limited",
                            "The language model's rate limit was reached. Wait a minute and retry.",
                            429,
                        )
                    raise AppError(
                        "llm_unavailable", "The language model is temporarily unavailable.", 503
                    )
                with contextlib.suppress(ValueError):
                    wait = max(wait, float(response.headers.get("retry-after", 0)))
            time.sleep(min(wait, _MAX_WAIT_S))
            wait *= 2
        raise AssertionError("unreachable")


@lru_cache
def _build(base_url: str, api_key: SecretStr, model: str, timeout_s: float) -> OpenAICompatibleLLM:
    return OpenAICompatibleLLM(base_url, api_key, model, timeout_s)


def get_llm() -> LLM:
    settings = get_settings()
    if settings.llm_api_key is None:
        raise AppError(
            "llm_not_configured",
            "No language model key is set. Add LLM_API_KEY to .env and restart. "
            "Search and transcripts work without it.",
            503,
        )
    return _build(
        settings.llm_base_url, settings.llm_api_key, settings.llm_model, settings.llm_timeout_s
    )
