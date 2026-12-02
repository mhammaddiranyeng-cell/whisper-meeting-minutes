# whisper-meeting-minutes

[![CI](https://github.com/mhammaddiranyeng-cell/whisper-meeting-minutes/actions/workflows/ci.yml/badge.svg)](https://github.com/mhammaddiranyeng-cell/whisper-meeting-minutes/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

**Turn a meeting recording into minutes people can act on: decisions, owners, real due dates, risks and open questions. Works for English, Arabic and the code-switched mix that most Lebanese and Gulf engineering teams actually speak.**

```
audio.m4a ──▶ faster-whisper ──▶ transcript ──▶ Claude (structured JSON)  ──▶ minutes.md + minutes.json
                 (local, CPU)        │           └─ or offline rules engine
                                     └─ or bring your own .txt / .json transcript
```

## The problem

Most meeting-notes tools are built for English, and they handle *"رح ابعتها بكرا مع الـ checklist"* badly. In a typical engineering sync in Beirut or Dubai:

- people switch between Levantine Arabic, MSA and English technical terms mid-sentence;
- tasks are assigned as questions (*"Karim, can you…?"*) and accepted in the **next** utterance (*"Sure, by Wednesday"*), so the owner and the deadline sit in two different lines;
- deadlines are relative (*by Friday*, *بكرا*, *الأسبوع الجاي*) and only mean something against the meeting date.

This project handles those cases. It also runs **fully offline**: no API key, no GPU and no upload of a confidential meeting are needed.

## How it works

```mermaid
flowchart LR
    A[Audio<br/>wav/mp3/m4a] -->|faster-whisper<br/>int8 on CPU| T
    F[.txt / .json<br/>transcript] --> T[Segments<br/>time · speaker · text]
    T --> D{ANTHROPIC_API_KEY?}
    D -->|yes| C[Claude claude-opus-5-5<br/>JSON-schema structured output]
    D -->|no| R[Rule engine<br/>EN + AR patterns]
    C -->|error / refusal| R
    C --> M[Minutes]
    R --> M
    M --> MD[Markdown<br/>RTL for Arabic]
    M --> JS[JSON]
```

| Stage | What it does |
|---|---|
| `transcript.py` | Loads `[HH:MM:SS] Speaker: text` files, JSON segments, or transcribes audio with **faster-whisper** (CPU, int8, VAD filter, Arabic/English auto-detect). |
| `lang.py` | Arabic-aware normalisation (harakat, tatweel, alef variants, ة/ى, Arabic-Indic digits), language detection (`en` / `ar` / `mixed`), stop-word tokenisation. |
| `dates.py` | Resolves *by Friday, tomorrow, next week, end of month, in 3 days, 10 December, 2026-12-15* and *يوم الجمعة، الأربعاء، بكرا، الأسبوع الجاي* to ISO dates relative to the meeting day. |
| `extract.py` | Offline engine: self-commitments (*I'll… / رح… / بخلصها*), **request → affirmative reply** pairing (*can you…? → sure* / *فيك…؟ → أكيد*), named assignments (*Karim to…*), team obligations with a deadline, and decisions, risks and open questions by keyword family. Extractive summary and topic keywords. |
| `llm.py` | Claude engine: one call with `output_config.format` JSON schema, so the response always parses into the data model. Any failure (no key, network, refusal, truncation) falls back to the rule engine and is reported in `warnings`. |
| `render.py` | Markdown with English or Arabic headings (RTL block for Arabic), JSON with `ensure_ascii=False`. |

## Example output

Input: [`samples/weekly_sync_en.txt`](samples/weekly_sync_en.txt), a 3-minute RiverExtract deployment sync. Offline engine, no API key:

```bash
python -m meeting_minutes samples/weekly_sync_en.txt --date 2026-12-01 --engine offline
```

| # | Owner | Task | Due | Said at |
|---|---|---|---|---|
| 1 | Rana | Collect 300 more shaded images from the river bank | 2026-12-04 (by Friday) | 00:00:44 |
| 2 | Karim | Add a debounce timer to the float switch rung before the site visit | 2026-12-02 (by Wednesday) | 00:01:12 |
| 3 | Mhammad | Send the solar spec and the site checklist | 2026-12-02 (tomorrow) | 00:01:47 |
| 4 | Karim | Update the wiring diagram in the report | 2026-12-10 (10 December) | 00:02:35 |

Row 2 is the hard case. Mhammad asks *"Karim, can you add a debounce timer…?"* and Karim answers *"Sure, I will do it by Wednesday."* The engine keeps the task from the request, takes the owner and deadline from the reply, and does not create a second, useless *"do it"* item. In row 3 the person who accepted gave more specific wording, so the engine uses their words instead.

The same meeting in Levantine Arabic ([`samples/weekly_sync_ar.txt`](samples/weekly_sync_ar.txt)) gives the same three owners and dates, with Arabic headings:

```
## المهام
| 1 | رنا  | جمع 300 صورة جديدة من ضفة النهر               | 2026-12-04 (يوم الجمعة)   |
| 2 | كريم | تزيد timer لل float switch قبل زيارة الموقع   | 2026-12-02 (يوم الأربعاء) |
| 3 | محمد | تبعت مواصفات الطاقة الشمسية لمهندس البلدية     | 2026-12-02 (بكرا)         |
```

Full outputs: [`docs/sample_minutes_en.md`](docs/sample_minutes_en.md), [`docs/sample_minutes_ar.md`](docs/sample_minutes_ar.md), [`docs/sample_minutes_en.json`](docs/sample_minutes_en.json).

## Quick start

```bash
git clone https://github.com/mhammaddiranyeng-cell/whisper-meeting-minutes
cd whisper-meeting-minutes
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# offline, from a transcript
python -m meeting_minutes samples/weekly_sync_ar.txt --date 2026-12-01 --out minutes.md --json minutes.json

# with Claude (falls back to offline automatically if anything goes wrong)
export ANTHROPIC_API_KEY=sk-ant-...
python -m meeting_minutes samples/weekly_sync_en.txt --engine claude

# from audio (local speech-to-text)
pip install -r requirements-audio.txt
python -m meeting_minutes standup.m4a --whisper-model small --save-transcript standup.json
```

| Option | Meaning |
|---|---|
| `--engine auto\|offline\|claude` | `auto` uses Claude only when `ANTHROPIC_API_KEY` is set |
| `--lang en\|ar` | language of the minutes (default: follow the meeting); also passed to Whisper |
| `--date YYYY-MM-DD` | meeting date used to resolve relative deadlines (default: today) |
| `--out`, `--json` | Markdown / JSON output paths (Markdown goes to stdout otherwise) |
| `--save-transcript` | keep the Whisper transcript as editable JSON segments |

As a library:

```python
from datetime import date
from meeting_minutes import load_transcript, make_minutes, to_markdown

segments = load_transcript("samples/weekly_sync_en.txt")
minutes = make_minutes(segments, date(2026, 12, 1), "Pilot sync")
print([(a.owner, a.task, a.due) for a in minutes.action_items])
```

## Design notes

- **Transcripts stay local.** Whisper runs on CPU with int8 weights, so the small models run on a laptop or a Raspberry Pi. With `--engine offline`, nothing leaves the machine.
- **Structured outputs, not regex over an LLM reply.** The Claude call sends a strict JSON schema (`additionalProperties: false`, every field required), and the result maps 1:1 onto the dataclasses.
- **Graceful degradation.** The Claude path never crashes an unattended pipeline. A refusal, a `max_tokens` cut-off, a network error or a schema mismatch all fall back to the rule engine, and the minutes record why.
- **Precision over recall offline.** The rule engine only emits an action item when it can name an owner. A request nobody accepts, or *"I'll do it"* with no date, is dropped rather than guessed.
- **Diarisation is out of scope.** Whisper does not label speakers, so audio segments come out as `Speaker`. Add speaker labels to the saved JSON transcript (or use a diariser such as pyannote) and re-run for per-person owners.

## Tests

```bash
pytest -q   # 55 tests, ~0.5 s, no network, no API key, no audio model
```

The tests cover transcript parsing, faster-whisper integration (with a fake model), Arabic normalisation, 13 English and Arabic deadline phrasings, request/reply ownership, first-person-plural false positives (*رح نحكي*), the Claude engine with a fake client (schema, prompt, refusal and failure fallbacks), Markdown/RTL rendering, JSON round-trip and the CLI.

## Tech

Python 3.12 · faster-whisper (CTranslate2) · Anthropic Python SDK (`claude-opus-5-5`, structured outputs) · Arabic NLP (normalisation, dialect patterns) · pytest · GitHub Actions

## Related

- [bilingual-rag-assistant](https://github.com/mhammaddiranyeng-cell/bilingual-rag-assistant): Arabic/English document Q&A with the same normalisation approach
- [RiverExtract](https://github.com/mhammaddiranyeng-cell/RiverExtract): the project discussed in the sample meeting

## License

MIT © Mhammad Ali Dirany
