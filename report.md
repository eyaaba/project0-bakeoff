---
title: "Project 0 — Bake-Off: Unit-Conversion Word Problems"
subtitle: "CS496 AI Engineering · Mediterranean Institute of Technology · Fall 2026"
author: "Yosr Maalej, Eya Ben Ammar, Mohamed Ben Hadjsalah, Khalil Ben Ammar"
geometry: margin=1.8cm
fontsize: 10pt
---

## 1. The task

Each model receives a unit-conversion word problem and must answer in the exact format `VALUE|UNIT`. The task has one correct answer, is scored by code, needs one model call per item, and uses short inputs (about 80–100 tokens).

Example item (test set, ID 15):

- **Question:** Convert 0.075 kilograms to milligrams (mg).
- **Expected answer:** `75000|mg`

An answer is correct when it parses as `VALUE|UNIT`, the value is within ±0.01 of the label, and the unit matches exactly. A parse error, refusal or timeout counts as wrong and is reported in its own column.

## 2. The data

We wrote 60 items by hand covering length, mass, volume, time, temperature, speed, area, and multi-step problems (for example "180 km in 2 h 30 min, speed in km/h"). Every question names the required unit symbol, so the label is unambiguous.

Labels were computed from standard conversion factors (1 km = 1000 m, °F = °C × 9/5 + 32, km/h ÷ 3.6 = m/s, …). Two team members checked every label independently (quantity, target unit, formula, arithmetic, unit symbol); disagreements were resolved before the test run.

**Split:** IDs 1–10 are the dev set, used while building the prompt and parser. IDs 11–60 are the 50-item test set, never used for tuning. All results below are on the test set.

## 3. Setup

| Role | Model | Access | Run date |
|---|---|---|---|
| Top API model | `openai/gpt-oss-120b` | Groq API | 2026-09-22 |
| Cheap API model | `gemini-3.6-flash` | Gemini API | from 2026-09-30 |
| Self-hosted, open weights | `llama3:latest` (Llama 3 8B, Q4_0) | Ollama 0.4.0 | 2026-09-22 |

**Why GPT-OSS as the top model:** our team only had free API access. GPT-OSS 120B was the strongest model available to us for free, and we ran the cheap Gemini model on its free tier. We note that GPT-OSS is itself an open-weights model served by Groq, not a provider's flagship.

**Same settings for all three:** identical system and user prompt, temperature 0, output-token limit 256, 60 s timeout, same parser and scorer, same 50 items in the same order, called one after the other. GPT-OSS uses low reasoning effort; Gemini uses minimal thinking. (Llama was run when the limit was 32; its longest answer was 7 tokens, so the limit never bound and the result is the same.)

**Prompt (system):** "You solve unit-conversion problems. Return only the final answer in exactly this format: VALUE|UNIT. Rules: VALUE must be a number. UNIT must be the requested unit. Do not include explanations. Do not include any other text." **User:** "Problem: {question} Answer:"

**Local hardware:** 11th Gen Intel Core i7 laptop, CPU only (no GPU), Windows, about 1000 TND. The model was kept loaded between calls; the first timed call (3.6 s) was in line with the others, so no cold start was measured.

## 4. Results

Test set, n = 50. Latency is from sending the request to receiving the full answer.

| Model | Correct | Parse err. | Timeouts | Refusals | p50 (ms) | p95 (ms) | Tokens/s | Cost / 1k req. |
|---|---|---|---|---|---|---|---|---|
| gpt-oss-120b | 50/50 | 0 | 0 | 0 | 1395 | 3481 | — | $0.056 |
| gemini-3.6-flash | 47/50 † | 0 | 0 | 0 | 2407 | 6951 | — | $0.086 |
| llama3 8B (local) | 16/50 | 1 | 0 | 0 | 4506 | 7445 | 5.3 | $0.65* |

