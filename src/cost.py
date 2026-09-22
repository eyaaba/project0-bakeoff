import csv
from pathlib import Path


RESULTS_FILE = Path("results/per_item.csv")

# --------------------------------------------------
# API LIST PRICES
# USD PER 1 MILLION TOKENS
# --------------------------------------------------

GEMINI_INPUT_PRICE = 0.75
GEMINI_OUTPUT_PRICE = 3.75

GROQ_INPUT_PRICE = 0.15
GROQ_OUTPUT_PRICE = 0.60


# --------------------------------------------------
# LOCAL HARDWARE ASSUMPTIONS
# --------------------------------------------------

# Approximate PC purchase price.
PC_COST_TND = 1000.0

# Simple hardware amortization assumption.
HARDWARE_LIFETIME_YEARS = 3
HOURS_PER_DAY = 8
DAYS_PER_YEAR = 365

# Human setup / maintenance assumption.
USER_TIME_HOURS = 1.0
USER_TIME_VALUE_TND_PER_HOUR = 10.0

# Electricity is excluded because no
# measured CPU/system power data was
# collected during the benchmark.


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def load_test_results():
    rows = []

    with open(
        RESULTS_FILE,
        "r",
        encoding="utf-8"
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            if row.get("split") == "test":
                rows.append(row)

    return rows


def calculate_api_cost(
    rows,
    model_name,
    input_price,
    output_price
):
    model_rows = [
        row
        for row in rows
        if row["model"] == model_name
    ]

    if not model_rows:
        return None

    total_requests = len(model_rows)

    total_input_tokens = sum(
        int(row["input_tokens"])
        for row in model_rows
    )

    total_output_tokens = sum(
        int(row["output_tokens"])
        for row in model_rows
    )

    input_cost = (
        total_input_tokens
        / 1_000_000
        * input_price
    )

    output_cost = (
        total_output_tokens
        / 1_000_000
        * output_price
    )

    benchmark_cost = (
        input_cost
        + output_cost
    )

    average_cost_per_request = (
        benchmark_cost
        / total_requests
    )

    cost_per_1000 = (
        average_cost_per_request
        * 1000
    )

    return {
        "requests": total_requests,
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "benchmark_cost_usd":
            benchmark_cost,
        "cost_per_1000_usd":
            cost_per_1000,
        "cost_100x_usd":
            cost_per_1000 * 100,
    }


def calculate_local_cost(rows):
    model_rows = [
        row
        for row in rows
        if row["model"] == "llama3:latest"
    ]

    if not model_rows:
        return None

    total_requests = len(model_rows)

    total_latency_seconds = sum(
        float(row["latency_ms"])
        / 1000
        for row in model_rows
    )

    total_latency_hours = (
        total_latency_seconds
        / 3600
    )

    requests_per_hour = (
        total_requests
        / total_latency_hours
    )

    lifetime_hours = (
        HARDWARE_LIFETIME_YEARS
        * DAYS_PER_YEAR
        * HOURS_PER_DAY
    )

    hardware_cost_per_hour = (
        PC_COST_TND
        / lifetime_hours
    )

    hardware_cost_per_request = (
        hardware_cost_per_hour
        / requests_per_hour
    )

    hardware_cost_per_1000 = (
        hardware_cost_per_request
        * 1000
    )

    user_time_cost = (
        USER_TIME_HOURS
        * USER_TIME_VALUE_TND_PER_HOUR
    )

    local_cost_first_1000 = (
        user_time_cost
        + hardware_cost_per_1000
    )

    local_cost_100x = (
        user_time_cost
        + hardware_cost_per_1000 * 100
    )

    return {
        "requests": total_requests,
        "requests_per_hour":
            requests_per_hour,
        "hardware_cost_per_hour_tnd":
            hardware_cost_per_hour,
        "hardware_cost_per_1000_tnd":
            hardware_cost_per_1000,
        "user_time_cost_tnd":
            user_time_cost,
        "first_1000_cost_tnd":
            local_cost_first_1000,
        "cost_100x_tnd":
            local_cost_100x,
    }


# --------------------------------------------------
# OUTPUT
# --------------------------------------------------

def main():
    rows = load_test_results()

    gemini = calculate_api_cost(
        rows,
        "gemini-3.6-flash",
        GEMINI_INPUT_PRICE,
        GEMINI_OUTPUT_PRICE,
    )

    groq = calculate_api_cost(
        rows,
        "openai/gpt-oss-120b",
        GROQ_INPUT_PRICE,
        GROQ_OUTPUT_PRICE,
    )

    local = calculate_local_cost(
        rows
    )

    print("=" * 70)
    print("PROJECT 0 - COST ANALYSIS")
    print("=" * 70)

    print()
    print("GROQ / GPT-OSS 120B")

    if groq:
        print(
            "Measured requests:",
            groq["requests"]
        )

        print(
            "Input tokens:",
            groq["input_tokens"]
        )

        print(
            "Output tokens:",
            groq["output_tokens"]
        )

        print(
            "Modeled cost / 1,000 requests:",
            f"${groq['cost_per_1000_usd']:.4f}"
        )

        print(
            "Modeled cost at 100x traffic:",
            f"${groq['cost_100x_usd']:.4f}"
        )

    print()
    print("GEMINI 3.6 FLASH")

    if gemini:
        print(
            "Measured rows currently available:",
            gemini["requests"]
        )

        print(
            "NOTE: Gemini cost is provisional until "
            "the clean 50-item run is complete."
        )

        print(
            "Current modeled cost / 1,000 requests:",
            f"${gemini['cost_per_1000_usd']:.4f}"
        )

    print()
    print("LOCAL LLAMA 3 8B")

    if local:
        print(
            "Measured requests:",
            local["requests"]
        )

        print(
            "Measured throughput:",
            f"{local['requests_per_hour']:.2f}",
            "requests/hour"
        )

        print(
            "Hardware cost/hour:",
            f"{local['hardware_cost_per_hour_tnd']:.4f} TND"
        )

        print(
            "Hardware cost / 1,000 requests:",
            f"{local['hardware_cost_per_1000_tnd']:.4f} TND"
        )

        print(
            "Assumed user setup cost:",
            f"{local['user_time_cost_tnd']:.2f} TND"
        )

        print(
            "First 1,000 requests including setup:",
            f"{local['first_1000_cost_tnd']:.4f} TND"
        )

        print(
            "100x traffic cost including setup:",
            f"{local['cost_100x_tnd']:.4f} TND"
        )

    print()
    print("ASSUMPTIONS")
    print(
        "- PC purchase cost:",
        f"{PC_COST_TND:.0f} TND"
    )

    print(
        "- Hardware lifetime:",
        f"{HARDWARE_LIFETIME_YEARS} years"
    )

    print(
        "- Utilization assumption:",
        f"{HOURS_PER_DAY} hours/day"
    )

    print(
        "- User setup time:",
        f"{USER_TIME_HOURS} hour"
    )

    print(
        "- User time value:",
        f"{USER_TIME_VALUE_TND_PER_HOUR:.0f} TND/hour"
    )

    print(
        "- Electricity excluded because "
        "power consumption was not measured."
    )

    print(
        "- Actual API experiment spend: $0 "
        "(free-tier API access)."
    )


if __name__ == "__main__":
    main()