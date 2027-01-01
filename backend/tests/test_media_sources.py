"""Gemini requests and direct downloads, with the network replaced."""

import json

import httpx
import pytest
from pydantic import SecretStr

from app.config import get_settings
from app.errors import AppError
from app.ingestion import gemini, remote
from app.services.media import TYPES

HOST = "https://generativelanguage.googleapis.com"


def model(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return gemini.Gemini("test-key", "some-model", client, sleep=lambda _: None)


def reply(text, reason="STOP"):
    body = {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": reason}]}
    return httpx.Response(200, json=body)


def test_speech_and_screen_text_become_timed_segments():
    text = "LANGUAGE: hi\n[0:00:02] SAY: नमस्ते\n[00:07] SCREEN: Output Parsers\nnoise\n"
    seen = []

    def handler(request):
        seen.append(request)
        return reply(text + "[1:00:01] SAY: bye")

    result = model(handler).transcribe({"fileData": {"fileUri": "u"}}, "video")
    assert result.language == "hi"
    assert [(s.start, s.duration, s.text) for s in result.segments] == [
        (2.0, 5.0, "नमस्ते"),
        (7.0, 3594.0, "On screen: Output Parsers"),
        (3601.0, 5.0, "bye"),
    ]
    assert seen[0].headers["x-goog-api-key"] == "test-key"
    assert "test-key" not in str(seen[0].url)


def test_a_cut_off_answer_is_continued():
    replies = iter(
        [
            reply("LANGUAGE: en\n[0:01] SAY: one\n[0:05] SAY: two\n[0:09] SAY: thr", "MAX_TOKENS"),
            reply("[0:05] SAY: two\n[0:09] SAY: three"),
        ]
    )
    prompts = []

    def handler(request):
        prompts.append(json.loads(request.content)["contents"][0]["parts"][1]["text"])
        return next(replies)

    result = model(handler).transcribe({}, "audio")
    assert [s.text for s in result.segments] == ["one", "two", "three"]
    assert "from 00:05" in prompts[1]


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (reply("[0:01] SAY: a", "RECITATION"), "media_blocked"),
        (reply("[0:00] SAY: a\n[0:00] SAY: b", "MAX_TOKENS"), "media_incomplete"),
        (reply("LANGUAGE: en"), "no_speech"),
        (reply("[0:01] SAY: a\n[H:00:01:05] SAY: b"), "media_unreadable"),
        (httpx.Response(400, json={}), "media_refused"),
        (httpx.Response(401, json={}), "media_key_refused"),
    ],
)
def test_failures_are_reported_not_hidden(answer, code):
    with pytest.raises(AppError) as raised:
        model(lambda _: answer).transcribe({}, "video")
    assert raised.value.code == code


def test_a_photo_is_read_without_times():
    result = model(lambda _: reply("LANGUAGE: en\nSCREEN: Total: 40")).transcribe({}, "image")
    assert [(s.start, s.text) for s in result.segments] == [(0.0, "Total: 40")]


def test_a_file_is_uploaded_used_and_deleted(tmp_path, monkeypatch):
    path = tmp_path / "a.mp3"
    path.write_bytes(b"sound")
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path))
        if request.url.path == "/upload/v1beta/files" and not request.url.query:
            return httpx.Response(
                200, headers={"x-goog-upload-url": f"{HOST}/upload/v1beta/files?id=1"}
            )
        if request.url.path == "/upload/v1beta/files":
            assert request.read() == b"sound"
            return httpx.Response(200, json={"file": {"name": "files/x", "state": "PROCESSING"}})
        if request.method == "GET":
            return httpx.Response(200, json={"name": "files/x", "state": "ACTIVE", "uri": "u"})
        if request.method == "DELETE":
            return httpx.Response(200, json={})
        return reply("LANGUAGE: en\n[0:00] SAY: hello")

    monkeypatch.setattr(gemini, "client", lambda: model(handler))
    monkeypatch.setattr(gemini, "INLINE_LIMIT", 0)  # treat it as a large file
    result = gemini.from_file(path, "audio/mpeg", translate=False, progress=lambda _: None)
    assert result.segments[0].text == "hello"
    assert calls[-1] == ("DELETE", "/v1beta/files/x")


