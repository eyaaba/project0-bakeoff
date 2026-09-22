def parse_answer(output):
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

def score_answer(output, expected_value, expected_unit, tolerance=1e-6):
    parsed = parse_answer(output)

    if parsed is None:
        return False

    value, unit = parsed

    value_correct = abs(value - expected_value) <= tolerance
    unit_correct = unit == expected_unit

    return value_correct and unit_correct