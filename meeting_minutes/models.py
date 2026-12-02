"""Data model shared by every stage of the pipeline."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


def fmt_ts(seconds: float) -> str:
    """Format seconds as HH:MM:SS."""
    s = int(round(seconds))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


@dataclass
class Segment:
    """One utterance of the transcript."""

    start: float
    end: float
    speaker: str
    text: str

    @property
    def timestamp(self) -> str:
        return fmt_ts(self.start)


@dataclass
class ActionItem:
    owner: str
    task: str
    due: str | None = None  # ISO date (YYYY-MM-DD) when it could be resolved
    due_text: str | None = None  # the phrase that was said, e.g. "by Friday"
    timestamp: str | None = None


@dataclass
class Note:
    """A decision, risk or open question, anchored to the moment it was said."""

    text: str
    speaker: str | None = None
    timestamp: str | None = None


@dataclass
class Minutes:
    title: str
    date: str
    language: str  # "en", "ar" or "mixed"
    engine: str  # "offline" or "claude"
    summary: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    decisions: list[Note] = field(default_factory=list)
    action_items: list[ActionItem] = field(default_factory=list)
    risks: list[Note] = field(default_factory=list)
    open_questions: list[Note] = field(default_factory=list)
    attendees: dict[str, float] = field(default_factory=dict)  # speaker -> seconds spoken
    duration: float = 0.0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Minutes":
        d = dict(d)
        d["decisions"] = [Note(**n) for n in d.get("decisions", [])]
        d["risks"] = [Note(**n) for n in d.get("risks", [])]
        d["open_questions"] = [Note(**n) for n in d.get("open_questions", [])]
        d["action_items"] = [ActionItem(**a) for a in d.get("action_items", [])]
        return cls(**d)
