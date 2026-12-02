"""Command line: ``python -m meeting_minutes <audio|transcript> [options]``."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

from . import transcript
from .llm import make_minutes
from .render import to_json, to_markdown


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="meeting_minutes",
        description="Audio or transcript -> structured meeting minutes and action items (English / Arabic).",
    )
    p.add_argument("input", help="audio file (needs faster-whisper) or .txt / .json transcript")
    p.add_argument("--date", type=date.fromisoformat, default=None, help="meeting date YYYY-MM-DD (default: today)")
    p.add_argument("--title", default=None, help="minutes title (default: file name)")
    p.add_argument("--engine", choices=["auto", "offline", "claude"], default="auto",
                   help="auto = Claude when ANTHROPIC_API_KEY is set, else offline rules")
    p.add_argument("--lang", choices=["en", "ar"], default=None, help="language of the minutes (default: follow the meeting)")
    p.add_argument("--whisper-model", default="small", help="faster-whisper model size for audio input")
    p.add_argument("--out", type=Path, default=None, help="write Markdown here (default: stdout)")
    p.add_argument("--json", type=Path, default=None, dest="json_out", help="also write JSON minutes here")
    p.add_argument("--save-transcript", type=Path, default=None, help="save the transcript as JSON segments")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        segments = transcript.load(args.input, model_size=args.whisper_model, language=args.lang)
    except (FileNotFoundError, transcript.TranscriptError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.save_transcript:
        args.save_transcript.write_text(
            json.dumps([asdict(s) for s in segments], ensure_ascii=False, indent=2), encoding="utf-8"
        )

    title = args.title or Path(args.input).stem.replace("_", " ").replace("-", " ").title()
    minutes = make_minutes(segments, args.date or date.today(), title, engine=args.engine, output_language=args.lang)
    md = to_markdown(minutes, args.lang)

    if args.out:
        args.out.write_text(md, encoding="utf-8")
        print(f"wrote {args.out} ({len(minutes.action_items)} action items, engine={minutes.engine})", file=sys.stderr)
    else:
        sys.stdout.write(md)
    if args.json_out:
        args.json_out.write_text(to_json(minutes), encoding="utf-8")
    for w in minutes.warnings:
        print(f"warning: {w}", file=sys.stderr)
    return 0
