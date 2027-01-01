"""Files the user supplies, and requests to transcribe them or a YouTube video."""

import hashlib
import json
import shutil
from collections.abc import Iterable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from app.config import get_settings
from app.errors import AppError

# Files without a YouTube link get this kind of key instead of a video ID: "~", then v, a, or i
# for video, audio, or image. "~" cannot occur in a YouTube ID, so the two never collide.
UPLOAD_PREFIX = "~"
TYPES = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
    ".mov": "video/quicktime",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def is_upload(youtube_id: str) -> bool:
    return youtube_id.startswith(UPLOAD_PREFIX)


@dataclass(frozen=True)
class Received:
    path: Path
    suffix: str
    digest: str

    @property
    def upload_key(self) -> str:
        return UPLOAD_PREFIX + TYPES[self.suffix][0] + self.digest[:9]


def _root() -> Path:
    return get_settings().data_dir / "media"


def folder(video_id: int) -> Path:
    return _root() / str(video_id)


def receive(stream: BinaryIO | Iterable[bytes], filename: str) -> Received:
    """Copy an upload to a temporary file, refusing other types and oversized files."""
    suffix = Path(filename).suffix.lower()
    if suffix not in TYPES:
        raise AppError(
            "unsupported_media", f"Upload a video, audio, or image file: {', '.join(TYPES)}.", 415
        )
    limit = get_settings().max_media_bytes
    incoming = _root() / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    digest, size = hashlib.sha256(), 0
    path = incoming / uuid4().hex
    read = getattr(stream, "read", None)
    blocks = iter(partial(read, 1 << 20), b"") if read else stream
    try:
        with path.open("wb") as out:
            for block in blocks:
                size += len(block)
                if size > limit:
                    raise AppError("file_too_large", "The file is too large.", 413)
                digest.update(block)
                out.write(block)
        if not size:
            raise AppError("empty_file", "The file is empty.", 422)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return Received(path, suffix, digest.hexdigest())


def store(video_id: int, received: Received, *, translate: bool) -> None:
    """Keep the file and note that it still has to be transcribed."""
    request(video_id, translate=translate)
    received.path.replace(folder(video_id) / f"source{received.suffix}")


def request(video_id: int, *, translate: bool) -> None:
    """Note that a transcript is wanted. Without a file, it is made from the YouTube link."""
    target = folder(video_id)
    target.mkdir(parents=True, exist_ok=True)
    for old in target.glob("source.*"):
        old.unlink()
    (target / "request.json").write_text(json.dumps({"translate": translate}))


def recording(video_id: int) -> Path | None:
    return next(iter(sorted(folder(video_id).glob("source.*"))), None)


def pending(video_id: int) -> dict | None:
    """The transcription still to be done, if any."""
    request = folder(video_id) / "request.json"
    return json.loads(request.read_text()) if request.exists() else None


def finished(video_id: int, *, keep_recording: bool) -> None:
    (folder(video_id) / "request.json").unlink(missing_ok=True)
    # A video with a YouTube link is played from YouTube, so its file has served its purpose.
    if not keep_recording:
        remove(video_id)


def remove(video_id: int) -> None:
    shutil.rmtree(folder(video_id), ignore_errors=True)
