import argparse
import csv
import json
import os
import time
from pathlib import Path

import ollama
from google import genai
from google.genai import types
from groq import Groq

from prompt import SYSTEM_PROMPT, build_prompt
from score import parse_answer, score_answer


DATA_FILE = Path("data/items.jsonl")
RESULTS_FILE = Path("results/per_item.csv")

# --------------------------------------------------
# MODEL CONFIGURATION
# --------------------------------------------------

OLLAMA_MODEL = "llama3:latest"
GEMINI_MODEL = "gemini-3.6-flash"
GROQ_MODEL = "openai/gpt-oss-120b"

TEMPERATURE = 0

# Visible answer limit used by the benchmark.
MAX_OUTPUT_TOKENS = 32

# GPT-OSS uses reasoning tokens inside its completion budget.
# We therefore give it a larger internal completion budget,
# while still requiring the same short VALUE|UNIT output.
GROQ_INTERNAL_MAX_TOKENS = 256

# User's Gemini free-tier quota showed 5 requests/minute.
# 13 seconds/request stays below that limit.
GEMINI_REQUEST_DELAY = 13

# Retry transient API errors.
MAX_RETRIES = 5

DEV_MAX_ID = 10


# --------------------------------------------------
# DATA
# --------------------------------------------------

def load_items(split="test"):
    items = []

    with open(DATA_FILE, "r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue

            item = json.loads(line)

            if split == "dev":
                if item["id"] <= DEV_MAX_ID:
                    items.append(item)

            elif split == "test":
                if item["id"] > DEV_MAX_ID:
                    items.append(item)

    return items


# --------------------------------------------------
# OLLAMA
# --------------------------------------------------

def call_ollama(question):
    response = ollama.chat(
        model=OLLAMA_MODEL,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": build_prompt(question),
            },
        ],
        options={
            "temperature": TEMPERATURE,
            "num_predict": MAX_OUTPUT_TOKENS,
        },
        keep_alive="10m",
    )

    output = response["message"]["content"] or ""

    input_tokens = response.get(
        "prompt_eval_count",
        0
    )

    output_tokens = response.get(
        "eval_count",
        0
    )

    eval_duration = response.get(
        "eval_duration",
        0
    )

    if eval_duration > 0:
        eval_seconds = (
            eval_duration / 1_000_000_000
        )

        tokens_per_second = (
            output_tokens / eval_seconds
        )
    else:
        tokens_per_second = 0

    return {
        "output": output,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tokens_per_second": tokens_per_second,
    }


# --------------------------------------------------
# GEMINI
# --------------------------------------------------

def call_gemini(question):
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set."
        )

    client = genai.Client(
        api_key=api_key
    )

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=build_prompt(question),
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=TEMPERATURE,
            max_output_tokens=MAX_OUTPUT_TOKENS,
            thinking_config=types.ThinkingConfig(
                thinking_level="minimal"
            ),
        ),
    )

    output = response.text or ""

    input_tokens = 0
    output_tokens = 0

    if response.usage_metadata:
        input_tokens = (
            response.usage_metadata.prompt_token_count
            or 0
        )

        output_tokens = (
            response.usage_metadata.candidates_token_count
            or 0
        )

    return {
        "output": output,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tokens_per_second": 0,
    }


# --------------------------------------------------
# GROQ
# --------------------------------------------------

def call_groq(question):
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not set."
        )

    client = Groq(
        api_key=api_key
    )

    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": build_prompt(question),
            },
        ],
        temperature=TEMPERATURE,

        # GPT-OSS requires reasoning tokens.
        # Low is the minimum supported reasoning effort.
        reasoning_effort="low",

        # Do not return reasoning text.
        include_reasoning=False,

        # Internal completion budget includes reasoning.
        max_completion_tokens=GROQ_INTERNAL_MAX_TOKENS,
    )

    output = (
        response.choices[0]
        .message
        .content
        or ""
    )

    input_tokens = 0
    output_tokens = 0

    if response.usage:
        input_tokens = (
            response.usage.prompt_tokens
            or 0
        )

        output_tokens = (
            response.usage.completion_tokens
            or 0
        )

    return {
        "output": output,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tokens_per_second": 0,
    }


# --------------------------------------------------
# MODEL ROUTER
# --------------------------------------------------

def call_model(provider, question):
    if provider == "ollama":
        return call_ollama(question)

    if provider == "gemini":
        return call_gemini(question)

    if provider == "groq":
        return call_groq(question)

    raise ValueError(
        f"Unknown provider: {provider}"
    )


