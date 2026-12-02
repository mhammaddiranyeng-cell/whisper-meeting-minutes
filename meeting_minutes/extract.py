"""Offline, rule-based minutes extractor for English and (Levantine / MSA) Arabic.

No model, no network: deterministic patterns over each sentence of the transcript.
It is the fallback when no ANTHROPIC_API_KEY is set, and the baseline the Claude
engine is compared against.

What it understands
-------------------
* self-commitments   "I'll collect ... by Friday" / "رح جمّع ... يوم الجمعة"
* requests + replies "Karim, can you add ...?" -> "Sure, by Wednesday" (owner = Karim,
                     due taken from the reply) / "كريم، فيك تزيد ...؟" -> "أكيد، الأربعاء"
* named assignments  "Action item: Karim to update the diagram by 10 December"
* team obligations   "we need to ... by end of month" / "لازم ... الأسبوع الجاي"
* decisions, risks and open questions by keyword family in both languages.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date

from .dates import find_due
from .lang import detect_language, normalize, tokens
from .models import ActionItem, Minutes, Note, Segment, fmt_ts
from .transcript import speaker_time

_HARAKAT = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_SENT_SPLIT = re.compile(r"(?<=[.!?؟])\s+")
A = "[اأإآ]"  # any alef

# ---- pattern families (matched case-insensitively on harakat-free text) ----
SELF_COMMIT = [
    re.compile(r"\b(?:i'?ll|i will|i'?m going to|i am going to|i can take|let me)\s+(?:also\s+)?", re.I),
    re.compile(rf"(?:^|\s)(?:رح|راح|ح)\s+(?=[^\sنتي])"),  # first-person future: رح جمّع / رح ابعت
    re.compile(rf"(?:^|\s)(?:سوف\s+)?س{A}(?=قوم|عمل|رسل|جهز|تابع|بعث|كتب|حضر)"),  # سأقوم / سأرسل
    re.compile(r"(?:^|\s)(?=ب(?:خلص|عمل|بعت|جيب|حضر|رتب|تابع|كتب)\w*)"),  # بخلصها / ببعت
    re.compile(r"(?:^|\s)(?:عليي|عليّ|علي)\s+(?=ال)"),
]
REQUEST = [
    re.compile(r"\b(?:can|could|would)\s+you\s+(?:also\s+|please\s+)?", re.I),
    re.compile(r"\bplease\s+(?=\w)", re.I),
    re.compile(r"(?:^|\s)(?:فيك|فيكي|ممكن|بتقدر|بتقدري|يا ريت)\s+(?=ت)"),
]
TEAM = [
    re.compile(r"\bwe\s+(?:need to|have to|must|should)\s+", re.I),
    re.compile(r"(?:^|\s)(?:لازم|يجب|منحتاج)\s+"),
]
AFFIRMATIVE = re.compile(
    rf"^\s*(?:sure|yes|yeah|yep|ok|okay|will do|on it|of course|no problem|absolutely|"
    rf"{A}كيد|تمام|نعم|{A}يه|ماشي|طيب|حاضر|{A}وكي)\b",
    re.I,
)
VAGUE = re.compile(r"\b(?:it|that|this|them|those)\b|ها\b", re.I)
DECISION = re.compile(
    rf"\bwe(?:'ve| have)?\s+(?:decided|agreed)\b|\bdecision\b|\blet'?s go with\b|\bwe'?ll go with\b|"
    rf"\bagreed to\b|\bgoing with\b|قررنا|{A}تفقنا|تم {A}لاتفاق|{A}لقر{A}ر|رح نعتمد|منمشي",
    re.I,
)
RISK = re.compile(
    r"\b(?:risk|risky|concern|concerned|worried|blocker|blocked|delay(?:ed)?|issue|problem|confused|fail(?:ed|ing)?)\b|"
    rf"مشكل[ةه]|خطر|قلق{A}ن|قلق|ت{A}خير|ع{A}ئق|عطل",
    re.I,
)
OPEN_Q = re.compile(
    r"\bopen question\b|\btbd\b|\bnot sure\b|\bwe (?:still )?don'?t know\b|\bunclear\b|\bto be decided\b|"
    r"لسا ما عرفنا|مش و{A}ضح|مش {A}كيد|بعدين منشوف|سؤ{A}ل مفتوح|غير و{A}ضح".replace("{A}", A),
    re.I,
)


def _clean(text: str) -> str:
    return _HARAKAT.sub("", text).replace("’", "'").strip()


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_SPLIT.split(_clean(text)) if s.strip()]


def _mentions(sentence: str, names: list[str], exclude: str | None = None) -> str | None:
    n = normalize(sentence)
    for name in names:
        if name == exclude:
            continue
        if re.search(rf"(?<!\w){re.escape(normalize(name))}(?!\w)", n):
            return name
    return None


def _tidy(task: str, due_text: str | None, names: list[str]) -> str:
    t = task
    if due_text:
        t = re.sub(rf"\s*\b(?:by|on|before|until|no later than)?\s*{re.escape(due_text)}", "", t, flags=re.I)
        t = t.replace(due_text, "")
    t = re.sub(r"^(?:action item\s*:\s*)", "", t.strip(), flags=re.I)
    for name in names:  # trailing ", Karim?" vocative
        t = re.sub(rf"[,،]\s*{re.escape(name)}\s*[?؟.!]*$", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,،.;:!?؟")
    return t[:1].upper() + t[1:] if t else t


def _first(patterns: list[re.Pattern], s: str) -> re.Match | None:
    for p in patterns:
        if m := p.search(s):
            return m
    return None


def _named_assignment(s: str, names: list[str]) -> tuple[str, str] | None:
    for name in names:
        m = re.search(rf"(?<!\w){re.escape(name)}\s+(?:to|will|is going to|should|needs to)\s+(.+)", s, re.I)
        if m:
            return name, m.group(1)
    return None


def extract_actions(segments: list[Segment], today: date) -> list[ActionItem]:
    names = sorted({s.speaker for s in segments}, key=len, reverse=True)
    items: list[ActionItem] = []
    consumed: set[int] = set()

    for i, seg in enumerate(segments):
        if i in consumed:
            continue
        for s in sentences(seg.text):
            due, due_text = find_due(s, today)

            if m := _first(REQUEST, s):
                owner = _mentions(s, names, exclude=seg.speaker)
                task = s[m.end():]
                nxt = segments[i + 1] if i + 1 < len(segments) else None
                if nxt and nxt.speaker != seg.speaker and AFFIRMATIVE.search(_clean(nxt.text)) and owner in (None, nxt.speaker):
                    owner = nxt.speaker
                    consumed.add(i + 1)
                    r_due, r_due_text = find_due(nxt.text, today)
                    due, due_text = (due, due_text) if due else (r_due, r_due_text)
                    # the owner's own wording wins when it is specific ("I will send the spec tomorrow")
                    if rm := _first(SELF_COMMIT, _clean(nxt.text)):
                        own = _clean(nxt.text)[rm.end():]
                        if len(own.split()) > 4 and not VAGUE.search(own):
                            task, due_text = own, r_due_text or due_text
                if owner:
                    items.append(ActionItem(owner, _tidy(task, due_text, names), _iso(due), due_text, seg.timestamp))
                    continue

            if na := _named_assignment(s, names):
                owner, task = na
                items.append(ActionItem(owner, _tidy(task, due_text, names), _iso(due), due_text, seg.timestamp))
                continue

            if m := _first(SELF_COMMIT, s):
                task = s[m.end():]
                if len(task.split()) >= 2 and not (VAGUE.search(task) and len(task.split()) <= 4 and not due):
                    items.append(ActionItem(seg.speaker, _tidy(task, due_text, names), _iso(due), due_text, seg.timestamp))
                continue

            if (m := _first(TEAM, s)) and due:
                items.append(ActionItem("Team", _tidy(s[m.end():], due_text, names), _iso(due), due_text, seg.timestamp))

    return _dedupe(items)


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def _dedupe(items: list[ActionItem]) -> list[ActionItem]:
    seen: set[tuple[str, tuple[str, ...]]] = set()
    out = []
    for it in items:
        key = (it.owner, tuple(tokens(it.task)[:5]))
        if key not in seen:
            seen.add(key)
            out.append(it)
    return out


def extract_notes(segments: list[Segment], pattern: re.Pattern, min_words: int = 4) -> list[Note]:
    out = []
    for seg in segments:
        for s in sentences(seg.text):
            if len(s.split()) >= min_words and pattern.search(s):
                out.append(Note(s, seg.speaker, seg.timestamp))
    return out


def summarize(segments: list[Segment], n: int = 3) -> tuple[list[str], list[str]]:
    """Extractive summary (top-``n`` sentences by keyword weight) and topic keywords."""
    freq = Counter(t for seg in segments for t in tokens(seg.text))
    topics = [w for w, c in freq.most_common(8) if c >= 2][:6]
    scored = []
    for idx, seg in enumerate(segments):
        for s in sentences(seg.text):
            toks = tokens(s)
            # questions and requests read badly as summary lines; decisions read best
            if len(s.split()) < 6 or not toks or s.endswith(("?", "؟")) or _first(REQUEST, s) or AFFIRMATIVE.search(s):
                continue
            score = sum(freq[t] for t in toks) / math.sqrt(len(toks))
            if DECISION.search(s):
                score *= 1.5
            scored.append((score, idx, f"{seg.speaker}: {s}"))
    best = sorted(scored, key=lambda x: -x[0])[:n]
    return [s for _, _, s in sorted(best, key=lambda x: x[1])], topics


def build_minutes(segments: list[Segment], today: date, title: str = "Meeting minutes") -> Minutes:
    full = " ".join(s.text for s in segments)
    summary, topics = summarize(segments)
    return Minutes(
        title=title,
        date=today.isoformat(),
        language=detect_language(full),
        engine="offline",
        summary=summary,
        topics=topics,
        decisions=extract_notes(segments, DECISION),
        action_items=extract_actions(segments, today),
        risks=extract_notes(segments, RISK),
        open_questions=extract_notes(segments, OPEN_Q),
        attendees=speaker_time(segments),
        duration=round(max(s.end for s in segments) - min(s.start for s in segments), 1),
    )


__all__ = ["build_minutes", "extract_actions", "extract_notes", "summarize", "sentences", "fmt_ts"]
