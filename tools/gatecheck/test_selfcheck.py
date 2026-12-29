# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Tests that each checker function stays at or below the complexity limit.

Run: python3 -m unittest discover -s tools/gatecheck -v
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import complexity

ROOT = Path(__file__).resolve().parents[2]
CHECKER = Path(__file__).resolve().parent
PROJECT = ROOT / ".governance" / "project.json"


class ComplexitySelfcheckTest(unittest.TestCase):
    def test_count_starts_at_one_and_adds_each_decision(self):
        source = (
            "def sample(flag, items):\n"
            "    if flag and items:\n"
            "        return 1\n"
            "    return 0\n"
        )
        found = complexity.functions_in(source, "sample.py")
        self.assertEqual(found, [("sample.py", "sample", 3)])

    def test_each_checker_function_is_at_or_below_the_limit(self):
        project = json.loads(PROJECT.read_text(encoding="utf-8"))
        limit = project["policy"]["max_cyclomatic_complexity"]
        over = []
        for path in sorted(CHECKER.glob("*.py")):
            if path.name.startswith("test_"):
                continue
            source = path.read_text(encoding="utf-8")
            for relative, name, count in complexity.functions_in(source, path.name):
                if count > limit:
                    over.append(f"{relative}:{name} {count}")
        self.assertEqual(over, [], "functions above the complexity limit:\n" + "\n".join(over))
