import json
import sys
import types

import pytest

from meeting_minutes import transcript
from meeting_minutes.models import Segment


def test_parse_text_basic_and_continuation():
    segs = transcript.parse_text("# comment\n[00:00:05] Ana: hello there\nstill Ana\n[01:02] Bo: hi")
    assert [s.speaker for s in segs] == ["Ana", "Bo"]
    assert segs[0].text == "hello there still Ana"
    assert segs[1].start == 62.0
    assert segs[0].end == 62.0  # ends where the next utterance starts


def test_parse_text_keeps_colons_in_text():
    segs = transcript.parse_text("[00:00:01] Rana: Action item: Karim to update the diagram")
    assert segs[0].speaker == "Rana"
    assert segs[0].text.startswith("Action item:")


def test_parse_text_arabic_speaker():
    segs = transcript.parse_text("[00:00:03] محمد: صباح الخير")
    assert segs[0].speaker == "محمد"


def test_parse_text_errors():
    with pytest.raises(transcript.TranscriptError):
        transcript.parse_text("no timestamp here")
    with pytest.raises(transcript.TranscriptError):
        transcript.parse_text("# only a comment\n")


def test_json_roundtrip(tmp_path):
    segs = [Segment(0.0, 2.5, "A", "one"), Segment(2.5, 4.0, "B", "two")]
    p = tmp_path / "t.json"
    p.write_text(json.dumps([s.__dict__ for s in segs]))
    assert transcript.load(p) == segs
    with pytest.raises(transcript.TranscriptError):
        transcript.parse_json([{"start": 1}])


def test_samples_load(en_segments, ar_segments):
    assert len(en_segments) == 14 and len(ar_segments) == 13
    assert transcript.speaker_time(en_segments)["Mhammad"] > 0


def test_to_text_roundtrip(en_segments):
    again = transcript.parse_text(transcript.to_text(en_segments))
    assert [s.text for s in again] == [s.text for s in en_segments]


def test_audio_without_faster_whisper(tmp_path, monkeypatch):
    audio = tmp_path / "m.wav"
    audio.write_bytes(b"RIFF")
    monkeypatch.setitem(sys.modules, "faster_whisper", None)  # import fails
    with pytest.raises(RuntimeError, match="faster-whisper"):
        transcript.load(audio)


def test_audio_with_fake_faster_whisper(tmp_path, monkeypatch):
    calls = {}

    class FakeModel:
        def __init__(self, size, device, compute_type):
            calls["init"] = (size, device, compute_type)

        def transcribe(self, path, language=None, vad_filter=True):
            calls["language"] = language
            seg = types.SimpleNamespace
            return iter([seg(start=0.0, end=1.5, text=" hello "), seg(start=1.5, end=2.0, text="  ")]), None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeModel))
    audio = tmp_path / "m.mp3"
    audio.write_bytes(b"ID3")
    segs = transcript.load(audio, model_size="tiny", language="ar")
    assert segs == [Segment(0.0, 1.5, "Speaker", "hello")]
    assert calls == {"init": ("tiny", "cpu", "int8"), "language": "ar"}
