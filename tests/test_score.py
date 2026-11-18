"""
Tests for the parser and scorer.

Run from the repository root:

    python -m unittest discover tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parent.parent / "src")
)

from score import (
    parse_answer,
    percentile_nearest_rank,
    score_answer,
)


class ParseAnswerTest(unittest.TestCase):

    def test_valid_answer(self):
        self.assertEqual(parse_answer("2500|mL"), (2500.0, "mL"))

    def test_surrounding_whitespace_is_ignored(self):
        self.assertEqual(parse_answer("  12.5 | kg \n"), (12.5, "kg"))

    def test_negative_value(self):
        self.assertEqual(parse_answer("-10|C"), (-10.0, "C"))

    def test_missing_separator(self):
        self.assertIsNone(parse_answer("2500 mL"))

    def test_too_many_separators(self):
        self.assertIsNone(parse_answer("2500|mL|extra"))

    def test_value_is_not_a_number(self):
        self.assertIsNone(parse_answer("two|kg"))

    def test_thousands_separator_is_rejected(self):
        # Real Llama output on item 57.
        self.assertIsNone(parse_answer("30,000|m2"))

    def test_empty_unit(self):
        self.assertIsNone(parse_answer("2500|"))

    def test_empty_output(self):
        self.assertIsNone(parse_answer(""))

    def test_extra_text_is_rejected(self):
        self.assertIsNone(parse_answer("The answer is 2500|mL"))


class ScoreAnswerTest(unittest.TestCase):

    def test_correct(self):
        self.assertTrue(score_answer("75000|mg", 75000, "mg"))

    def test_wrong_value(self):
        # Real Llama output on item 15.
        self.assertFalse(score_answer("7.5|mg", 75000, "mg"))

    def test_wrong_unit(self):
        self.assertFalse(score_answer("2500|ml", 2500, "mL"))

    def test_full_unit_name_is_wrong(self):
        self.assertFalse(score_answer("2500|milliliters", 2500, "mL"))

    def test_rounded_value_inside_tolerance(self):
        self.assertTrue(score_answer("3.33|m/s", 3.3333333333, "m/s"))

    def test_rounded_value_outside_tolerance(self):
        self.assertFalse(score_answer("3.3|m/s", 3.3333333333, "m/s"))

    def test_parse_error_is_wrong(self):
        self.assertFalse(score_answer("about 2 kg", 2, "kg"))


class PercentileTest(unittest.TestCase):

    def test_p95_of_20_values_is_the_19th(self):
        values = list(range(1, 21))
        self.assertEqual(percentile_nearest_rank(values, 0.95), 19)

    def test_p95_of_50_values_is_the_48th(self):
        values = list(range(1, 51))
        self.assertEqual(percentile_nearest_rank(values, 0.95), 48)

    def test_empty_list(self):
        self.assertEqual(percentile_nearest_rank([], 0.95), 0)


if __name__ == "__main__":
    unittest.main()
