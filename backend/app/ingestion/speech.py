"""Speech-to-text for a recording the user supplies. The model runs on this machine.

The audio never leaves the server. Times come from the speech model, which measures them from the
audio. They are stored with the text, like the times of an uploaded caption file.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.errors import AppError
from app.preprocessing.types import Segment


@dataclass(frozen=True)
class Transcription:
    segments: list[Segment]
    language: str


@lru_cache(maxsize=1)
def _load(model: str):
    # Imported late: it is large, and only the worker needs it.
    from faster_whisper import WhisperModel

    return WhisperModel(model, device="auto", compute_type="int8")


def transcribe(
    path: Path,
    *,
    model: str,
    translate: bool = False,
    language: str | None = None,
    progress: Callable[[float], None] = lambda _: None,
) -> Transcription:
    """Write down what is said. `translate` gives English text whatever is spoken."""
    whisper = _load(model)
    try:
        found, info = whisper.transcribe(
            str(path),
            task="translate" if translate else "transcribe",
            language=language,
            vad_filter=True,  # skip silence, where the model tends to invent text
        )
        segments = []
        # The generator does the work, one stretch of audio at a time.
        for s in found:
            if text := s.text.strip():
                start = max(float(s.start), 0.0)
                segments.append(Segment(text, start, max(float(s.end) - start, 0.0)))
            if info.duration:
                progress(min(s.end / info.duration, 1.0))
    except (OSError, ValueError, IndexError) as exc:
        # PyAV's errors derive from these. IndexError means the file has no audio stream.
        raise AppError(
            "unreadable_media", "No sound could be read from this file. Try MP4, MP3, or WAV."
        ) from exc
    if not segments:
        raise AppError("no_speech", "No speech was found in this recording.")
    return Transcription(segments, "en" if translate else info.language)
