from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Segment:
    """One caption cue, exactly as supplied."""

    text: str
    start: float
    duration: float

    @property
    def end(self) -> float:
        return self.start + self.duration
