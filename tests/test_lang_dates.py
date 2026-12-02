from datetime import date

import pytest

from meeting_minutes.dates import find_due
from meeting_minutes.lang import detect_language, normalize, tokens

TUE = date(2026, 12, 1)


@pytest.mark.parametrize(
    "text,lang",
    [
        ("Let's ship the pilot", "en"),
        ("رح نحكي عن تجربة شتورة اليوم", "ar"),
        ("قررنا نضل على Raspberry Pi 4 بالتجربة", "ar"),
        ("the PLC و الـ conveyor تمام", "mixed"),
    ],
)
def test_detect_language(text, lang):
    assert detect_language(text) == lang


def test_normalize_arabic():
    assert normalize("أَكيـــد") == "اكيد"
    assert normalize("الجمعة") == "الجمعه"
    assert normalize("٣٠٠") == "300"


def test_tokens_drop_stopwords_and_prefix():
    assert tokens("على البلدية") == ["بلديه"]
    assert "the" not in tokens("The float switch")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("I'll do it by Friday", date(2026, 12, 4)),
        ("by Tuesday", date(2026, 12, 8)),  # same weekday -> next week
        ("send it tomorrow", date(2026, 12, 2)),
        ("before next week", date(2026, 12, 7)),
        ("by end of month", date(2026, 12, 31)),
        ("in 3 days", date(2026, 12, 4)),
        ("by 10 December", date(2026, 12, 10)),
        ("on January 5th", date(2027, 1, 5)),
        ("due 2026-12-15", date(2026, 12, 15)),
        ("رح جمّع الصور يوم الجمعة", date(2026, 12, 4)),
        ("بخلصها الأربعاء", date(2026, 12, 2)),
        ("رح ابعتها بكرا", date(2026, 12, 2)),
        ("منلتقي الأسبوع الجاي", date(2026, 12, 7)),
    ],
)
def test_find_due(text, expected):
    assert find_due(text, TUE)[0] == expected


def test_find_due_none_and_no_false_positive():
    assert find_due("we have 300 images and a 4G fallback", TUE) == (None, None)
    assert find_due("واحد اثنين", TUE)[0] == date(2026, 12, 7)  # "اثنين" is Monday, "واحد" is not Sunday


def test_due_phrase_is_reported():
    assert find_due("by Friday", TUE)[1] == "by Friday"
    assert find_due("رح ابعتها بكرا", TUE)[1] == "بكرا"
