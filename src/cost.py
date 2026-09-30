import csv
import math
import statistics
from pathlib import Path


RESULTS_FILE = Path("results/per_item.csv")
COST_FILE = Path("results/cost.csv")

# --------------------------------------------------
# API LIST PRICES
# USD PER 1 MILLION TOKENS
#
# Free tiers were used for the runs, but costs are
# computed at the paid list price. Check each price
# on the provider's pricing page and write the date
# checked in the report.
# --------------------------------------------------

API_PRICES = {
    "gemini-3.6-flash": {
        "input": 0.75,
        "output": 3.75,
    },
    "openai/gpt-oss-120b": {
        "input": 0.15,
        "output": 0.60,
    },
}

LOCAL_MODEL = "llama3:latest"

# --------------------------------------------------
# TRAFFIC ASSUMPTIONS
# --------------------------------------------------

# "Today" traffic. 100x traffic is this times 100.
BASELINE_REQUESTS_PER_DAY = 1_000
TRAFFIC_MULTIPLIER = 100
DAYS_PER_MONTH = 30

# --------------------------------------------------
# LOCAL HARDWARE ASSUMPTIONS
# --------------------------------------------------

# Exchange rate used to put everything in USD.
USD_PER_TND = 0.34

# Approximate PC purchase price, amortized
# over its lifetime.
PC_COST_TND = 1000.0
HARDWARE_LIFETIME_MONTHS = 36

# Assumed average power draw of the laptop under
# load (not measured) and household electricity
# price.
POWER_WATTS = 45
ELECTRICITY_TND_PER_KWH = 0.30

# Our time: one-off setup, then monthly upkeep
# (updates, restarts, monitoring).
SETUP_HOURS = 1.0
MAINTENANCE_HOURS_PER_MONTH = 2.0
TIME_VALUE_TND_PER_HOUR = 10.0


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def load_test_results():
    with open(RESULTS_FILE, "r", encoding="utf-8") as file:
        return [
            row
            for row in csv.DictReader(file)
            if row.get("split") == "test"
        ]


def is_answered(row):
    """
    True when the model actually returned an
    answer. Infrastructure errors (quota, network)
    have no token usage and must not lower the
    average cost per request.
    """

    return not row["raw_output"].startswith("ERROR:")


def tnd_to_usd(amount_tnd):
    return amount_tnd * USD_PER_TND


# --------------------------------------------------
# API COST
# --------------------------------------------------

def api_cost(rows, model, prices):
    answered = [
        row
        for row in rows
        if row["model"] == model and is_answered(row)
    ]

    if not answered:
        return None

    avg_input = statistics.mean(
        int(row["input_tokens"]) for row in answered
    )
    avg_output = statistics.mean(
        int(row["output_tokens"]) for row in answered
    )

    cost_per_request = (
        avg_input / 1_000_000 * prices["input"]
        + avg_output / 1_000_000 * prices["output"]
    )

    return {
        "answered_requests": len(answered),
        "avg_input_tokens": avg_input,
        "avg_output_tokens": avg_output,
        "cost_per_request_usd": cost_per_request,
    }


def api_monthly_cost(api, requests_per_month):
    return api["cost_per_request_usd"] * requests_per_month


# --------------------------------------------------
# LOCAL COST
# --------------------------------------------------

def local_capacity(rows):
    """
    Requests per hour one machine can serve,
    from the measured sequential latency.
    """

    latencies = [
        float(row["latency_ms"])
        for row in rows
        if row["model"] == LOCAL_MODEL and is_answered(row)
    ]

    if not latencies:
        return None

    mean_seconds = statistics.mean(latencies) / 1000

    return 3600 / mean_seconds


def machine_cost_per_month_usd():
    """
    Hardware amortization plus electricity for one
    machine running all month.
    """

    hardware = PC_COST_TND / HARDWARE_LIFETIME_MONTHS

    kwh = POWER_WATTS / 1000 * 24 * DAYS_PER_MONTH
    electricity = kwh * ELECTRICITY_TND_PER_KWH

    return tnd_to_usd(hardware + electricity)


def maintenance_per_month_usd():
    return tnd_to_usd(
        MAINTENANCE_HOURS_PER_MONTH
        * TIME_VALUE_TND_PER_HOUR
    )


def machines_needed(requests_per_month, requests_per_hour):
    capacity = requests_per_hour * 24 * DAYS_PER_MONTH

    return max(1, math.ceil(requests_per_month / capacity))


def local_monthly_cost(requests_per_month, requests_per_hour):
    machines = machines_needed(
        requests_per_month,
        requests_per_hour,
    )

    return (
        machines * machine_cost_per_month_usd()
        + maintenance_per_month_usd()
    )


def local_cost_per_1000_full_use(requests_per_hour):
    """
    Cost per 1k requests when the machine is busy
    100% of the time: hardware cost per hour
    divided by requests per hour.
    """

    hours_per_month = 24 * DAYS_PER_MONTH

    cost_per_hour = (
        machine_cost_per_month_usd()
        / hours_per_month
    )

    return cost_per_hour / requests_per_hour * 1000


# --------------------------------------------------
# BREAK-EVEN
# --------------------------------------------------

def break_even_requests_per_month(api, requests_per_hour):
    """
    Smallest monthly volume where the API costs as
    much as self-hosting. Self-hosting is a step
    function (one more machine when capacity runs
    out), so check each machine count in turn.

    Returns None when the API stays cheaper at any
    volume.
    """

    per_request = api["cost_per_request_usd"]

    capacity = requests_per_hour * 24 * DAYS_PER_MONTH

    local_per_request_full = (
        machine_cost_per_month_usd() / capacity
    )

    if per_request <= local_per_request_full:
        return None

    for machines in range(1, 100_000):
        fixed = (
            machines * machine_cost_per_month_usd()
            + maintenance_per_month_usd()
        )

        volume = fixed / per_request

        low = (machines - 1) * capacity
        high = machines * capacity

        if volume <= low:
            return low

        if volume <= high:
            return volume

    return None


