# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Tests for the count of verdicts in saved payloads.

Run: python3 -m unittest discover -s tools/gatecheck -v
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import gatecheck
import repo_fixture
import stats


def verdict(gate: str, value: str, role: str, model: dict, packet_id: str = "PKT-0001") -> dict:
    return {
        "gate": gate,
        "packet_id": packet_id,
        "verdict": value,
        "provenance": {"worker": {"agent_id": "worker-01", "role": role, "model": model}},
    }


FAMILY_C = {"provider": "OTHER", "name": "model-c", "family": "vendor-c/model-c"}
NO_FAMILY = {"provider": "XAI", "name": "grok-4.7"}


class SummaryTest(unittest.TestCase):
    def test_counts_each_gate_and_verdict(self):
        lines = stats.summary(
            [
                verdict("G2_CODING", "REJECT_AND_REVERT", "CODER", FAMILY_C),
                verdict("G2_CODING", "PASS", "CODER", FAMILY_C),
                verdict("G2_CODING", "PASS", "CODER", FAMILY_C, "PKT-0002"),
                verdict("G1_PLANNING", "PASS", "PLANNER", NO_FAMILY),
            ]
        )
        self.assertEqual(
            lines,
            [
                "payloads 4",
                "packets 2",
                "G1_PLANNING PASS 1",
                "G2_CODING PASS 2",
                "G2_CODING REJECT_AND_REVERT 1",
                "G1_PLANNING PLANNER XAI:grok-4.7 (no family): 1 verdicts, 0 not passed",
                "G2_CODING CODER vendor-c/model-c: 3 verdicts, 1 not passed",
                "revert_orders 0",
            ],
        )

    def test_merge_approval_is_a_pass(self):
        lines = stats.summary([verdict("G3_QA_MERGE", "MERGE_APPROVED", "QA", FAMILY_C)])
        self.assertIn("G3_QA_MERGE QA vendor-c/model-c: 1 verdicts, 0 not passed", lines)

    def test_counts_an_ordered_revert(self):
        payload = verdict("G3_QA_MERGE", "REJECT_TO_CODING", "QA", FAMILY_C)
        payload["blocking_defects"] = [{"code": "REVERT_ORDERED", "message": "The merge broke main."}]
        self.assertIn("revert_orders 1", stats.summary([payload]))

    def test_packet_file_is_not_a_verdict(self):
        lines = stats.summary([{"gate": "PACKET", "packet_id": "PKT-0001"}])
        self.assertEqual(lines, ["payloads 0", "packets 0", "revert_orders 0"])


class StatsCommandTest(repo_fixture.RepoCopyCase):
    CHAIN = "docs/governance/examples/chain/valid"

    def run_stats(self, *names: str) -> tuple[int, str]:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = gatecheck.main([str(self.root), "--stats", *names])
        return code, output.getvalue()

    def test_command_reads_payload_files(self):
        names = [str(self.root / self.CHAIN / f"{name}.json") for name in ("gate1-pass", "gate2-pass")]
        code, text = self.run_stats(*names)
        self.assertEqual(code, 0, text)
        self.assertIn("info  payloads 2", text)
        self.assertIn("info  G2_CODING CODER vendor-c/model-c: 1 verdicts, 0 not passed", text)

    def test_command_reads_comment_text_with_payload_blocks(self):
        payload = repo_fixture.read_json(self.root, f"{self.CHAIN}/gate2-pass.json")
        with tempfile.TemporaryDirectory() as holder:
            path = Path(holder) / "comments.txt"
            path.write_text(
                "Review.\n\n```json gate-payload\n" + json.dumps(payload) + "\n```\n", encoding="utf-8"
            )
            code, text = self.run_stats(str(path))
        self.assertEqual(code, 0, text)
        self.assertIn("info  G2_CODING PASS 1", text)

    def test_file_without_a_payload_fails(self):
        with tempfile.TemporaryDirectory() as holder:
            path = Path(holder) / "notes.txt"
            path.write_text("A plan in prose.\n", encoding="utf-8")
            code, text = self.run_stats(str(path))
        self.assertEqual(code, 1)
        self.assertIn("no json gate-payload block", text)


if __name__ == "__main__":
    unittest.main()
