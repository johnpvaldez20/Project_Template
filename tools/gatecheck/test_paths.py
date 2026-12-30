# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Tests for the one path rule and the packet directory.

Run: python3 -m unittest discover -s tools/gatecheck -v
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

import paths

CHECKER = Path(__file__).resolve().parent


class PathsTest(unittest.TestCase):
    def test_packet_directory_is_the_design_packets_path(self):
        self.assertEqual(paths.PACKETS_DIR, "docs/design/packets")

    def test_path_is_normal(self):
        for path in ("src/domain/item.md", "src/domain/", "README.md", ".github/workflows/ci.yml"):
            self.assertTrue(paths.path_is_normal(path), path)
        for path in ("src/../x", "./src", "src//x", "/src", "..", "", "/", "src/./x"):
            self.assertFalse(paths.path_is_normal(path), path)

    def test_other_modules_do_not_copy_the_path_rule_or_the_packet_directory(self):
        copies = []
        for path in sorted(CHECKER.glob("*.py")):
            if path.name in {"paths.py"} or path.name.startswith("test_"):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name == "path_is_normal":
                    copies.append(f"{path.name} defines path_is_normal")
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id == "PACKETS_DIR":
                            copies.append(f"{path.name} defines PACKETS_DIR")
        self.assertEqual(copies, [])