# --------------------------------------------------
# OUTPUT
# --------------------------------------------------

def main():
    rows = load_test_results()

    baseline_month = BASELINE_REQUESTS_PER_DAY * DAYS_PER_MONTH
    scaled_month = baseline_month * TRAFFIC_MULTIPLIER

    requests_per_hour = local_capacity(rows)

    table = []

    print("=" * 70)
    print("PROJECT 0 - COST ANALYSIS (USD)")
    print("=" * 70)
    print(
        f"Baseline traffic: {BASELINE_REQUESTS_PER_DAY:,} requests/day "
        f"({baseline_month:,}/month)"
    )
    print(
        f"{TRAFFIC_MULTIPLIER}x traffic: "
        f"{BASELINE_REQUESTS_PER_DAY * TRAFFIC_MULTIPLIER:,} requests/day "
        f"({scaled_month:,}/month)"
    )

    for model, prices in API_PRICES.items():
        api = api_cost(rows, model, prices)

        print()
        print(model)

        if api is None:
            print("  No answered requests yet.")
            continue

        break_even = (
            break_even_requests_per_month(api, requests_per_hour)
            if requests_per_hour
            else None
        )

        cost_per_1000 = api["cost_per_request_usd"] * 1000

        print(f"  Answered requests used: {api['answered_requests']}")
        print(f"  Avg input tokens:  {api['avg_input_tokens']:.1f}")
        print(f"  Avg output tokens: {api['avg_output_tokens']:.1f}")
        print(f"  Cost / 1k requests: ${cost_per_1000:.4f}")
        print(
            f"  Monthly cost today: "
            f"${api_monthly_cost(api, baseline_month):.2f}"
        )
        print(
            f"  Monthly cost at {TRAFFIC_MULTIPLIER}x: "
            f"${api_monthly_cost(api, scaled_month):.2f}"
        )

        if break_even is None:
            print("  Break-even vs self-hosted: none (API always cheaper)")
        else:
            print(
                f"  Break-even vs self-hosted: "
                f"{break_even:,.0f} requests/month "
                f"({break_even / DAYS_PER_MONTH:,.0f}/day)"
            )

        table.append({
            "model": model,
            "cost_per_1000_usd": round(cost_per_1000, 4),
            "monthly_today_usd": round(
                api_monthly_cost(api, baseline_month), 2
            ),
            "monthly_100x_usd": round(
                api_monthly_cost(api, scaled_month), 2
            ),
            "machines_at_100x": "",
            "break_even_requests_per_month": (
                round(break_even) if break_even is not None else "none"
            ),
        })

    print()
    print(LOCAL_MODEL)

    if requests_per_hour:
        full_use_1000 = local_cost_per_1000_full_use(requests_per_hour)
        today = local_monthly_cost(baseline_month, requests_per_hour)
        scaled = local_monthly_cost(scaled_month, requests_per_hour)
        machines_scaled = machines_needed(scaled_month, requests_per_hour)

        print(f"  Measured throughput: {requests_per_hour:.0f} requests/hour")
        print(
            f"  Hardware + power per machine: "
            f"${machine_cost_per_month_usd():.2f}/month"
        )
        print(
            f"  Cost / 1k requests at full use (no time): "
            f"${full_use_1000:.4f}"
        )
        print(
            f"  Cost / 1k requests at baseline (with time): "
            f"${today / baseline_month * 1000:.4f}"
        )
        print(f"  Monthly cost today: ${today:.2f} (1 machine)")
        print(
            f"  Monthly cost at {TRAFFIC_MULTIPLIER}x: ${scaled:.2f} "
            f"({machines_scaled} machines)"
        )
        print(
            f"  One-off setup time: "
            f"${tnd_to_usd(SETUP_HOURS * TIME_VALUE_TND_PER_HOUR):.2f}"
        )

        table.append({
            "model": LOCAL_MODEL,
            "cost_per_1000_usd": round(today / baseline_month * 1000, 4),
            "monthly_today_usd": round(today, 2),
            "monthly_100x_usd": round(scaled, 2),
            "machines_at_100x": machines_scaled,
            "break_even_requests_per_month": "",
        })
    else:
        print("  No answered requests yet.")

    COST_FILE.parent.mkdir(exist_ok=True)

    with open(COST_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "model",
                "cost_per_1000_usd",
                "monthly_today_usd",
                "monthly_100x_usd",
                "machines_at_100x",
                "break_even_requests_per_month",
            ],
        )
        writer.writeheader()
        writer.writerows(table)

    print()
    print("ASSUMPTIONS")
    print(f"- 1 TND = {USD_PER_TND} USD")
    print(
        f"- PC: {PC_COST_TND:.0f} TND over "
        f"{HARDWARE_LIFETIME_MONTHS} months, running 24/7"
    )
    print(
        f"- Power: {POWER_WATTS} W (assumed, not measured) at "
        f"{ELECTRICITY_TND_PER_KWH} TND/kWh"
    )
    print(
        f"- Our time: {TIME_VALUE_TND_PER_HOUR:.0f} TND/hour, "
        f"{MAINTENANCE_HOURS_PER_MONTH:.0f} h/month upkeep"
    )
    print("- API prices are paid list prices; runs used free tiers.")
    print(f"Saved {COST_FILE}")


if __name__ == "__main__":
    main()
