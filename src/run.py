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


# ==================================================
# CONFIGURATION
# ==================================================

DATA_FILE = Path("data/items.jsonl")
RESULTS_FILE = Path("results/per_item.csv")
GEMINI_CHECKPOINT = Path(
    "results/gemini_checkpoint.csv"
)

OLLAMA_MODEL = "llama3:latest"
GEMINI_MODEL = "gemini-3.6-flash"
GROQ_MODEL = "openai/gpt-oss-120b"

TEMPERATURE = 0

# Same output-token limit for all three models.
# GPT-OSS spends completion tokens on reasoning,
# so 32 was too small for it; the other models
# stop after a few tokens anyway.
MAX_OUTPUT_TOKENS = 256

# A request slower than this counts as a timeout.
REQUEST_TIMEOUT_SECONDS = 60

# Keep Gemini below the observed RPM limit.
GEMINI_DELAY_SECONDS = 13

DEV_MAX_ID = 10


FIELDNAMES = [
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


# ==================================================
# DATA
# ==================================================

def load_items(split):
    items = []

    with open(
        DATA_FILE,
        "r",
        encoding="utf-8"
    ) as file:
        for line in file:
            if not line.strip():
                continue

            item = json.loads(line)

            if (
                split == "dev"
                and item["id"] <= DEV_MAX_ID
            ):
                items.append(item)

            elif (
                split == "test"
                and item["id"] > DEV_MAX_ID
            ):
                items.append(item)

    return items


# ==================================================
# MODEL CALLS
# ==================================================

OLLAMA_CLIENT = ollama.Client(
    timeout=REQUEST_TIMEOUT_SECONDS
)


def warm_up_ollama():
    """
    Load the model into memory before timing.

    This call is not recorded, so model-loading
    time does not distort the measured latency.
    """

    OLLAMA_CLIENT.chat(
        model=OLLAMA_MODEL,
        messages=[
            {
                "role": "user",
                "content": "Hello",
            },
        ],
        options={
            "num_predict": 1,
        },
        keep_alive="10m",
    )


def call_ollama(question):
    response = OLLAMA_CLIENT.chat(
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

    output = (
        response["message"]["content"]
        or ""
    )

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

    tokens_per_second = 0

    if eval_duration > 0:
        seconds = (
            eval_duration
            / 1_000_000_000
        )

        tokens_per_second = (
            output_tokens / seconds
        )

    return {
        "output": output,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tokens_per_second":
            tokens_per_second,
    }


def call_gemini(question):
    api_key = os.getenv(
        "GEMINI_API_KEY"
    )

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set."
        )

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            # Milliseconds.
            timeout=
                REQUEST_TIMEOUT_SECONDS * 1000
        ),
    )

    response = (
        client.models.generate_content(
            model=GEMINI_MODEL,
            contents=build_prompt(
                question
            ),
            config=types.GenerateContentConfig(
                system_instruction=
                    SYSTEM_PROMPT,
                temperature=
                    TEMPERATURE,
                max_output_tokens=
                    MAX_OUTPUT_TOKENS,
                thinking_config=
                    types.ThinkingConfig(
                        thinking_level=
                            "minimal"
                    ),
            ),
        )
    )

    output = response.text or ""

    input_tokens = 0
    output_tokens = 0

    if response.usage_metadata:
        input_tokens = (
            response
            .usage_metadata
            .prompt_token_count
            or 0
        )

        output_tokens = (
            response
            .usage_metadata
            .candidates_token_count
            or 0
        )

    return {
        "output": output,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tokens_per_second": 0,
    }


def call_groq(question):
    api_key = os.getenv(
        "GROQ_API_KEY"
    )

    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not set."
        )

    client = Groq(
        api_key=api_key,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )

    response = (
        client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content":
                        SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content":
                        build_prompt(
                            question
                        ),
                },
            ],
            temperature=TEMPERATURE,
            reasoning_effort="low",
            include_reasoning=False,
            max_completion_tokens=
                MAX_OUTPUT_TOKENS,
        )
    )

    output = (
        response
        .choices[0]
        .message
        .content
        or ""
    )

    input_tokens = 0
    output_tokens = 0

    if response.usage:
        input_tokens = (
            response
            .usage
            .prompt_tokens
            or 0
        )

        output_tokens = (
            response
            .usage
            .completion_tokens
            or 0
        )

    return {
        "output": output,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tokens_per_second": 0,
    }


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


def model_name(provider):
    models = {
        "ollama": OLLAMA_MODEL,
        "gemini": GEMINI_MODEL,
        "groq": GROQ_MODEL,
    }

    return models[provider]


# ==================================================
# ERROR HELPERS
# ==================================================

def detect_refusal(output):
    text = output.lower()

    phrases = [
        "i cannot",
        "i can't",
        "i am unable",
        "i’m unable",
        "cannot assist",
        "can't assist",
        "sorry, but",
    ]

    return any(
        phrase in text
        for phrase in phrases
    )


