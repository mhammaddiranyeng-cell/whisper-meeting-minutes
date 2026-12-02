"""Get a speaker-labelled transcript from audio (faster-whisper) or from a file.

Supported inputs
----------------
* ``.txt`` - one utterance per line: ``[HH:MM:SS] Speaker: text`` (``[MM:SS]`` also
  works). Lines without a timestamp continue the previous utterance; ``#`` lines are
  comments.
* ``.json`` - a list of ``{"start", "end", "speaker", "text"}`` objects (the shape
  this tool writes with ``--save-transcript``).
* audio (``.wav .mp3 .m4a .ogg .flac .webm``) - transcribed locally with faster-whisper
  when it is installed. Whisper does not diarise, so audio segments are attributed to
  ``Speaker`` unless you post-process them.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .models import Segment

AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm", ".mp4"}
_LINE = re.compile(
    r"^\s*\[(?P<ts>\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?)\]\s*(?P<speaker>[^:：]{1,40}?)\s*[:：]\s*(?P<text>.+?)\s*$"
)


class TranscriptError(ValueError):
    """Raised for unreadable or empty transcripts."""


def parse_ts(ts: str) -> float:
    parts = [float(p) for p in ts.split(":")]
    secs = 0.0
    for p in parts:
        secs = secs * 60 + p
    return secs


def parse_text(text: str) -> list[Segment]:
    segments: list[Segment] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _LINE.match(line)
        if m:
            segments.append(Segment(parse_ts(m["ts"]), parse_ts(m["ts"]), m["speaker"].strip(), m["text"]))
        elif segments:
            segments[-1].text += " " + line
        else:
            raise TranscriptError(f"line {lineno}: expected '[HH:MM:SS] Speaker: text', got {raw!r}")
    if not segments:
        raise TranscriptError("transcript is empty")
    # an utterance ends where the next one starts; give the last one a duration from its length
    for cur, nxt in zip(segments, segments[1:]):
        cur.end = max(cur.start, nxt.start)
    last = segments[-1]
    last.end = last.start + max(2.0, len(last.text.split()) / 2.5)
    return segments


def parse_json(data: list[dict]) -> list[Segment]:
    if not isinstance(data, list) or not data:
        raise TranscriptError("JSON transcript must be a non-empty list of segments")
    try:
        return [
            Segment(float(d["start"]), float(d.get("end", d["start"])), str(d.get("speaker") or "Speaker"), str(d["text"]).strip())
            for d in data
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise TranscriptError(f"bad segment in JSON transcript: {exc}") from exc


def transcribe_audio(path: str | Path, model_size: str = "small", language: str | None = None) -> list[Segment]:
    """Transcribe audio with faster-whisper on CPU (int8), e.g. on a laptop or Raspberry Pi."""
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Audio input needs faster-whisper: pip install -r requirements-audio.txt "
            "(or pass a .txt/.json transcript instead)"
        ) from exc
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    # language=None lets Whisper auto-detect Arabic vs English
    raw_segments, _info = model.transcribe(str(path), language=language, vad_filter=True)
    segments = [Segment(float(s.start), float(s.end), "Speaker", s.text.strip()) for s in raw_segments if s.text.strip()]
    if not segments:
        raise TranscriptError("no speech found in audio")
    return segments


def load(path: str | Path, model_size: str = "small", language: str | None = None) -> list[Segment]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    ext = p.suffix.lower()
    if ext in AUDIO_EXTS:
        return transcribe_audio(p, model_size=model_size, language=language)
    if ext == ".json":
        return parse_json(json.loads(p.read_text(encoding="utf-8")))
    return parse_text(p.read_text(encoding="utf-8"))


def to_text(segments: list[Segment]) -> str:
    """Render segments back to the ``[HH:MM:SS] Speaker: text`` format."""
    return "\n".join(f"[{s.timestamp}] {s.speaker}: {s.text}" for s in segments)


def speaker_time(segments: list[Segment]) -> dict[str, float]:
    out: dict[str, float] = {}
    for s in segments:
        out[s.speaker] = round(out.get(s.speaker, 0.0) + max(0.0, s.end - s.start), 1)
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))
