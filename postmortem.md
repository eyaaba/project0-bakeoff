# Project 0 Bake-Off — Postmortem

## Overview

This project benchmarked three language-model deployment approaches on unit-conversion word problems:

- Llama 3 8B Q4_0 running locally through Ollama
- Gemini 3.6 Flash through the Gemini API
- GPT-OSS 120B through the Groq API

The evaluation harness uses a fixed prompt, deterministic generation settings, automatic parsing, automatic scoring, per-request latency measurement, token accounting, and CSV result storage.

The dataset contains 60 items. IDs 1-10 were reserved for development and debugging, while IDs 11-60 formed the final 50-item test set.

## What Went Wrong

### 1. Unit formatting caused false failures

During early development, models sometimes returned full unit names such as `milliliters` instead of the expected symbol `mL`.

The task was therefore clarified so every question explicitly states the required unit symbol. The parser still requires the strict `VALUE|UNIT` format.

### 2. Local inference had a large cold-start cost

The first Ollama request could be much slower because the model had to be loaded.

An unrecorded warm-up request and Ollama `keep_alive` were added so model-loading time would not distort the measured request latency.

### 3. Llama produced valid but mathematically incorrect answers

The local Llama 3 model usually followed the required output format but made several conversion and arithmetic mistakes.

For example:

- `0.075 kg -> mg` was answered as `7.5|mg` instead of `75000|mg`.
- `12500 g -> kg` was answered as `125|kg` instead of `12.5|kg`.
- A multi-step flour problem was answered as `1.875|kg` instead of `2|kg`.

This demonstrated why format compliance alone is not sufficient for evaluating model quality.

### 4. GPT-OSS initially returned empty visible answers

GPT-OSS 120B performs internal reasoning. With the initial 32-token completion budget, reasoning consumed the available completion budget and the visible answer was often empty.

The Groq configuration was changed to use low reasoning effort and a larger internal completion budget while keeping the required final response format short.

After this correction, GPT-OSS completed all 50 test items correctly with no parse errors.

### 5. Gemini free-tier quotas disrupted the benchmark

The first Gemini benchmark generated many HTTP 429 `RESOURCE_EXHAUSTED` errors.

Initially this appeared to be a requests-per-minute problem. Request pacing and retry logic were added.

A later run revealed an additional free-tier daily request quota. Because quota failures are infrastructure failures rather than incorrect model answers, the failed Gemini run cannot be treated as a valid measurement of model accuracy.

A clean Gemini result must therefore be collected without counting quota failures as model errors.

On 2026-09-30 we reran Gemini with the resumable runner. It answered items 11-30 (all 20 correct) and then stopped on the daily quota of about 20 requests. With the deadline that day, we could not wait for the quota to reset, so the report shows Gemini on 20 of the 50 items. This is the main weakness of our comparison: we should have started the Gemini run on day one, spread over several days, or used a paid key (the 50 requests would have cost less than one cent).

### 6. Development and test data needed to be separated

Some of the first questions were used while debugging prompts and scoring.

To prevent these development interactions from contaminating the final evaluation, IDs 1-10 were designated as the development set and IDs 11-60 as the untouched 50-item test set.

### 7. The output-token limit was not the same for all models

To fix the empty GPT-OSS answers, only the Groq call was given 256 completion tokens, while Llama and Gemini kept 32. The brief requires the same limit for every model, so the first comparison was not fully fair.

All three models now use the same 256-token limit. We checked whether the old limit had changed any result: the longest Llama and Gemini answers were 7 tokens, far below 32, so at temperature 0 the limit never cut an answer off and the Llama results stay valid without a rerun. Gemini was rerun anyway because of the quota errors.

### 8. The cost model hid quota errors

The first cost script divided Gemini's token cost by all 50 rows, including 43 quota errors with zero tokens. This made Gemini look about seven times cheaper than it is. Costs are now computed only from requests that returned an answer.

## Lessons Learned

A model benchmark is not only about calling several models and comparing their answers. The evaluation infrastructure itself can strongly affect the measured results.

Rate limits, hidden reasoning tokens, cold starts, strict formatting, parser behavior, and development-set contamination all affected this project.

The most important lesson was to separate model failures from infrastructure failures. A mathematically wrong answer should count against model accuracy, while an API quota failure should be reported as an infrastructure issue rather than interpreted as a reasoning failure.

The project also showed the value of storing one row per request. The per-item CSV made it possible to inspect failures, reproduce summary metrics, and identify problems in the benchmark configuration.