def is_daily_quota_error(error):
    text = str(error).lower()

    return (
        "429" in text
        and (
            "perday" in text
            or
            "per day" in text
            or
            "requestsperday" in text
        )
    )


def is_rate_limit_error(error):
    text = str(error).lower()

    return (
        "429" in text
        or
        "resource_exhausted" in text
        or
        "rate limit" in text
    )


# ==================================================
# RESULT CREATION
# ==================================================

def make_result(
    item,
    split,
    provider,
    model_result,
    latency_ms
):
    output = model_result["output"]

    parsed = parse_answer(output)

    return {
        "item_id": item["id"],
        "split": split,
        "provider": provider,
        "model": model_name(provider),
        "question": item["question"],
        "expected_value":
            item["expected_value"],
        "expected_unit":
            item["expected_unit"],
        "raw_output": output,
        "correct": score_answer(
            output,
            item["expected_value"],
            item["expected_unit"],
        ),
        "parse_error":
            parsed is None,
        "timeout": False,
        "refusal":
            detect_refusal(output),
        "latency_ms":
            round(latency_ms, 2),
        "input_tokens":
            model_result[
                "input_tokens"
            ],
        "output_tokens":
            model_result[
                "output_tokens"
            ],
        "tokens_per_second":
            round(
                model_result[
                    "tokens_per_second"
                ],
                2
            ),
    }


# ==================================================
# CSV HELPERS
# ==================================================

def read_csv(path):
    if not path.exists():
        return []

    with open(
        path,
        "r",
        encoding="utf-8"
    ) as file:
        return list(
            csv.DictReader(file)
        )


def write_csv(path, rows):
    path.parent.mkdir(
        exist_ok=True
    )

    with open(
        path,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=FIELDNAMES,
        )

        writer.writeheader()
        writer.writerows(rows)


def append_checkpoint(result):
    rows = read_csv(
        GEMINI_CHECKPOINT
    )

    # Remove an older copy of
    # the same item if present.
    rows = [
        row
        for row in rows
        if int(row["item_id"])
        != result["item_id"]
    ]

    rows.append(result)

    rows.sort(
        key=lambda row:
            int(row["item_id"])
    )

    write_csv(
        GEMINI_CHECKPOINT,
        rows
    )


# ==================================================
# NORMAL BENCHMARK
# ==================================================

def run_normal(
    provider,
    items,
    split
):
    results = []

    print(
        f"Model: {model_name(provider)}"
    )

    print(
        f"Items: {len(items)}"
    )

    if provider == "ollama":
        print("Warming up Ollama (not recorded)...")
        warm_up_ollama()

    for index, item in enumerate(
        items,
        start=1
    ):
        print(
            f"[{index}/{len(items)}] "
            f"ID {item['id']}"
        )

        start = time.perf_counter()

        try:
            response = call_model(
                provider,
                item["question"]
            )

            latency = (
                time.perf_counter()
                - start
            ) * 1000

            result = make_result(
                item,
                split,
                provider,
                response,
                latency,
            )

        except Exception as error:
            latency = (
                time.perf_counter()
                - start
            ) * 1000

            text = (
                f"{type(error).__name__} {error}"
            ).lower()

            result = {
                "item_id": item["id"],
                "split": split,
                "provider": provider,
                "model":
                    model_name(provider),
                "question":
                    item["question"],
                "expected_value":
                    item[
                        "expected_value"
                    ],
                "expected_unit":
                    item[
                        "expected_unit"
                    ],
                "raw_output":
                    (
                        "ERROR: "
                        f"{type(error).__name__}: "
                        f"{error}"
                    ),
                "correct": False,
                "parse_error": True,
                "timeout":
                    (
                        "timeout" in text
                        or
                        "timed out"
                        in text
                    ),
                "refusal": False,
                "latency_ms":
                    round(latency, 2),
                "input_tokens": 0,
                "output_tokens": 0,
                "tokens_per_second": 0,
            }

        results.append(result)

        print(
            "Output:",
            result["raw_output"]
        )

        print(
            "Correct:",
            result["correct"]
        )

    return results


# ==================================================
# GEMINI RESUMABLE BENCHMARK
# ==================================================