def get_model_name(provider):
    if provider == "ollama":
        return OLLAMA_MODEL

    if provider == "gemini":
        return GEMINI_MODEL

    if provider == "groq":
        return GROQ_MODEL

    return "unknown"


# --------------------------------------------------
# REFUSAL DETECTION
# --------------------------------------------------

def detect_refusal(output):
    text = output.lower()

    refusal_phrases = [
        "i cannot",
        "i can't",
        "i’m unable",
        "i am unable",
        "cannot assist",
        "can't assist",
        "sorry, but",
    ]

    return any(
        phrase in text
        for phrase in refusal_phrases
    )


# --------------------------------------------------
# TRANSIENT ERROR DETECTION
# --------------------------------------------------

def is_retryable_error(error):
    text = str(error).lower()

    retryable_terms = [
        "429",
        "resource_exhausted",
        "rate limit",
        "rate_limit",
        "503",
        "unavailable",
        "timeout",
        "timed out",
        "connection error",
    ]

    return any(
        term in text
        for term in retryable_terms
    )


# --------------------------------------------------
# MODEL CALL WITH RETRIES
# --------------------------------------------------

def call_with_retries(
    provider,
    question
):
    last_error = None

    for attempt in range(
        1,
        MAX_RETRIES + 1
    ):
        try:
            return call_model(
                provider,
                question
            )

        except Exception as error:
            last_error = error

            if not is_retryable_error(error):
                raise

            if attempt == MAX_RETRIES:
                raise

            # Gemini's free tier is especially
            # restrictive, so use a larger wait.
            if provider == "gemini":
                wait_seconds = max(
                    GEMINI_REQUEST_DELAY,
                    15 * attempt
                )
            else:
                wait_seconds = min(
                    2 ** attempt,
                    30
                )

            print(
                f"Transient API error. "
                f"Retry {attempt}/"
                f"{MAX_RETRIES - 1} "
                f"in {wait_seconds}s..."
            )

            time.sleep(wait_seconds)

    raise last_error


# --------------------------------------------------
# WARM-UP
# --------------------------------------------------

def warm_up(provider):
    print("=" * 60)

    print(
        f"Warming up "
        f"{get_model_name(provider)}..."
    )

    call_with_retries(
        provider,
        "Convert 1 liter to milliliters (mL)."
    )

    print(
        "Warm-up complete. "
        "This request is NOT recorded."
    )

    # Prevent Gemini warm-up from consuming
    # one slot immediately before benchmark.
    if provider == "gemini":
        print(
            f"Waiting "
            f"{GEMINI_REQUEST_DELAY}s "
            f"after Gemini warm-up..."
        )

        time.sleep(
            GEMINI_REQUEST_DELAY
        )


# --------------------------------------------------
# RUN BENCHMARK
# --------------------------------------------------

