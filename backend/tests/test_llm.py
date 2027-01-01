import logging
import os

import httpx
import pytest
from pydantic import BaseModel, SecretStr

from app.config import get_settings
from app.errors import AppError
from app.llm import openai_compatible
from app.llm.base import generate
from app.llm.openai_compatible import OpenAICompatibleLLM

KEY = "test-key-value-do-not-log"
OK = {
    "model": "served-model",
    "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 7, "completion_tokens": 3},
}


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    waits = []
    monkeypatch.setattr(openai_compatible.time, "sleep", waits.append)
    return waits


def call(*replies):
    queue, seen = list(replies), []

    def handle(request):
        seen.append(request)
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    client = httpx.Client(transport=httpx.MockTransport(handle))
    llm = OpenAICompatibleLLM("https://llm.test/v1/", SecretStr(KEY), "asked", client=client)
    return lambda: llm.complete([{"role": "user", "content": "hi"}], {}, 10), seen


def test_success_reports_served_model_and_usage():
    run, seen = call(httpx.Response(200, json=OK))
    result = run()
    assert (result.model, result.input_tokens, result.output_tokens) == ("served-model", 7, 3)
    assert str(seen[0].url) == "https://llm.test/v1/chat/completions"
    assert seen[0].headers["authorization"] == f"Bearer {KEY}"


def test_retries_then_succeeds(no_sleep):
    run, _ = call(
        httpx.Response(429, headers={"retry-after": "3"}),
        httpx.ConnectError("x"),
        httpx.Response(200, json=OK),
    )
    run()
    assert no_sleep[0] == 3


@pytest.mark.parametrize(
    ("replies", "code"),
    [
        ([httpx.Response(401, text=KEY)], "llm_auth"),
        ([httpx.Response(400, text=KEY)], "llm_error"),
        ([httpx.Response(429)] * 3, "llm_rate_limited"),
        ([httpx.Response(503)] * 3, "llm_unavailable"),
        ([httpx.ConnectError(KEY)] * 3, "llm_unavailable"),
        ([httpx.ReadTimeout(KEY)], "llm_timeout"),
        ([httpx.Response(200, text="<html>")], "llm_error"),
        ([httpx.Response(200, json={"choices": []})], "llm_error"),
    ],
)
def test_failures_are_mapped_and_never_reveal_the_key(replies, code, caplog):
    caplog.set_level(logging.DEBUG)
    run, _ = call(*replies)
    with pytest.raises(AppError) as caught:
        run()
    assert caught.value.code == code
    assert KEY not in caplog.text + caught.value.message + repr(caught.value.details)


def test_missing_key_is_explained():
    with pytest.raises(AppError) as caught:
        openai_compatible.get_llm()
    assert caught.value.code == "llm_not_configured"


class Sum(BaseModel):
    total: int
    note: str | None


@pytest.mark.live
def test_live_structured_output():
    settings = get_settings()
    llm = OpenAICompatibleLLM(
        settings.llm_base_url, SecretStr(os.environ["LIVE_LLM_API_KEY"]), settings.llm_model
    )
    result = generate(llm, [{"role": "user", "content": "What is 19 + 23? No note."}], Sum)
    assert result.total == 42
