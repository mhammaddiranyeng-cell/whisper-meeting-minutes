"""Claude engine: transcript -> minutes as schema-validated JSON.

Uses the official ``anthropic`` SDK with structured outputs (``output_config.format``)
so the response is guaranteed to parse. Any failure (no key, network error, refusal,
bad JSON) falls back to the offline extractor, and the reason is recorded in
``Minutes.warnings`` instead of crashing a pipeline that runs unattended.
"""
from __future__ import annotations

import json
import os
from datetime import date

from .extract import build_minutes
from .lang import detect_language
from .models import ActionItem, Minutes, Note, Segment
from .transcript import speaker_time, to_text

MODEL = "claude-opus-5-5"

_NOTE = {
    "type": "object",
    "properties": {
        "text": {"type": "string"},
        "speaker": {"type": ["string", "null"]},
        "timestamp": {"type": ["string", "null"], "description": "HH:MM:SS from the transcript"},
    },
    "required": ["text", "speaker", "timestamp"],
    "additionalProperties": False,
}

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "array", "items": {"type": "string"}, "description": "2-4 bullet sentences"},
        "topics": {"type": "array", "items": {"type": "string"}},
        "decisions": {"type": "array", "items": _NOTE},
        "action_items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string", "description": "speaker name exactly as in the transcript, or 'Team'"},
                    "task": {"type": "string", "description": "imperative, without the due date"},
                    "due": {"type": ["string", "null"], "description": "YYYY-MM-DD, resolved against the meeting date"},
                    "due_text": {"type": ["string", "null"], "description": "the deadline phrase as spoken"},
                    "timestamp": {"type": ["string", "null"]},
                },
                "required": ["owner", "task", "due", "due_text", "timestamp"],
                "additionalProperties": False,
            },
        },
        "risks": {"type": "array", "items": _NOTE},
        "open_questions": {"type": "array", "items": _NOTE},
    },
    "required": ["summary", "topics", "decisions", "action_items", "risks", "open_questions"],
    "additionalProperties": False,
}

SYSTEM = """You write meeting minutes from speaker-labelled transcripts. Meetings may be in
English, Arabic (MSA or Levantine dialect) or a mix of both with English technical terms.

Rules:
- Use only what was said. Never invent owners, dates or decisions.
- An action item needs a clear owner: someone who committed ("I'll...", "رح...") or who
  accepted a request. If the owner is unclear, use "Team" only when the group committed.
- Resolve relative deadlines ("by Friday", "بكرا", "next week") to YYYY-MM-DD using the
  meeting date; the next occurrence strictly after the meeting date. null if none.
- Timestamps are the HH:MM:SS of the utterance where the item was said.
- Write the summary, tasks and notes in {language_name}. Keep names and technical terms as spoken."""

_LANG_NAMES = {"en": "English", "ar": "Arabic", "mixed": "the main language of the meeting"}


def _client():
    import anthropic

    return anthropic.Anthropic()


def claude_minutes(
    segments: list[Segment],
    today: date,
    title: str = "Meeting minutes",
    output_language: str | None = None,
    client=None,
) -> Minutes:
    """Ask Claude for minutes. Raises on any API / parsing problem (see :func:`make_minutes`)."""
    language = detect_language(" ".join(s.text for s in segments))
    out_lang = output_language or language
    client = client or _client()
    weekday = today.strftime("%A")
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM.format(language_name=_LANG_NAMES.get(out_lang, out_lang)),
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{
            "role": "user",
            "content": f"Meeting date: {today.isoformat()} ({weekday})\nTitle: {title}\n\n<transcript>\n{to_text(segments)}\n</transcript>",
        }],
    )
    if getattr(response, "stop_reason", None) == "refusal":
        raise RuntimeError("Claude declined the request (stop_reason=refusal)")
    if getattr(response, "stop_reason", None) == "max_tokens":
        raise RuntimeError("Claude response was truncated (max_tokens)")
    text = next(b.text for b in response.content if getattr(b, "type", None) == "text")
    data = json.loads(text)
    return Minutes(
        title=title,
        date=today.isoformat(),
        language=language,
        engine="claude",
        summary=list(data["summary"]),
        topics=list(data["topics"]),
        decisions=[Note(**n) for n in data["decisions"]],
        action_items=[ActionItem(**a) for a in data["action_items"]],
        risks=[Note(**n) for n in data["risks"]],
        open_questions=[Note(**n) for n in data["open_questions"]],
        attendees=speaker_time(segments),
        duration=round(max(s.end for s in segments) - min(s.start for s in segments), 1),
    )


def make_minutes(
    segments: list[Segment],
    today: date,
    title: str = "Meeting minutes",
    engine: str = "auto",
    output_language: str | None = None,
    client=None,
) -> Minutes:
    """Build minutes with the requested engine.

    ``engine``: ``"offline"`` (rules only), ``"claude"`` (Claude, fall back on error) or
    ``"auto"`` (Claude when ``ANTHROPIC_API_KEY`` is set or a client is passed).
    """
    if engine not in {"auto", "offline", "claude"}:
        raise ValueError(f"unknown engine {engine!r}")
    use_claude = engine == "claude" or (engine == "auto" and (client is not None or os.environ.get("ANTHROPIC_API_KEY")))
    if not use_claude:
        return build_minutes(segments, today, title)
    try:
        return claude_minutes(segments, today, title, output_language, client=client)
    except Exception as exc:  # noqa: BLE001 - any failure degrades to the offline engine
        minutes = build_minutes(segments, today, title)
        minutes.warnings.append(f"Claude engine unavailable ({type(exc).__name__}: {exc}); used offline rules.")
        return minutes
