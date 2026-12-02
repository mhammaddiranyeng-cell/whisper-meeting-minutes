"""Find due-date phrases in English or Arabic and resolve them against the meeting date."""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from .lang import normalize

_WEEKDAYS_EN = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
# normalised Arabic weekday names (Monday=0)
_WEEKDAYS_AR = ["اثنين", "ثلاثاء", "اربعاء", "خميس", "جمعه", "سبت", "احد"]
_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
_MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})

_EN_WEEKDAY = re.compile(r"\b(?:by|on|before|until|this|next)?\s*(" + "|".join(_WEEKDAYS_EN) + r")\b")
_AR_WEEKDAY = re.compile(r"\b(?:يوم\s+)?(?:ال)?(" + "|".join(_WEEKDAYS_AR) + r")\b")
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DAY_MONTH = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\b")
_MONTH_DAY = re.compile(r"\b(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\s+(\d{1,2})(?:st|nd|rd|th)?\b")
_IN_DAYS = re.compile(r"\bin\s+(\d{1,2})\s+days?\b")


def _next_weekday(today: date, weekday: int) -> date:
    """Next occurrence strictly after ``today`` ("by Friday" said on a Friday means next week)."""
    ahead = (weekday - today.weekday()) % 7 or 7
    return today + timedelta(days=ahead)


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _upcoming(today: date, month: int, day: int) -> date | None:
    d = _safe_date(today.year, month, day)
    if d and d < today - timedelta(days=30):  # "5 January" said in December -> next year
        d = _safe_date(today.year + 1, month, day)
    return d


def find_due(text: str, today: date) -> tuple[date | None, str | None]:
    """Return ``(resolved_date, matched_phrase)`` or ``(None, None)``."""
    raw = text
    t = normalize(text)

    if m := _ISO.search(t):
        return _safe_date(*map(int, m.groups())), m.group(0)
    if m := _DAY_MONTH.search(t):
        return _upcoming(today, _MONTHS[m.group(2)], int(m.group(1))), _orig(raw, m)
    if m := _MONTH_DAY.search(t):
        return _upcoming(today, _MONTHS[m.group(1)], int(m.group(2))), _orig(raw, m)
    if m := _IN_DAYS.search(t):
        return today + timedelta(days=int(m.group(1))), _orig(raw, m)
    if m := (re.search(r"\btomorrow\b", t) or re.search(r"(?<!\w)(بكرا|بكره|بكرة|غدا)(?!\w)", t)):
        return today + timedelta(days=1), _orig(raw, m)
    if re.search(r"\b(today|tonight|end of (the )?day|eod)\b", t) or "اليوم" in t and "خلص" in t:
        return today, "today"
    if re.search(r"\bend of (the )?week\b", t):
        return today + timedelta(days=(4 - today.weekday()) % 7), "end of week"
    if re.search(r"\bend of (the )?month\b", t):
        last = calendar.monthrange(today.year, today.month)[1]
        return today.replace(day=last), "end of month"
    if re.search(r"\bnext week\b", t) or re.search(r"(الاسبوع|الجمعه)\s+(الجاي|القادم|المقبل)", t):
        return _next_weekday(today, 0), "next week"
    if m := _EN_WEEKDAY.search(t):
        return _next_weekday(today, _WEEKDAYS_EN.index(m.group(1))), _orig(raw, m).strip()
    if m := _AR_WEEKDAY.search(t):
        return _next_weekday(today, _WEEKDAYS_AR.index(m.group(1))), _orig(raw, m).strip()
    return None, None


def _orig(raw: str, m: re.Match) -> str:
    """Best-effort original-casing slice for a match found in normalised text."""
    # normalisation keeps length for Latin text; for Arabic it may shorten, so fall back.
    piece = raw[m.start(): m.end()]
    return piece if normalize(piece) == m.group(0) else m.group(0)
