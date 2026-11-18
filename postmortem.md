# Project 0 Bake-Off — Postmortem

We compared Llama 3 8B (local, Ollama), Gemini 3.6 Flash (Gemini API) and GPT-OSS 120B (Groq API) on 50 unit-conversion word problems, scored automatically from one CSV row per request.

## What Went Wrong

### 1. Unit formatting caused false failures

In early tests, models wrote `milliliters` instead of `mL`. We changed every question to name the required unit symbol. The parser stayed strict.

### 2. Local cold start

The first Ollama request was much slower because the model had to load. We added one unrecorded warm-up request and `keep_alive`.

### 3. Llama: right format, wrong maths

Llama almost always followed `VALUE|UNIT` but got 16/50: `0.075 kg -> mg` gave `7.5|mg` (expected `75000|mg`), `12500 g -> kg` gave `125|kg`. Format compliance says nothing about correctness.

### 4. GPT-OSS returned empty answers

GPT-OSS reasons before answering. With a 32-token limit, the reasoning used the whole budget and the visible answer was empty. We set low reasoning effort and a 256-token limit; it then scored 50/50.

### 5. The output-token limit was not the same for all models

That fix first gave 256 tokens to GPT-OSS only, while the others kept 32, which the brief does not allow. All three now use 256. Llama was not rerun: its longest answer is 7 tokens, so at temperature 0 the old limit never cut an answer.

### 6. Gemini free-tier quota

The first Gemini run was mostly HTTP 429 errors. We added pacing and a retry, then found a second limit: 20 requests per day. It is counted per Google project, not per key, so a second key from an already-used project gave us one request. We wrote a resumable runner and needed two sessions on different days and three keys to get all 50 answers.

Our first report therefore showed Gemini on 20 items only, and not a fair 20: the test set is ordered by topic, so those were the length, mass and volume items. The harder temperature, speed and area items came later (Llama: 11/20 on items 11-30, 5/30 on items 31-60). Gemini's latency was also measured on two different days. A paid key would have cost less than one cent.

### 7. Gemini lost points on unit spelling

Gemini's three errors have the right value but the wrong unit spelling: `20|deg C`, `-10|degC`, `77|°F` instead of `C` and `F`. We kept the exact-unit rule and counted them wrong: changing the scorer after seeing the answers would be tuning on the test set.

### 8. Dev and test data were mixed at first

The first questions were used while debugging the prompt and parser. We reserved IDs 1-10 as the dev set and kept IDs 11-60 as the untouched test set.

### 9. The cost model hid quota errors

The first cost script divided Gemini's token cost by all 50 rows, including 43 quota errors with zero tokens, which made Gemini look about seven times cheaper. Costs now use only requests that returned an answer.

## Lessons Learned

- The evaluation harness can change the result as much as the model: token limits, hidden reasoning tokens, cold starts, quotas and parser strictness all moved our numbers.
- Separate model failures from infrastructure failures. A wrong number counts against the model; a quota error does not.
- Start the rate-limited runs on day one, and shuffle the test set so that a partial run is still a fair sample.
- Fix the scoring rule before the run and do not touch it afterwards.
- One row per request made every one of these problems visible and fixable.
