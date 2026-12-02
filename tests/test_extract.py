from datetime import date

from meeting_minutes.extract import build_minutes, extract_actions, sentences
from meeting_minutes.transcript import parse_text


def _by_owner(items):
    return {(a.owner, a.due) for a in items}


def test_english_action_items(en_segments, today):
    items = extract_actions(en_segments, today)
    assert _by_owner(items) == {
        ("Rana", "2026-12-04"),     # self-commitment, "by Friday"
        ("Karim", "2026-12-02"),    # request accepted, due taken from the reply
        ("Mhammad", "2026-12-02"),  # request accepted with his own wording, "tomorrow"
        ("Karim", "2026-12-10"),    # "Action item: Karim to ... by 10 December"
    }
    tasks = {a.task for a in items}
    assert "Collect 300 more shaded images from the river bank" in tasks
    assert "Add a debounce timer to the float switch rung before the site visit" in tasks
    assert "Send the solar spec and the site checklist" in tasks
    assert "Update the wiring diagram in the report" in tasks


def test_arabic_action_items(ar_segments, today):
    items = extract_actions(ar_segments, today)
    assert _by_owner(items) == {("رنا", "2026-12-04"), ("كريم", "2026-12-02"), ("محمد", "2026-12-02")}
    karim = next(a for a in items if a.owner == "كريم")
    assert "float switch" in karim.task


def test_reply_does_not_duplicate_request(en_segments, today):
    karim = [a for a in extract_actions(en_segments, today) if a.owner == "Karim"]
    assert len(karim) == 2  # the debounce timer + the wiring diagram, not "do it"


def test_first_person_plural_is_not_a_commitment(today):
    segs = parse_text("[00:00:01] A: اليوم رح نحكي عن المشروع\n[00:00:05] B: البلدية رح تقيمنا الأسبوع الجاي")
    assert extract_actions(segs, today) == []


def test_unanswered_request_without_name_is_skipped(today):
    segs = parse_text("[00:00:01] A: Could you check the logs?\n[00:00:05] B: Hmm, the logs are big.")
    assert extract_actions(segs, today) == []


def test_request_naming_owner_without_reply(today):
    segs = parse_text("[00:00:01] A: Bo, could you check the PLC logs by Thursday?\n[00:00:05] Bo: Hmm")
    (item,) = extract_actions(segs, today)
    assert (item.owner, item.task, item.due) == ("Bo", "Check the PLC logs", "2026-12-03")


def test_team_obligation_needs_a_date(today):
    segs = parse_text("[00:00:01] A: We need to renew the SIM cards by end of month. We should relax more.")
    (item,) = extract_actions(segs, today)
    assert item.owner == "Team" and item.due == "2026-12-31"


def test_vague_self_commit_without_date_is_ignored(today):
    segs = parse_text("[00:00:01] A: I'll do it.")
    assert extract_actions(segs, today) == []


def test_minutes_sections(en_segments, today):
    m = build_minutes(en_segments, today, "Sync")
    assert m.language == "en" and m.engine == "offline"
    assert len(m.decisions) == 2
    assert any("risk" in r.text for r in m.risks)
    assert len(m.open_questions) == 1 and m.open_questions[0].speaker == "Karim"
    assert len(m.summary) == 3 and not any(s.endswith("?") for s in m.summary)
    assert "pilot" in m.topics
    assert set(m.attendees) == {"Mhammad", "Rana", "Karim"}


def test_arabic_minutes_sections(ar_segments, today):
    m = build_minutes(ar_segments, today)
    assert m.language == "ar"
    assert len(m.decisions) == 2
    assert len(m.risks) == 3
    assert len(m.open_questions) == 1


def test_sentences_split_both_scripts():
    assert sentences("تمام. محمد، فيك تبعت؟ أكيد") == ["تمام.", "محمد، فيك تبعت؟", "أكيد"]
