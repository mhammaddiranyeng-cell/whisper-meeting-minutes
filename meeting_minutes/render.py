"""Render minutes as bilingual Markdown or JSON."""
from __future__ import annotations

import json

from .models import Minutes, Note, fmt_ts

LABELS = {
    "en": {
        "date": "Date", "duration": "Duration", "engine": "Engine", "language": "Language",
        "summary": "Summary", "topics": "Topics", "decisions": "Decisions", "actions": "Action items",
        "owner": "Owner", "task": "Task", "due": "Due", "said_at": "Said at", "risks": "Risks & concerns",
        "open": "Open questions", "attendees": "Attendees (talk time)", "none": "None recorded.",
        "unscheduled": "no date",
    },
    "ar": {
        "date": "التاريخ", "duration": "المدة", "engine": "المحرك", "language": "اللغة",
        "summary": "الملخص", "topics": "المواضيع", "decisions": "القرارات", "actions": "المهام",
        "owner": "المسؤول", "task": "المهمة", "due": "الموعد", "said_at": "التوقيت", "risks": "المخاطر والمخاوف",
        "open": "أسئلة مفتوحة", "attendees": "الحضور (مدة الكلام)", "none": "لا يوجد.",
        "unscheduled": "بدون موعد",
    },
}


def _labels(m: Minutes, lang: str | None) -> tuple[dict, str]:
    lang = lang or ("ar" if m.language == "ar" else "en")
    return LABELS.get(lang, LABELS["en"]), lang


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _notes(notes: list[Note], none: str) -> list[str]:
    if not notes:
        return [f"_{none}_"]
    return [f"- {n.text}" + (f" — {n.speaker}" if n.speaker else "") + (f" `[{n.timestamp}]`" if n.timestamp else "") for n in notes]


def to_markdown(m: Minutes, lang: str | None = None) -> str:
    L, lang = _labels(m, lang)
    out = [f"# {m.title}", ""]
    out.append(f"**{L['date']}:** {m.date} · **{L['duration']}:** {fmt_ts(m.duration)} · "
               f"**{L['language']}:** {m.language} · **{L['engine']}:** {m.engine}")
    out.append("")
    for w in m.warnings:
        out += [f"> ⚠️ {w}", ""]
    if lang == "ar":
        out += ['<div dir="rtl">', ""]

    out += [f"## {L['summary']}", ""] + ([f"- {s}" for s in m.summary] or [f"_{L['none']}_"]) + [""]
    if m.topics:
        out += [f"**{L['topics']}:** " + ", ".join(m.topics), ""]

    out += [f"## {L['decisions']}", ""] + _notes(m.decisions, L["none"]) + [""]

    out += [f"## {L['actions']}", ""]
    if m.action_items:
        out += [f"| # | {L['owner']} | {L['task']} | {L['due']} | {L['said_at']} |", "|---|---|---|---|---|"]
        for i, a in enumerate(m.action_items, 1):
            due = a.due or L["unscheduled"]
            if a.due_text and a.due:
                due += f" ({a.due_text})"
            out.append(f"| {i} | {_cell(a.owner)} | {_cell(a.task)} | {_cell(due)} | {a.timestamp or ''} |")
    else:
        out.append(f"_{L['none']}_")
    out.append("")

    out += [f"## {L['risks']}", ""] + _notes(m.risks, L["none"]) + [""]
    out += [f"## {L['open']}", ""] + _notes(m.open_questions, L["none"]) + [""]

    out += [f"## {L['attendees']}", ""]
    total = sum(m.attendees.values()) or 1
    for name, secs in m.attendees.items():
        out.append(f"- {name}: {fmt_ts(secs)} ({100 * secs / total:.0f}%)")
    out.append("")
    if lang == "ar":
        out += ["</div>", ""]
    return "\n".join(out)


def to_json(m: Minutes) -> str:
    return json.dumps(m.to_dict(), ensure_ascii=False, indent=2)