def test_the_key_is_not_sent_to_another_upload_host(tmp_path):
    path = tmp_path / "a.mp3"
    path.write_bytes(b"sound")
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        return httpx.Response(200, headers={"x-goog-upload-url": "https://evil.example/u"})

    with pytest.raises(AppError):
        model(handler).upload(path, "audio/mpeg")
    assert hosts == ["generativelanguage.googleapis.com"]


def test_another_providers_key_is_never_used(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_api_key", SecretStr("other"))
    monkeypatch.setattr(settings, "llm_base_url", "https://api.example.com/v1")
    with pytest.raises(AppError):
        gemini.api_key()


def resolve_to(address):
    return lambda *_, **__: [(0, 0, 0, "", (address, 443))]


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"])
def test_private_addresses_are_refused(address):
    with pytest.raises(AppError):
        remote.check_link("https://example.com/a.mp4", resolve_to(address))


def test_public_links_only_over_http():
    remote.check_link("https://example.com/a.mp4", resolve_to("93.184.215.14"))
    with pytest.raises(AppError):
        remote.check_link("file:///etc/passwd")


def download(handler, url):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    checked = []
    for name, blocks in remote.fetch(url, TYPES, client, check=checked.append):
        return name, b"".join(blocks), checked


def test_every_redirect_is_checked():
    def handler(request):
        if request.url.path == "/go":
            return httpx.Response(302, headers={"location": "https://cdn.example.com/get?id=1"})
        return httpx.Response(200, headers={"content-type": "video/mp4"}, content=b"film")

    name, data, checked = download(handler, "https://example.com/go")
    assert (name, data) == ("get.mp4", b"film")
    assert checked == ["https://example.com/go", "https://cdn.example.com/get?id=1"]


def test_a_web_page_is_not_a_video():
    page = httpx.Response(200, headers={"content-type": "text/html"}, content=b"<html>")
    with pytest.raises(AppError, match="Web pages with a player"):
        download(lambda _: page, "https://example.com/watch/1")


def stream(text, tokens=5000, finish="stop"):
    events = [
        {"choices": [{"delta": {"content": text}, "finish_reason": None}]},
        {"choices": [{"delta": {}, "finish_reason": finish}]},
        {"choices": [], "usage": {"prompt_tokens": tokens}},
    ]
    body = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
    return httpx.Response(200, content=body.encode())


def test_youtube_links_and_small_files_use_the_chat_interface(tmp_path, monkeypatch):
    sent = []

    def handler(request):
        sent.append(request)
        return stream("LANGUAGE: en\n[00:03] SAY: hello")

    monkeypatch.setattr(gemini, "client", lambda: model(handler))
    path = tmp_path / "a.png"
    path.write_bytes(b"picture")
    gemini.from_youtube("aircAruvnKk", translate=False, progress=lambda _: None)
    gemini.from_file(path, "audio/wav", translate=False, progress=lambda _: None)
    urls = [json.loads(r.content)["messages"][0]["content"][0]["image_url"]["url"] for r in sent]
    assert urls[0] == "https://www.youtube.com/watch?v=aircAruvnKk"
    assert urls[1] == "data:audio/wav;base64,cGljdHVyZQ=="
    assert {r.url.path for r in sent} == {"/v1beta/openai/chat/completions"}
    assert sent[0].headers["authorization"] == "Bearer test-key"


def test_a_video_the_model_did_not_open_is_refused(monkeypatch):
    # Without the video, any transcript would be made up.
    reply_without_video = stream("[00:00] SAY: invented", tokens=300)
    monkeypatch.setattr(gemini, "client", lambda: model(lambda _: reply_without_video))
    with pytest.raises(AppError) as raised:
        gemini.from_youtube("aircAruvnKk", translate=False, progress=lambda _: None)
    assert raised.value.code == "media_refused"


def test_a_busy_service_is_tried_again():
    replies = iter([httpx.Response(503), reply("[0:01] SAY: hello")])
    result = model(lambda _: next(replies)).transcribe({}, "audio")
    assert result.segments[0].text == "hello"
