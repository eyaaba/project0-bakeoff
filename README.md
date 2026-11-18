# Project 0 — Bake-Off

CS496 AI Engineering  
Mediterranean Institute of Technology  
Fall 2026

## Overview

This project compares three language-model deployment approaches on a deterministic unit-conversion task:

| Role | Model | Access |
|---|---|---|
| Top API model | `openai/gpt-oss-120b` | Groq API |
| Cheap API model | `gemini-3.6-flash` | Google Gemini API |
| Open-weights, self-hosted | `llama3:latest` (Llama 3 8B, Q4_0) | Ollama, CPU only |

The benchmark measures accuracy (with parse errors, refusals and timeouts reported separately), p50 / p95 latency, token usage, local generation speed, cost per 1,000 requests, cost at 100x traffic, and the break-even volume between API and self-hosted.

## Task

Each model solves a unit-conversion word problem and must return exactly:

```text
VALUE|UNIT
```

Example item:

```json
{"id": 15, "question": "Convert 0.075 kilograms to milligrams (mg).", "expected_value": 75000, "expected_unit": "mg"}
```

An answer is correct when it parses as `VALUE|UNIT`, the value is within 0.01 of the expected value, and the unit matches exactly. See [data/LABELING.md](data/LABELING.md).

- Dev set: IDs 1-10 (used while building the harness)
- Test set: IDs 11-60 (50 items, used for all results below)

## Settings (identical for all models)

- Same system prompt and user prompt ([src/prompt.py](src/prompt.py))
- Temperature 0
- Output-token limit 256
- Request timeout 60 s
- Same parser and scorer ([src/score.py](src/score.py))
- Same 50 test items, in the same order, called one after the other

## Setup

Requires Python 3.12 and [Ollama](https://ollama.com).

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
ollama pull llama3
```

Set the API keys as environment variables (never commit them):

```powershell
$env:GROQ_API_KEY = "..."
$env:GEMINI_API_KEY = "..."
```

## Run

Everything (three models, then summary and cost):

```bash
python src/run_all.py
```

Or step by step:

```bash
python src/run.py --provider ollama
python src/run.py --provider groq
python src/run.py --provider gemini
python src/score.py
python src/cost.py
```

Run all commands from the repository root.

- `run.py` writes one row per item to `results/per_item.csv`.
- `score.py` builds `results/summary.csv` from that file and prints 3 wrong answers per model.
- `cost.py` writes `results/cost.csv`.

The Gemini free tier has a small daily quota. The Gemini run saves progress to `results/gemini_checkpoint.csv`; if it stops on the quota, run the same command again later and it resumes. Quota errors are not counted as model answers.

Add `--dev` to run on the 10 dev items instead of the test set.

## Tests

The parser and scorer have unit tests (standard library only):

```bash
python -m unittest discover tests
```

## Results

Test set, n = 50. Hardware for the local model: [results/hardware.md](results/hardware.md).

| Model | Correct | Parse errors | Timeouts | Refusals | p50 latency | p95 latency | Cost / 1k requests |
|---|---|---|---|---|---|---|---|
| `openai/gpt-oss-120b` | 50/50 | 0 | 0 | 0 | 1395 ms | 3481 ms | $0.056 |
| `gemini-3.6-flash` | 47/50 | 0 | 0 | 0 | 2407 ms | 6951 ms | $0.086 |
| `llama3:latest` | 16/50 | 1 | 0 | 0 | 4506 ms | 7445 ms | $0.65 (at 1,000 req/day) |

Local generation speed: 5.3 tokens/s on CPU. Break-even with GPT-OSS: about 347,000 requests/month; at 100x traffic, self-hosting would need 6 laptops.

Gemini's three wrong answers are temperature items where the value is right but the unit is not the requested symbol (`20|deg C`, `-10|degC`, `77|°F`). Because of the free-tier quota (20 requests per day per project), the Gemini run was split into two sessions on different days (items 11-30, then items 31-60).

This table is copied from `results/summary.csv` and `results/cost.csv`. API costs use the paid list prices per million tokens (input / output): GPT-OSS 120B on Groq $0.15 / $0.60, Gemini 3.6 Flash $0.75 / $3.75. Run dates for each model are in `results/hardware.md`.

## Repository layout

```text
data/items.jsonl        60 items (dev 1-10, test 11-60)
data/LABELING.md        how labels were made and checked
src/prompt.py           the prompt
src/run.py              calls the models
src/score.py            parser, scorer, summary
src/cost.py             cost model
tests/test_score.py     unit tests for the parser and scorer
results/                per_item.csv, summary.csv, cost.csv, hardware.md
report.pdf              2-page report (built from report.tex; report.md is the same text in Markdown)
postmortem.md           what went wrong and what we learned
```

## Contributions

- **Eya Ben Ammar:** benchmark harness (`run.py`), Groq and Gemini API integration, resumable Gemini runner.
- **Mohamed Ben Hadjsalah:** dataset (`data/items.jsonl`), labelling guide, label verification (with Khalil).
- **Khalil Ben Ammar:** local model setup (Ollama, hardware note), cost model (`cost.py`), label verification (with Mohamed).
- **Yosr Maalej:** scoring and evaluation fixes (equal settings, timeouts), final Gemini run, report, postmortem and README.