def run_benchmark(
    provider,
    split="test",
    limit=None,
    warmup=True
):
    items = load_items(split)

    if limit is not None:
        items = items[:limit]

    model_name = get_model_name(
        provider
    )

    if warmup:
        warm_up(provider)

    results = []

    print("=" * 60)
    print("Provider:", provider)
    print("Model:", model_name)
    print("Split:", split)
    print("Items:", len(items))
    print("Temperature:", TEMPERATURE)

    print(
        "Visible output limit:",
        MAX_OUTPUT_TOKENS
    )

    if provider == "groq":
        print(
            "Groq internal completion "
            "budget:",
            GROQ_INTERNAL_MAX_TOKENS
        )

        print(
            "Groq reasoning effort: low"
        )

    if provider == "gemini":
        print(
            "Gemini request delay:",
            f"{GEMINI_REQUEST_DELAY}s"
        )

    print("=" * 60)

    for index, item in enumerate(
        items,
        start=1
    ):
        print("-" * 60)

        print(
            f"Item {index}/{len(items)} "
            f"(ID {item['id']})"
        )

        print(
            "Question:",
            item["question"]
        )

        start_time = time.perf_counter()

        try:
            model_result = (
                call_with_retries(
                    provider,
                    item["question"]
                )
            )

            end_time = time.perf_counter()

            latency_ms = (
                end_time - start_time
            ) * 1000

            output = (
                model_result["output"]
            )

            input_tokens = (
                model_result[
                    "input_tokens"
                ]
            )

            output_tokens = (
                model_result[
                    "output_tokens"
                ]
            )

            tokens_per_second = (
                model_result[
                    "tokens_per_second"
                ]
            )

            parsed = parse_answer(
                output
            )

            parse_error = (
                parsed is None
            )

            refusal = detect_refusal(
                output
            )

            timeout = False

            correct = score_answer(
                output,
                item["expected_value"],
                item["expected_unit"],
            )

        except Exception as error:
            end_time = time.perf_counter()

            latency_ms = (
                end_time - start_time
            ) * 1000

            output = (
                f"ERROR: "
                f"{type(error).__name__}: "
                f"{error}"
            )

            correct = False
            parse_error = True
            refusal = False

            error_text = (
                str(error).lower()
            )

            timeout = (
                "timeout" in error_text
                or
                "timed out" in error_text
            )

            input_tokens = 0
            output_tokens = 0
            tokens_per_second = 0

        result = {
            "item_id": item["id"],
            "split": split,
            "provider": provider,
            "model": model_name,
            "question": item["question"],
            "expected_value":
                item["expected_value"],
            "expected_unit":
                item["expected_unit"],
            "raw_output": output,
            "correct": correct,
            "parse_error": parse_error,
            "timeout": timeout,
            "refusal": refusal,
            "latency_ms": round(
                latency_ms,
                2
            ),
            "input_tokens":
                input_tokens,
            "output_tokens":
                output_tokens,
            "tokens_per_second": round(
                tokens_per_second,
                2
            ),
        }

        results.append(result)

        print(
            "Model output:",
            output
        )

        print(
            "Expected:",
            f"{item['expected_value']}|"
            f"{item['expected_unit']}"
        )

        print(
            "Correct:",
            correct
        )

        print(
            "Parse error:",
            parse_error
        )

        print(
            "Refusal:",
            refusal
        )

        print(
            "Timeout:",
            timeout
        )

        print(
            f"Latency: "
            f"{latency_ms:.2f} ms"
        )

        # Pace Gemini requests so that we
        # stay below the observed 5 RPM.
        if (
            provider == "gemini"
            and index < len(items)
        ):
            print(
                f"Waiting "
                f"{GEMINI_REQUEST_DELAY}s "
                f"for Gemini quota..."
            )

            time.sleep(
                GEMINI_REQUEST_DELAY
            )

    return results


# --------------------------------------------------
# SAVE RESULTS
# --------------------------------------------------

def save_results(results):
    RESULTS_FILE.parent.mkdir(
        exist_ok=True
    )

    existing_results = []

    if RESULTS_FILE.exists():
        with open(
            RESULTS_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            reader = csv.DictReader(
                file
            )

            if (
                reader.fieldnames
                and
                "split"
                in reader.fieldnames
                and
                "provider"
                in reader.fieldnames
            ):
                existing_results = list(
                    reader
                )

    if results:
        provider = (
            results[0]["provider"]
        )

        model = (
            results[0]["model"]
        )

        split = (
            results[0]["split"]
        )

        existing_results = [
            row
            for row
            in existing_results
            if not (
                row.get("provider")
                == provider
                and
                row.get("model")
                == model
                and
                row.get("split")
                == split
            )
        ]

    all_results = (
        existing_results
        + results
    )

    fieldnames = [
        "item_id",
        "split",
        "provider",
        "model",
        "question",
        "expected_value",
        "expected_unit",
        "raw_output",
        "correct",
        "parse_error",
        "timeout",
        "refusal",
        "latency_ms",
        "input_tokens",
        "output_tokens",
        "tokens_per_second",
    ]

    with open(
        RESULTS_FILE,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()

        writer.writerows(
            all_results
        )

    print("=" * 60)

    print(
        f"Saved {len(results)} "
        f"{results[0]['split']} "
        f"results to "
        f"{RESULTS_FILE}"
    )

    print(
        f"CSV now contains "
        f"{len(all_results)} rows."
    )


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description=(
            "Run Project 0 benchmark."
        )
    )

    parser.add_argument(
        "--provider",
        choices=[
            "ollama",
            "gemini",
            "groq",
        ],
        required=True,
    )

    parser.add_argument(
        "--dev",
        action="store_true",
        help=(
            "Run development items "
            "1-10 instead of test "
            "items 11-60."
        ),
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help=(
            "Run only first N items "
            "from selected split."
        ),
    )

    parser.add_argument(
        "--no-warmup",
        action="store_true",
    )

    args = parser.parse_args()

    split = (
        "dev"
        if args.dev
        else "test"
    )

    results = run_benchmark(
        provider=args.provider,
        split=split,
        limit=args.limit,
        warmup=not args.no_warmup,
    )

    save_results(
        results
    )


if __name__ == "__main__":
    main()