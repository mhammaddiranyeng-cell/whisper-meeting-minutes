import json
import types

import pytest

from meeting_minutes import cli
from meeting_minutes.llm import MODEL, SCHEMA, make_minutes
from meeting_minutes.models import Minutes
from meeting_minutes.render import to_json, to_markdown

CLAUDE_JSON = {
    "summary": ["Pilot accuracy reviewed."],
    "topics": ["pilot"],
    "decisions": [{"text": "Keep the Pi 4", "speaker": "Mhammad", "timestamp": "00:01:31"}],
    "action_items": [
        {"owner": "Rana", "task": "Collect 300 shaded images", "due": "2026-12-04", "due_text": "by Friday", "timestamp": "00:00:44"}
    ],
    "risks": [],
    "open_questions": [],
}


class FakeClient:
    def __init__(self, payload=None, stop_reason="end_turn", exc=None):
        self.kwargs = None
        self.payload, self.stop_reason, self.exc = payload, stop_reason, exc
        self.messages = self

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.exc:
            raise self.exc
        block = types.SimpleNamespace(type="text", text=json.dumps(self.payload))
        return types.SimpleNamespace(content=[block], stop_reason=self.stop_reason)


def test_offline_when_no_key(en_segments, today):
    m = make_minutes(en_segments, today)
    assert m.engine == "offline" and not m.warnings


def test_claude_engine_parses_structured_output(en_segments, today):
    client = FakeClient(CLAUDE_JSON)
    m = make_minutes(en_segments, today, "Sync", client=client)
    assert m.engine == "claude"
    assert m.action_items[0].owner == "Rana" and m.action_items[0].due == "2026-12-04"
    assert client.kwargs["model"] == MODEL == "claude-opus-5-5"
    assert client.kwargs["output_config"]["format"] == {"type": "json_schema", "schema": SCHEMA}
    prompt = client.kwargs["messages"][0]["content"]
    assert "2026-12-01 (Tuesday)" in prompt and "[00:00:44] Rana:" in prompt


def test_arabic_output_language_in_system_prompt(ar_segments, today):
    client = FakeClient(CLAUDE_JSON)
    make_minutes(ar_segments, today, client=client)
    assert "in Arabic" in client.kwargs["system"]


@pytest.mark.parametrize(
    "client",
    [FakeClient(exc=ConnectionError("offline")), FakeClient(CLAUDE_JSON, stop_reason="refusal"), FakeClient({"summary": []})],
)
def test_claude_failures_fall_back_to_offline(client, en_segments, today):
    m = make_minutes(en_segments, today, engine="claude", client=client)
    assert m.engine == "offline"
    assert m.warnings and "offline rules" in m.warnings[0]
    assert len(m.action_items) == 4


def test_unknown_engine(en_segments, today):
    with pytest.raises(ValueError):
        make_minutes(en_segments, today, engine="gpt")


def test_schema_is_strict():
    assert SCHEMA["additionalProperties"] is False
    item = SCHEMA["properties"]["action_items"]["items"]
    assert set(item["required"]) == set(item["properties"])


def test_markdown_english(en_segments, today):
    md = to_markdown(make_minutes(en_segments, today, "Sync"))
    assert md.startswith("# Sync")
    assert "| 1 | Rana | Collect 300 more shaded images from the river bank | 2026-12-04 (by Friday) | 00:00:44 |" in md
    assert 'dir="rtl"' not in md


def test_markdown_arabic_is_rtl_with_arabic_headings(ar_segments, today):
    md = to_markdown(make_minutes(ar_segments, today))
    assert '<div dir="rtl">' in md and "## المهام" in md and "## القرارات" in md
    # an Arabic meeting can still be rendered with English headings
    assert "## Action items" in to_markdown(make_minutes(ar_segments, today), lang="en")


def test_markdown_escapes_pipes(today):
    from meeting_minutes.transcript import parse_text

    m = make_minutes(parse_text("[00:00:01] A: I'll split input|output files by Friday"), today)
    assert "input\\|output" in to_markdown(m)


def test_json_roundtrip(ar_segments, today):
    m = make_minutes(ar_segments, today)
    data = json.loads(to_json(m))
    assert "رنا" in to_json(m)  # not \u-escaped
    assert Minutes.from_dict(data) == m


def test_cli_writes_outputs(tmp_path, capsys):
    root = __import__("pathlib").Path(__file__).resolve().parents[1]
    md, js, tr = tmp_path / "m.md", tmp_path / "m.json", tmp_path / "t.json"
    rc = cli.main([str(root / "samples/weekly_sync_en.txt"), "--date", "2026-12-01", "--out", str(md),
                   "--json", str(js), "--save-transcript", str(tr), "--engine", "offline"])
    assert rc == 0
    assert "# Weekly Sync En" in md.read_text()
    assert len(json.loads(js.read_text())["action_items"]) == 4
    assert len(json.loads(tr.read_text())) == 14
    assert "4 action items" in capsys.readouterr().err


def test_cli_stdout_and_missing_file(tmp_path, capsys):
    root = __import__("pathlib").Path(__file__).resolve().parents[1]
    assert cli.main([str(root / "samples/weekly_sync_ar.txt"), "--date", "2026-12-01"]) == 0
    assert "## المهام" in capsys.readouterr().out
    assert cli.main([str(tmp_path / "nope.txt")]) == 2
