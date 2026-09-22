# Dataset and Labeling Guide

## Task

The benchmark evaluates language models on unit-conversion word problems.

Each model receives a question and must return exactly:

VALUE|UNIT

Example:

Question:
Convert 2.5 liters to milliliters (mL).

Expected answer:

2500|mL

## Dataset

The dataset contains 60 manually created unit-conversion problems.

The problems cover:

- Length
- Mass
- Volume
- Time
- Temperature
- Speed
- Area
- Multi-step conversion problems

The dataset is stored in:

data/items.jsonl

Each item contains:

- `id`: unique question identifier
- `question`: natural-language problem
- `expected_value`: correct numeric answer
- `expected_unit`: required output unit

## Development and Test Split

The dataset is divided into:

- Development set: IDs 1-10
- Test set: IDs 11-60

The development set contains 10 items used while building and debugging the harness.

The test set contains 50 items used for the final model comparison.

The same 50 test items are presented to every model in the same order.

## Labeling Rules

Expected answers were calculated using standard unit-conversion formulas.

Examples:

- 1 kilometer = 1000 meters
- 1 meter = 100 centimeters
- 1 kilogram = 1000 grams
- 1 liter = 1000 milliliters
- 1 hour = 60 minutes
- 1 minute = 60 seconds
- km/h to m/s: divide by 3.6
- m/s to km/h: multiply by 3.6
- Celsius to Fahrenheit: F = C * 9/5 + 32
- Fahrenheit to Celsius: C = (F - 32) * 5/9
- 1 square meter = 10,000 square centimeters
- 1 square meter = 1,000,000 square millimeters

Multi-step problems were solved by first converting quantities to compatible units and then performing the required arithmetic.

## Output Format

The expected output format is strictly:

VALUE|UNIT

Examples:

2500|mL

12.5|kg

20|m/s

Units must use the exact symbol requested in the question.

## Automatic Scoring

A response is correct when:

1. It can be parsed as `VALUE|UNIT`.
2. The numeric value is within an absolute tolerance of 0.01 from the expected value.
3. The unit exactly matches the expected unit.

Malformed responses are counted as parse errors and incorrect.

Timeouts and refusals are also counted as incorrect and reported separately.

## Label Verification

All 60 labels were independently checked by two team members before the final benchmark was frozen.

For each item, reviewers verified the source quantity, requested unit, conversion formula, arithmetic, expected numeric value, and exact unit symbol.

Any disagreement was resolved before running the final evaluation.