# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Tests for the YAML subset of the workflows and the issue form.

Run: python3 -m unittest discover -s tools/gatecheck -v
"""

from __future__ import annotations

import unittest
from pathlib import Path

import yamlsubset

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / ".github" / "workflows" / "ci.yml"
FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / "work-packet.yml"


class YamlSubsetLoadTest(unittest.TestCase):
    def test_ci_workflow_of_this_repository_parses(self):
        data = yamlsubset.load(CI.read_text(encoding="utf-8"))
        self.assertEqual(data["name"], "ci")
        self.assertIn("pull_request", data["on"])
        self.assertEqual(data["on"]["push"]["branches"], ["main"])
        self.assertEqual(data["permissions"], {"contents": "read"})
        job = data["jobs"]["gate"]
        self.assertEqual(job["name"], "gate")
        self.assertEqual(job["timeout-minutes"], 10)
        names = [step["name"] for step in job["steps"]]
        self.assertEqual(names[0], "checkout")
        self.assertIn("scope", names)
        self.assertIn("test", names)
        setup = next(step for step in job["steps"] if step["name"] == "setup-python")
        self.assertEqual(setup["with"]["python-version"], "3.9\n3.x\n")
        checkout = job["steps"][0]
        self.assertEqual(checkout["with"]["fetch-depth"], 0)
        self.assertIs(checkout["with"]["persist-credentials"], False)

    def test_issue_form_of_this_repository_parses(self):
        data = yamlsubset.load(FORM.read_text(encoding="utf-8"))
        self.assertEqual(data["title"], "PKT-NNNN: <imperative title>")
        self.assertEqual(data["labels"], ["gate-1:pending"])
        layer = next(item for item in data["body"] if item.get("id") == "layer")
        self.assertEqual(
            layer["attributes"]["options"],
            ["domain", "application", "presentation", "infrastructure"],
        )
        self.assertIs(layer["validations"]["required"], True)

    def test_plain_mapping_and_nested_sequence(self):
        text = "name: ci\njobs:\n  gate:\n    steps:\n      - name: test\n        run: python3 test.py\n"
        data = yamlsubset.load(text)
        self.assertEqual(data["jobs"]["gate"]["steps"][0]["run"], "python3 test.py")

    def test_empty_value_is_null(self):
        data = yamlsubset.load("on:\n  pull_request:\n")
        self.assertIsNone(data["on"]["pull_request"])

    def test_flow_sequence_of_plain_and_quoted_scalars(self):
        data = yamlsubset.load('branches: [main]\nlabels: ["gate-1:pending"]\nempty: []\n')
        self.assertEqual(data["branches"], ["main"])
        self.assertEqual(data["labels"], ["gate-1:pending"])
        self.assertEqual(data["empty"], [])

    def test_comment_is_not_content(self):
        data = yamlsubset.load("name: ci  # the job\n# full line\nflag: false\n")
        self.assertEqual(data, {"name": "ci", "flag": False})

    def test_hash_in_a_quoted_scalar_stays(self):
        data = yamlsubset.load('title: "PKT #1"\n')
        self.assertEqual(data["title"], "PKT #1")

    def test_literal_block_keeps_the_lines(self):
        text = "value: |\n  first\n  second\n"
        self.assertEqual(yamlsubset.load(text)["value"], "first\nsecond\n")

    def test_key_on_stays_the_text_on(self):
        data = yamlsubset.load("on:\n  push:\n")
        self.assertEqual(list(data), ["on"])


class YamlSubsetRejectTest(unittest.TestCase):
    def assert_rejected(self, text: str, fragment: str) -> None:
        with self.assertRaises(yamlsubset.YamlSubsetError) as caught:
            yamlsubset.load(text)
        self.assertIn(fragment, str(caught.exception))

    def test_tab_indent_is_an_error(self):
        self.assert_rejected("name: ci\n\tjobs: {}\n", "tab")

    def test_anchor_is_an_error(self):
        self.assert_rejected("name: &base ci\n", "anchor")

    def test_alias_is_an_error(self):
        self.assert_rejected("name: *base\n", "alias")

    def test_tag_is_an_error(self):
        self.assert_rejected("name: !!str ci\n", "tag")

    def test_flow_mapping_is_an_error(self):
        self.assert_rejected("permissions: {contents: read}\n", "flow mapping")

    def test_folded_block_is_an_error(self):
        self.assert_rejected("value: >\n  text\n", "folded")

    def test_document_marker_is_an_error(self):
        self.assert_rejected("---\nname: ci\n", "document")

    def test_duplicate_key_is_an_error(self):
        self.assert_rejected("name: ci\nname: other\n", "duplicate")

    def test_text_after_the_document_is_an_error(self):
        self.assert_rejected("name: ci\n- leftover\n", "mapping key")