def run_gemini_resumable(
    items,
    split
):
    checkpoint_rows = read_csv(
        GEMINI_CHECKPOINT
    )

    completed_ids = {
        int(row["item_id"])
        for row in checkpoint_rows
    }

    remaining = [
        item
        for item in items
        if item["id"]
        not in completed_ids
    ]

    print("=" * 60)
    print("GEMINI RESUMABLE BENCHMARK")
    print("=" * 60)

    print(
        "Already completed:",
        len(completed_ids)
    )

    print(
        "Remaining:",
        len(remaining)
    )

    if not remaining:
        print(
            "All Gemini items "
            "already collected."
        )

        return

    for index, item in enumerate(
        remaining,
        start=1
    ):
        print("-" * 60)

        print(
            f"[{index}/{len(remaining)}] "
            f"ID {item['id']}"
        )

        start = time.perf_counter()

        try:
            response = call_gemini(
                item["question"]
            )

            latency = (
                time.perf_counter()
                - start
            ) * 1000

        except Exception as error:

            if is_daily_quota_error(
                error
            ):
                print()
                print(
                    "Daily Gemini quota "
                    "reached."
                )

                print(
                    "Progress has been "
                    "saved."
                )

                print(
                    "Run the same command "
                    "again when quota "
                    "is available."
                )

                return

            if is_rate_limit_error(
                error
            ):
                print(
                    "Temporary Gemini "
                    "rate limit."
                )

                print(
                    "Waiting 60 seconds "
                    "and retrying..."
                )

                time.sleep(60)

                try:
                    start = (
                        time.perf_counter()
                    )

                    response = (
                        call_gemini(
                            item[
                                "question"
                            ]
                        )
                    )

                    latency = (
                        time.perf_counter()
                        - start
                    ) * 1000

                except Exception as retry_error:

                    if (
                        is_daily_quota_error(
                            retry_error
                        )
                    ):
                        print(
                            "Daily quota "
                            "reached."
                        )

                        print(
                            "Checkpoint saved."
                        )

                        return

                    print(
                        "Request failed:",
                        retry_error
                    )

                    return

            else:
                print(
                    "Request failed:",
                    error
                )

                return

        result = make_result(
            item,
            split,
            "gemini",
            response,
            latency,
        )

        append_checkpoint(
            result
        )

        print(
            "Output:",
            result["raw_output"]
        )

        print(
            "Correct:",
            result["correct"]
        )

        print(
            "Saved checkpoint for "
            f"ID {item['id']}."
        )

        if index < len(remaining):
            print(
                f"Waiting "
                f"{GEMINI_DELAY_SECONDS}s..."
            )

            time.sleep(
                GEMINI_DELAY_SECONDS
            )

    finalize_gemini(
        split
    )


# ==================================================
# FINALIZE GEMINI
# ==================================================

def finalize_gemini(split):
    checkpoint = read_csv(
        GEMINI_CHECKPOINT
    )

    expected_items = load_items(
        split
    )

    expected_ids = {
        item["id"]
        for item in expected_items
    }

    checkpoint_ids = {
        int(row["item_id"])
        for row in checkpoint
    }

    if not expected_ids.issubset(
        checkpoint_ids
    ):
        print(
            "Gemini benchmark is not "
            "complete yet."
        )

        return

    clean_gemini_rows = [
        row
        for row in checkpoint
        if int(row["item_id"])
        in expected_ids
    ]

    clean_gemini_rows.sort(
        key=lambda row:
            int(row["item_id"])
    )

    existing = read_csv(
        RESULTS_FILE
    )

    # Remove old broken Gemini test rows.
    existing = [
        row
        for row in existing
        if not (
            row.get("provider")
            == "gemini"
            and
            row.get("split")
            == split
        )
    ]

    final_rows = (
        existing
        + clean_gemini_rows
    )

    write_csv(
        RESULTS_FILE,
        final_rows
    )

    print()
    print("=" * 60)

    print(
        "Gemini benchmark complete."
    )

    print(
        f"{len(clean_gemini_rows)} "
        "clean Gemini rows copied "
        "to results/per_item.csv."
    )


# ==================================================
# SAVE NORMAL RESULTS
# ==================================================

def save_normal_results(
    results,
    provider,
    split
):
    existing = read_csv(
        RESULTS_FILE
    )

    existing = [
        row
        for row in existing
        if not (
            row.get("provider")
            == provider
            and
            row.get("split")
            == split
        )
    ]

    write_csv(
        RESULTS_FILE,
        existing + results
    )

    print(
        f"Saved {len(results)} "
        f"{provider} results."
    )


# ==================================================
# MAIN
# ==================================================

def main():
    parser = argparse.ArgumentParser(
        description=(
            "Project 0 Bake-Off "
            "benchmark runner."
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
            "Use development IDs "
            "1-10 instead of test "
            "IDs 11-60."
        ),
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    args = parser.parse_args()

    split = (
        "dev"
        if args.dev
        else "test"
    )

    items = load_items(
        split
    )

    if args.limit is not None:
        items = items[
            :args.limit
        ]

    print("=" * 60)
    print("PROJECT 0 - BAKE-OFF")
    print("=" * 60)

    print(
        "Provider:",
        args.provider
    )

    print(
        "Split:",
        split
    )

    print(
        "Temperature:",
        TEMPERATURE
    )

    print(
        "Output format: VALUE|UNIT"
    )

    print("=" * 60)

    if args.provider == "gemini":

        if split != "test":
            results = run_normal(
                "gemini",
                items,
                split,
            )

            save_normal_results(
                results,
                "gemini",
                split,
            )

        else:
            run_gemini_resumable(
                items,
                split,
            )

    else:
        results = run_normal(
            args.provider,
            items,
            split,
        )

        save_normal_results(
            results,
            args.provider,
            split,
        )


if __name__ == "__main__":
    main()