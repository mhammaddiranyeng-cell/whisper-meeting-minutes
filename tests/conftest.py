import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meeting_minutes import transcript  # noqa: E402

MEETING_DAY = date(2026, 12, 1)  # a Tuesday


@pytest.fixture(autouse=True)
def _no_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture
def today():
    return MEETING_DAY


@pytest.fixture
def en_segments():
    return transcript.load(ROOT / "samples" / "weekly_sync_en.txt")


@pytest.fixture
def ar_segments():
    return transcript.load(ROOT / "samples" / "weekly_sync_ar.txt")
