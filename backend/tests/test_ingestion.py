import json

import httpx
import pytest
from youtube_transcript_api import _errors as yt

from app.errors import AppError
from app.ingestion.autofetch import fetch_transcript
from app.ingestion.captions import InvalidTranscript, parse_transcript
from app.ingestion.youtube import (
    InvalidVideoUrl,
    VideoUnavailable,
    fetch_metadata,
    parse_video_id,
)
from app.preprocessing.types import Segment

ID = "aircAruvnKk"


@pytest.mark.parametrize(
    "url",
    [
        ID,
        f"https://www.youtube.com/watch?v={ID}",
        f"youtube.com/watch?v={ID}&t=30s",
        f"https://m.youtube.com/watch?list=x&v={ID}",
        f"https://youtu.be/{ID}?si=abc",
        f"https://www.youtube.com/shorts/{ID}",
        f"https://www.youtube.com/live/{ID}?feature=share",
        f"https://www.youtube-nocookie.com/embed/{ID}",
        f"  https://youtu.be/{ID}  ",
    ],
)
def test_accepts_youtube_urls(url):
    assert parse_video_id(url) == ID


@pytest.mark.parametrize(
    "url",
    [
        "",
        "hello",
        f"https://example.com/watch?v={ID}",
        f"https://youtube.com.evil.com/watch?v={ID}",
        f"https://evil.com/youtube.com/watch?v={ID}",
        f"https://youtube.com@evil.com/watch?v={ID}",
        f"javascript://youtube.com/watch?v={ID}",
        "https://www.youtube.com/channel/UCabcdefghijklmnop",
        "https://www.youtube.com/watch?v=short",
        f"https://www.youtube.com/watch?v={ID}extra",
        "https://www.youtube.com/watch",
        "https://[bad",
    ],
)
def test_rejects_everything_else(url):
    with pytest.raises(InvalidVideoUrl):
        parse_video_id(url)


def mock_client(status=200, body=None, error=None):
    def handle(request):
        if error:
            raise error
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_metadata():
    found = fetch_metadata(ID, mock_client(body={"title": "Nets", "author_name": "3B1B"}))
    assert (found.title, found.channel) == ("Nets", "3B1B")


@pytest.mark.parametrize(
    "client",
    [
        mock_client(500),
        mock_client(body={"no": "title"}),
        mock_client(error=httpx.ConnectError("down")),
    ],
)
def test_metadata_outage_is_not_fatal(client):
    assert fetch_metadata(ID, client) is None


@pytest.mark.parametrize("status", [401, 404])
def test_metadata_reports_private_or_missing_video(status):
    with pytest.raises(VideoUnavailable):
        fetch_metadata(ID, mock_client(status))


SRT = """1
00:00:01,000 --> 00:00:03,500
The rate is <i>0.01</i>
for 1 1 0 0.

2
00:01:00,250 --> 00:01:02,000
x < y &amp; y > z
"""


def test_srt_keeps_words_and_times():
    assert parse_transcript(SRT.encode()) == [
        Segment("The rate is 0.01 for 1 1 0 0.", 1.0, 2.5),
        Segment("x < y & y > z", 60.25, 1.75),
    ]


def test_srt_without_blank_lines_or_with_numeric_text():
    text = "1\n00:00:01,000 --> 00:00:02,000\n42\n2\n00:00:02,000 --> 00:00:03,000\nb\n"
    assert [s.text for s in parse_transcript(text.encode())] == ["42", "b"]


def test_vtt_with_header_settings_and_short_times():
    text = (
        "\ufeffWEBVTT\nKind: captions\n\nNOTE hi\n\nid\n"
        "00:01.000 --> 00:02.000 align:start\n<v Bob>Hi</v>\n"
    )
    assert parse_transcript(text.encode()) == [Segment("Hi", 1.0, 1.0)]


def test_youtube_automatic_vtt_is_not_duplicated():
    text = """WEBVTT

00:00:00.000 --> 00:00:02.000
 
so<00:00:00.500><c> today</c>

00:00:02.000 --> 00:00:02.010
so today
 

00:00:02.010 --> 00:00:04.000
so today
we<00:00:02.500><c> begin</c>
"""
    assert [s.text for s in parse_transcript(text.encode())] == ["so today", "we begin"]


def test_json_and_sorting():
    rows = [{"text": "b", "start": 5, "duration": 1}, {"text": "a", "start": 0, "duration": 2}]
    expected = [Segment("a", 0, 2), Segment("b", 5, 1)]
    assert parse_transcript(json.dumps(rows).encode()) == expected
    assert parse_transcript(json.dumps({"segments": rows}).encode()) == expected


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"just text",
        b"\xff\xfe\x00bad",
        b"[not json",
        b"{}",
        b'[{"text": "a"}]',
        b'[{"text": 1, "start": 0, "duration": 1}]',
        b'[{"text": "a", "start": -1, "duration": 1}]',
        b'[{"text": "a", "start": NaN, "duration": 1}]',
        b'[{"text": "a\\u0000", "start": 0, "duration": 1}]',
        b'[{"text": "backwards", "start": 5, "duration": -4}]',
    ],
)
def test_bad_transcripts_are_rejected(raw):
    with pytest.raises(InvalidTranscript):
        parse_transcript(raw)


def test_segment_limit():
    with pytest.raises(InvalidTranscript):
        parse_transcript(SRT.encode(), max_segments=1)


class FakeApi:
    def __init__(self, error):
        self.error = error

    def list(self, video_id):
        raise self.error


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (yt.TranscriptsDisabled(ID), "no_captions"),
        (yt.NoTranscriptFound(ID, ["en"], None), "unsupported_language"),
        (yt.VideoUnavailable(ID), "video_unavailable"),
        (yt.AgeRestricted(ID), "video_unavailable"),
        (yt.IpBlocked(ID), "fetch_blocked"),
        (ConnectionError(), "network"),
    ],
)
def test_autofetch_errors_are_explained(error, code):
    with pytest.raises(AppError) as caught:
        fetch_transcript(ID, ["en"], FakeApi(error))
    assert caught.value.code == code


def test_cue_that_ends_before_it_starts_keeps_its_start():
    raw = b"1\n00:00:05,000 --> 00:00:04,000\nHello\n\n2\n00:00:06,000 --> 00:00:07,000\nBye\n"
    assert [(s.start, s.duration) for s in parse_transcript(raw)] == [(5.0, 0.0), (6.0, 1.0)]