\*At today's traffic (1,000 requests/day), including our time; $0.024 if the laptop were busy full time.
†Gemini's free tier allows 20 requests per day per project, so its run was split into two sessions on different days (items 11–30, then items 31–60), with three free-tier keys. Requests refused by the quota were sent again later and are not counted as answers. Its latency was therefore measured on two different days.

**Three wrong answers per model** (from `python src/score.py`):

- **gpt-oss-120b:** no wrong answers on the test set.
- **gemini-3.6-flash:** item 37, 68 °F → °C: expected `20|C`, got `20|deg C`. Item 38, 14 °F → °C: expected `-10|C`, got `-10|degC`. Item 39, 25 °C → °F: expected `77|F`, got `77|°F`. These are its only three errors: the value is right each time, but the unit is not the requested symbol, so by our exact-unit rule they are wrong.
- **llama3 8B:** item 15, 0.075 kg → mg: expected `75000|mg`, got `7.5|mg`. Item 16, 12500 g → kg: expected `12.5|kg`, got `125|kg`. Item 20, 2.75 kg − 750 g: expected `2|kg`, got `1.875|kg`. Most errors are wrong powers of ten or wrong multi-step arithmetic; the format was almost always right (1 parse error).

## 5. Our choice

We would choose **GPT-OSS 120B on Groq**. It answered all 50 items correctly with no format errors, its p95 latency of about 3.5 s is acceptable for this task, and it costs about **$0.06** per 1,000 requests. The local Llama 3 8B runs on hardware we already own, but it got only **16/50** right, which makes it unusable for a task where a wrong number is a wrong answer. Gemini Flash got **47/50**: it made no arithmetic error, but on three temperature items it did not write the unit as asked. It was also slower (p50 2.4 s against 1.4 s, p95 7.0 s against 3.5 s) and about 53% more expensive per request ($0.086 against $0.056 per 1k), and its free-tier quota of 20 requests per day made it unusable at any real volume without paying.

We would change our choice (1) if our traffic went above the break-even volume *and* a local model reached acceptable accuracy (a stronger open model such as Qwen, or a GPU); (2) if the data could not leave our machines, for privacy or legal reasons; (3) if Groq raised prices or its latency got worse; or (4) if a prompt change fixed Gemini Flash's unit-format errors (not tested) and its latency or price dropped below GPT-OSS's.

## 6. Cost at 100× traffic and break-even

API cost = real token counts from the `usage` field × paid list price (the runs used free tiers). List prices per million tokens, input / output, checked on the providers' pricing pages: GPT-OSS 120B on Groq $0.15 / $0.60; Gemini 3.6 Flash $0.75 / $3.75 (announced to double on 2027-01-01). Local cost = laptop amortized over 36 months + electricity (45 W assumed) + 2 h/month of our time at 10 TND/h, converted at 1 TND = 0.34 USD. Baseline traffic is 1,000 requests/day; 100× is 100,000 requests/day. Full numbers: `results/cost.csv`.

| Model | Cost / 1k req. | Monthly, today | Monthly, 100× | Notes |
|---|---|---|---|---|
| gpt-oss-120b | $0.056 | $1.69 | $169 | Break-even vs local: ~347,000 req/month (~11,600/day) |
| gemini-3.6-flash | $0.086 | $2.58 | $258 | Break-even vs local: ~227,000 req/month (~7,600/day) |
| llama3 8B (local) | $0.65 | $19.55 | $83 | 1 laptop today, 6 laptops at 100× |

**Reading:** one laptop serves about 740 requests/hour (sequential, measured). At today's traffic the API is about ten times cheaper, because the laptop's fixed monthly cost is spread over few requests. Past the break-even volume (about 12× today's traffic for GPT-OSS), self-hosting is cheaper *on cost alone*: at 100× traffic, 6 laptops cost about $83/month against $169 for GPT-OSS. But Llama gets 16/50 right against 50/50, so the cheaper option is not the better one here.
