import csv
import math
import statistics
from collections import defaultdict
from pathlib import Path


RESULTS_FILE = Path("results/per_item.csv")
SUMMARY_FILE = Path("results/summary.csv")


# --------------------------------------------------
# ANSWER PARSING
# --------------------------------------------------

def parse_answer(output):
    """
    Parse an answer in the required format:

    VALUE|UNIT

    Example:
    2500|mL
    """

    output = output.strip()

    parts = output.split("|")

    if len(parts) != 2:
        return None

    try:
        value = float(parts[0].strip())
    except ValueError:
        return None

    unit = parts[1].strip()

    if not unit:
        return None

    return value, unit


# --------------------------------------------------
# ANSWER SCORING
# --------------------------------------------------

def score_answer(
    output,
    expected_value,
    expected_unit,
    tolerance=0.01
):
    """
    Score a model answer.

    The numeric answer must be within
    the tolerance and the unit must
    match exactly.
    """

    parsed = parse_answer(output)

    if parsed is None:
        return False

    value, unit = parsed

    value_correct = (
        abs(value - expected_value)
        <= tolerance
    )

    unit_correct = (
        unit == expected_unit
    )

    return (
        value_correct
        and unit_correct
    )


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def string_to_bool(value):
    return str(value).lower() == "true"


def percentile_nearest_rank(
    values,
    percentile
):
    """
    Calculate percentile using the
    nearest-rank method.
    """

    if not values:
        return 0

    sorted_values = sorted(values)

    rank = math.ceil(
        percentile
        * len(sorted_values)
    )

    index = max(
        0,
        rank - 1
    )

    return sorted_values[index]


# --------------------------------------------------
# LOAD RESULTS
# --------------------------------------------------

def load_results():
    if not RESULTS_FILE.exists():
        raise FileNotFoundError(
            f"{RESULTS_FILE} does not exist."
        )

    with open(
        RESULTS_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        reader = csv.DictReader(file)

        rows = list(reader)

    return rows


# --------------------------------------------------
# BUILD SUMMARY
# --------------------------------------------------

def build_summary(rows):
    grouped = defaultdict(list)

    for row in rows:
        if row.get("split") == "test":
            grouped[row["model"]].append(
                row
            )

    summaries = []

    for model, model_rows in grouped.items():

        total = len(model_rows)

        correct_count = sum(
            string_to_bool(
                row["correct"]
            )
            for row in model_rows
        )

        parse_errors = sum(
            string_to_bool(
                row["parse_error"]
            )
            for row in model_rows
        )

        timeouts = sum(
            string_to_bool(
                row["timeout"]
            )
            for row in model_rows
        )

        refusals = sum(
            string_to_bool(
                row["refusal"]
            )
            for row in model_rows
        )

        accuracy = (
            correct_count / total * 100
            if total > 0
            else 0
        )

        latencies = [
            float(row["latency_ms"])
            for row in model_rows
        ]

        p50_latency = (
            statistics.median(latencies)
            if latencies
            else 0
        )

        p95_latency = (
            percentile_nearest_rank(
                latencies,
                0.95
            )
        )

        input_tokens = sum(
            int(row["input_tokens"])
            for row in model_rows
        )

        output_tokens = sum(
            int(row["output_tokens"])
            for row in model_rows
        )

        token_speeds = [
            float(
                row["tokens_per_second"]
            )
            for row in model_rows
            if float(
                row["tokens_per_second"]
            ) > 0
        ]

        average_tokens_per_second = (
            statistics.mean(
                token_speeds
            )
            if token_speeds
            else 0
        )

        provider = (
            model_rows[0]["provider"]
            if model_rows
            else ""
        )

        summaries.append(
            {
                "provider": provider,
                "model": model,
                "test_items": total,
                "correct": correct_count,
                "accuracy_percent": round(
                    accuracy,
                    2
                ),
                "parse_errors":
                    parse_errors,
                "timeouts": timeouts,
                "refusals": refusals,
                "p50_latency_ms": round(
                    p50_latency,
                    2
                ),
                "p95_latency_ms": round(
                    p95_latency,
                    2
                ),
                "total_input_tokens":
                    input_tokens,
                "total_output_tokens":
                    output_tokens,
                "avg_tokens_per_second":
                    round(
                        average_tokens_per_second,
                        2
                    ),
            }
        )

    return summaries


# --------------------------------------------------
# SAVE SUMMARY
# --------------------------------------------------

def save_summary(summaries):
    SUMMARY_FILE.parent.mkdir(
        exist_ok=True
    )

    fieldnames = [
        "provider",
        "model",
        "test_items",
        "correct",
        "accuracy_percent",
        "parse_errors",
        "timeouts",
        "refusals",
        "p50_latency_ms",
        "p95_latency_ms",
        "total_input_tokens",
        "total_output_tokens",
        "avg_tokens_per_second",
    ]

    with open(
        SUMMARY_FILE,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(summaries)


# --------------------------------------------------
# PRINT SUMMARY
# --------------------------------------------------

def print_summary(summaries):
    print()
    print("=" * 70)
    print("PROJECT 0 - BAKE-OFF RESULTS")
    print("=" * 70)

    for summary in summaries:

        print()
        print(
            "Model:",
            summary["model"]
        )

        print(
            "Provider:",
            summary["provider"]
        )

        print(
            "Accuracy:",
            f"{summary['correct']}/"
            f"{summary['test_items']} "
            f"({summary['accuracy_percent']}%)"
        )

        print(
            "Parse errors:",
            summary["parse_errors"]
        )

        print(
            "Timeouts:",
            summary["timeouts"]
        )

        print(
            "Refusals:",
            summary["refusals"]
        )

        print(
            "p50 latency:",
            f"{summary['p50_latency_ms']} ms"
        )

        print(
            "p95 latency:",
            f"{summary['p95_latency_ms']} ms"
        )

        if (
            summary[
                "avg_tokens_per_second"
            ] > 0
        ):
            print(
                "Average tokens/sec:",
                summary[
                    "avg_tokens_per_second"
                ]
            )

        print(
            "Input tokens:",
            summary[
                "total_input_tokens"
            ]
        )

        print(
            "Output tokens:",
            summary[
                "total_output_tokens"
            ]
        )


# --------------------------------------------------
# WRONG EXAMPLES
# --------------------------------------------------

def print_wrong_examples(rows):
    grouped = defaultdict(list)

    for row in rows:

        if (
            row.get("split") == "test"
            and not string_to_bool(
                row["correct"]
            )
        ):
            grouped[row["model"]].append(
                row
            )

    print()
    print("=" * 70)
    print("WRONG ANSWERS")
    print("=" * 70)

    models = sorted(
        set(
            row["model"]
            for row in rows
            if row.get("split") == "test"
        )
    )

    for model in models:

        print()
        print("Model:", model)

        wrong_rows = grouped.get(
            model,
            []
        )

        if not wrong_rows:
            print(
                "No wrong answers."
            )
            continue

        for row in wrong_rows[:3]:

            print("-" * 50)

            print(
                "Item:",
                row["item_id"]
            )

            print(
                "Question:",
                row["question"]
            )

            print(
                "Expected:",
                f"{row['expected_value']}|"
                f"{row['expected_unit']}"
            )

            print(
                "Model output:",
                row["raw_output"]
            )


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():
    rows = load_results()

    summaries = build_summary(
        rows
    )

    save_summary(
        summaries
    )

    print_summary(
        summaries
    )

    print_wrong_examples(
        rows
    )

    print()
    print("=" * 70)

    print(
        f"Summary saved to "
        f"{SUMMARY_FILE}"
    )


if __name__ == "__main__":
    main()