"""whisper-meeting-minutes: audio -> transcript -> structured, bilingual meeting minutes."""
from .extract import build_minutes
from .llm import make_minutes
from .models import ActionItem, Minutes, Note, Segment
from .render import to_json, to_markdown
from .transcript import load as load_transcript

__all__ = ["ActionItem", "Minutes", "Note", "Segment", "build_minutes", "load_transcript", "make_minutes", "to_json", "to_markdown"]
__version__ = "0.1.0"
