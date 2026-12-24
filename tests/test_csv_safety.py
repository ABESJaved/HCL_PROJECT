from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "app"))

from csv_safety import spreadsheet_safe_cell  # noqa: E402


class CsvSafetyTests(unittest.TestCase):
    def test_formula_like_text_is_prefixed_for_spreadsheet_downloads(self) -> None:
        for value in ("=1+1", "+SUM(A1:A2)", "-1+2", "@SUM(A1:A2)", "  =1+1", "\t=1+1"):
            with self.subTest(value=value):
                self.assertEqual(spreadsheet_safe_cell(value), "'" + value)

    def test_plain_text_and_non_text_values_are_preserved(self) -> None:
        for value in ("EMP-101", "Academic Instruction", "", 125000, None):
            with self.subTest(value=value):
                self.assertEqual(spreadsheet_safe_cell(value), value)


if __name__ == "__main__":
    unittest.main()
