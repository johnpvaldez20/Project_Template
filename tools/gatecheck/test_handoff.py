# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Tests for payloads that a person gives to the checker by file.

Run: python3 -m unittest discover -s tools/gatecheck -v
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

import gatecheck
import handoff
import repo_fixture

PLAN_KEYS = (
    "title",
    "summary",
    "lane",
    "subsystem_scope",
    "data_contracts",
    "verification_plan",
    "abstraction_audit",
    "contract_notes",
    "use_cases",
    "layer",
    "state_machines",
    "architecture_change",
)
BRANCH = "pkt/PKT-0001-item-record"
OWNER = {
    "agent_id": "owner-example",
    "role": "OWNER",
    "runtime": "LOCAL",
    "host": {"kind": "OWNER_MACHINE", "name": "owner-host"},
    "model": {"provider": "HUMAN", "name": "owner"},
}


class ReadPayloadTest(unittest.TestCase):
    def test_json_object(self):
        payloads, errors = handoff.read_payloads('\n {"gate": "PACKET"}\n')
        self.assertEqual((payloads, errors), ([{"gate": "PACKET"}], []))

    def test_fenced_blocks_in_a_comment(self):
        text = (
            "Verdict below.\n\n"
            "```json gate-payload\n{\"gate\": \"G1_PLANNING\"}\n```\n\n"
            "```json\n{\"not\": \"a payload\"}\n```\n\n"
            "```json gate-payload\n{\"gate\": \"G2_CODING\"}\n```\n"
        )
        payloads, errors = handoff.read_payloads(text)
        self.assertEqual([item["gate"] for item in payloads], ["G1_PLANNING", "G2_CODING"])
        self.assertEqual(errors, [])

    def test_windows_line_ends(self):
        text = "Text\r\n```json gate-payload\r\n{\"gate\": \"G3_QA_MERGE\"}\r\n```\r\n"
        payloads, errors = handoff.read_payloads(text)
        self.assertEqual((payloads, errors), ([{"gate": "G3_QA_MERGE"}], []))

    def test_text_without_a_payload(self):
        payloads, errors = handoff.read_payloads("A plan in prose.\n")
        self.assertEqual(payloads, [])
        self.assertIn("no json gate-payload block", errors[0])

    def test_block_that_is_not_json(self):
        payloads, errors = handoff.read_payloads("```json gate-payload\n{ nope\n```\n")
        self.assertEqual(payloads, [])
        self.assertIn("block 1 is not JSON", errors[0])

    def test_block_that_is_not_an_object(self):
        _payloads, errors = handoff.read_payloads("```json gate-payload\n[1]\n```\n")
        self.assertEqual(errors, ["block 1 is not a JSON object"])


class HandoffCase(repo_fixture.RepoCopyCase):
    """Real payloads for the example packet PKT-0001."""

    def setUp(self) -> None:
        super().setUp()
        _schemas, self.project = gatecheck.load_context(self.root)
        self.packet = repo_fixture.read_json(self.root, "docs/design/packets/PKT-0001.json")
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.box = Path(holder.name)
        self.count = 0

    def write(self, payload: dict) -> str:
        """Write one payload outside the repository copy. Return the file name."""
        self.count += 1
        path = self.box / f"payload-{self.count}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return str(path)

    def real(self, name: str) -> dict:
        payload = repo_fixture.read_json(self.root, f"docs/governance/examples/valid/{name}.json")
        payload = gatecheck.expand_placeholders(payload, self.project)
        payload = gatecheck.materialize_payload(payload, self.project)
        payload["packet_id"] = "PKT-0001"
        payload["github"]["branch"] = BRANCH
        return payload

    def gate1(self) -> dict:
        payload = self.real("gate1-pass")
        for key in PLAN_KEYS:
            payload[key] = copy.deepcopy(self.packet[key])
        return payload

    def gate2(self) -> dict:
        payload = self.real("gate2-pass")
        payload["diff_hygiene"]["files_modified"] = ["src/domain/item.md"]
        payload["gate1_verdict_url"] = self.gate1()["handoff_artifact"]["url"]
        return payload

    def gate3(self) -> dict:
        payload = self.real("gate3-merge-approved")
        payload["gate2_verdict_url"] = self.gate2()["handoff_artifact"]["url"]
        payload["test_integrity_audit"]["regression_test"]["name"] = "item_id_present_after_save"
        return payload

    def check(self, *payloads: dict) -> gatecheck.Report:
        return gatecheck.check_payload_files(self.root, [self.write(item) for item in payloads])

    def assert_payload_fails(self, fragment: str, *payloads: dict) -> None:
        failures = self.check(*payloads).failures
        self.assertTrue(
            any(fragment in line for line in failures),
            f"no failure contains {fragment!r}: {failures}",
        )


class PayloadFileTest(HandoffCase):
    def test_three_gates_of_one_packet_agree(self):
        report = self.check(self.gate1(), self.gate2(), self.gate3())
        self.assertTrue(report.is_clean(), str(report))
        self.assertIn("the payloads of each packet agree", report.passed)

    def test_example_with_a_token_is_not_a_real_payload(self):
        report = gatecheck.check_payload_files(
            self.root, [str(self.root / "docs/governance/examples/valid/gate1-pass.json")]
        )
        self.assertTrue(any("unexpanded placeholder" in line for line in report.failures))

    def test_payload_in_a_comment_text(self):
        text = "Gate 1.\n\n```json gate-payload\n" + json.dumps(self.gate1(), indent=2) + "\n```\n"
        report = gatecheck.check_payload_files(self.root, ["-"], stdin_text=text)
        self.assertTrue(report.is_clean(), str(report))

    def test_file_that_does_not_exist(self):
        report = gatecheck.check_payload_files(self.root, [str(self.root / "missing.json")])
        self.assertTrue(any("cannot read the file" in line for line in report.failures))

    def test_command_line_exit_code(self):
        good = self.write(self.gate1())
        bad = self.write(dict(self.gate1(), verdict="MAYBE"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gatecheck.main([str(self.root), "--payload", good]), 0)
            self.assertEqual(gatecheck.main([str(self.root), "--payload", bad]), 1)

    def test_worker_cannot_sign_its_own_gate1(self):
        payload = self.gate1()
        payload["provenance"]["author"] = copy.deepcopy(payload["provenance"]["worker"])
        self.assert_payload_fails("$/provenance/author/role: value is not in enum", payload)
        self.assert_payload_fails("author is the worker", payload)


class PacketComparisonTest(HandoffCase):
    def test_gate1_scope_must_equal_the_packet_scope(self):
        payload = self.gate1()
        payload["subsystem_scope"]["allowed_files"].append("src/domain/extra.md")
        self.assert_payload_fails("Gate 1 allowed_files differs from the packet file", payload)

    def test_gate1_tests_must_equal_the_packet_tests(self):
        payload = self.gate1()
        payload["verification_plan"]["regression_tests"].append(
            {"name": "one_more_test", "kind": "UNIT", "asserts": "One more rule holds here."}
        )
        self.assert_payload_fails("Gate 1 regression test names differs from the packet file", payload)

    def test_gate1_pass_needs_a_ready_packet(self):
        def block(packet):
            packet["status"] = "BLOCKED"
            packet["blocked_on"] = ["OQ-1"]

        repo_fixture.edit_json(self.root, "docs/design/packets/PKT-0001.json", block)
        self.assert_payload_fails("Gate 1 PASS on a packet file that is not READY", self.gate1())

    def test_gate1_must_state_the_size_waiver_of_the_packet(self):
        waiver = {"granted": True, "reason": "The files are one record and cannot merge alone."}
        repo_fixture.edit_json(
            self.root,
            "docs/design/packets/PKT-0001.json",
            lambda packet: packet.update(size_waiver=waiver),
        )
        self.assert_payload_fails("Gate 1 size_waiver differs from the packet file", self.gate1())
        payload = self.gate1()
        payload["size_waiver"] = dict(waiver)
        self.assertTrue(self.check(payload).is_clean())

    def test_gate1_reject_is_not_compared(self):
        payload = self.gate1()
        payload["verdict"] = "REJECT"
        payload["rejection_reasons"] = ["The plan lists a file that the packet does not need."]
        payload["subsystem_scope"]["allowed_files"].append("src/domain/extra.md")
        report = self.check(payload)
        self.assertTrue(report.is_clean(), str(report))

    def test_gate1_without_a_packet_file_says_so(self):
        payload = self.gate1()
        payload["packet_id"] = "PKT-0099"
        payload["github"]["branch"] = "pkt/PKT-0099-item-record"
        report = self.check(payload)
        self.assertTrue(report.is_clean(), str(report))
        self.assertTrue(any("No packet file exists to compare" in line for line in report.passed))

    def test_gate2_needs_the_packet_file(self):
        payload = self.gate2()
        payload["packet_id"] = "PKT-0099"
        payload["github"]["branch"] = "pkt/PKT-0099-item-record"
        self.assert_payload_fails("no packet file for PKT-0099", payload)

    def test_gate2_file_outside_the_packet_scope(self):
        payload = self.gate2()
        payload["diff_hygiene"]["files_modified"].append("src/domain/other.md")
        self.assert_payload_fails(
            "src/domain/other.md is outside the packet allowed_files", payload
        )

    def test_gate2_reject_can_name_the_out_of_scope_file(self):
        payload = self.gate2()
        payload["diff_hygiene"]["files_modified"].append("src/domain/other.md")
        payload["diff_hygiene"]["out_of_scope_files"] = ["src/domain/other.md"]
        payload["verdict"] = "REJECT_AND_REVERT"
        payload["violations"] = ["SCOPE_VIOLATION"]
        payload["overseer_critique"] = "The diff has a file that the plan does not list. Remove it."
        report = self.check(payload)
        self.assertTrue(report.is_clean(), str(report))

    def test_gate3_cannot_drop_the_regression_test_that_the_packet_requires(self):
        payload = self.gate3()
        payload["test_integrity_audit"]["regression_test"] = {
            "required": False,
            "reproduces_failure_without_patch": False,
        }
        self.assert_payload_fails(
            "the packet requires a regression test but regression_test.required is not true", payload
        )

    def test_gate3_regression_test_must_be_in_the_plan(self):
        payload = self.gate3()
        payload["test_integrity_audit"]["regression_test"]["name"] = "some_other_test"
        self.assert_payload_fails(
            "regression test some_other_test is not in the packet verification plan", payload
        )


class ChainTest(HandoffCase):
    def test_gate3_head_must_be_the_gate2_head(self):
        gate3 = self.gate3()
        for holder in (
            gate3["github"],
            gate3["ci_evidence"],
            gate3["test_integrity_audit"]["regression_test"]["green_run"],
        ):
            holder["head_sha"] = "c" * 40
        self.assert_payload_fails("Gate 3 head_sha differs from Gate 2", self.gate2(), gate3)

    def test_coder_does_not_qa_its_packet(self):
        gate3 = self.gate3()
        gate3["provenance"]["worker"]["agent_id"] = self.gate2()["provenance"]["worker"]["agent_id"]
        self.assert_payload_fails("The coder does not QA that packet", self.gate2(), gate3)

    def test_gate3_must_cite_the_gate2_verdict(self):
        gate3 = self.gate3()
        gate3["gate2_verdict_url"] = gate3["gate2_verdict_url"] + "9"
        self.assert_payload_fails("Gate 3 gate2_verdict_url is not the Gate 2", self.gate2(), gate3)

    def test_gate2_must_cite_the_gate1_verdict(self):
        gate2 = self.gate2()
        gate2["gate1_verdict_url"] = gate2["gate1_verdict_url"] + "9"
        self.assert_payload_fails("Gate 2 gate1_verdict_url is not the Gate 1", self.gate1(), gate2)

    def test_gate2_pass_needs_a_gate1_pass(self):
        gate1 = self.gate1()
        gate1["verdict"] = "REJECT"
        gate1["rejection_reasons"] = ["The plan does not name the type of the record."]
        self.assert_payload_fails("Gate 2 PASS needs a Gate 1 PASS", gate1, self.gate2())

    def test_gate3_approval_needs_a_gate2_pass(self):
        gate2 = self.gate2()
        gate2["verdict"] = "REJECT_AND_REVERT"
        gate2["violations"] = ["NOISY_DIFF"]
        gate2["overseer_critique"] = "The diff changes the format of lines that the plan does not name."
        self.assert_payload_fails("Gate 3 MERGE_APPROVED needs a Gate 2 PASS", gate2, self.gate3())

    def test_planner_does_not_code_its_plan(self):
        gate1 = self.gate1()
        self.assert_payload_fails(
            "The planner does not code that plan", gate1, self.coded_by_planner(gate1)
        )

    def test_gate1_can_let_the_planner_code(self):
        gate1 = self.gate1()
        gate1["planner_may_code"] = {
            "allowed": True,
            "reason": "The change is one line and no other coder is free.",
        }
        report = self.check(gate1, self.coded_by_planner(gate1))
        self.assertTrue(report.is_clean(), str(report))

    def test_permission_that_is_not_allowed_does_not_count(self):
        gate1 = self.gate1()
        gate1["planner_may_code"] = {
            "allowed": False,
            "reason": "The gatekeeper did not give the permission.",
        }
        self.assert_payload_fails(
            "The planner does not code that plan", gate1, self.coded_by_planner(gate1)
        )

    def test_planner_permission_needs_a_reason(self):
        gate1 = self.gate1()
        gate1["planner_may_code"] = {"allowed": True, "reason": "Short."}
        self.assert_payload_fails("$/planner_may_code/reason: shorter than 30", gate1)

    def test_gatekeeper_packet_has_one_agent_that_plans_and_codes(self):
        gate1, gate2 = self.gate1(), self.gate2()
        for payload in (gate1, gate2):
            payload["provenance"]["worker"] = copy.deepcopy(payload["provenance"]["author"])
            payload["provenance"]["author"] = copy.deepcopy(OWNER)
        report = self.check(gate1, gate2)
        self.assertTrue(report.is_clean(), str(report))

    def coded_by_planner(self, gate1: dict) -> dict:
        gate2 = self.gate2()
        gate2["provenance"]["worker"]["agent_id"] = gate1["provenance"]["worker"]["agent_id"]
        return gate2

    def test_one_branch_for_each_packet(self):
        gate3 = self.gate3()
        gate3["github"]["branch"] = "pkt/PKT-0001-other-branch"
        self.assert_payload_fails("the payloads name different branches", self.gate2(), gate3)


TESTS_HASH = "0f1e2d3c4b5a6978" * 4
OTHER_HASH = "f0e1d2c3b4a59687" * 4


class LockedChainTest(HandoffCase):
    """The packet names test_paths. Gate 3 approves the tests that Gate 1 judged."""

    def setUp(self) -> None:
        super().setUp()

        def lock(packet):
            packet["subsystem_scope"]["allowed_files"].append("src/domain/tests/")
            packet["verification_plan"]["test_paths"] = ["src/domain/tests/"]

        self.packet = repo_fixture.edit_json(self.root, "docs/design/packets/PKT-0001.json", lock)

    def gate1(self) -> dict:
        payload = super().gate1()
        author = copy.deepcopy(payload["provenance"]["worker"])
        author.update(agent_id="local-qa-01", role="QA")
        red = self.gate3_runs(self.real("gate3-merge-approved"))["red_run"]
        payload["tests"] = {"hash": TESTS_HASH, "red_run": red, "author": author}
        return payload

    def gate2(self) -> dict:
        payload = super().gate2()
        payload["diff_hygiene"]["files_modified"].append("src/domain/tests/item_test.md")
        return payload

    def gate3(self) -> dict:
        payload = super().gate3()
        for run in ("red_run", "green_run"):
            self.gate3_runs(payload)[run]["tests_hash"] = TESTS_HASH
        return payload

    @staticmethod
    def gate3_runs(payload: dict) -> dict:
        return payload["test_integrity_audit"]["regression_test"]

    def test_locked_chain_agrees(self):
        report = self.check(self.gate1(), self.gate2(), self.gate3())
        self.assertTrue(report.is_clean(), str(report))

    def test_gate1_test_paths_must_equal_the_packet(self):
        payload = self.gate1()
        payload["verification_plan"]["test_paths"] = ["src/domain/tests/item_test.md"]
        self.assert_payload_fails("Gate 1 test_paths differs from the packet file", payload)

    def test_gate3_hash_must_be_the_gate1_hash(self):
        gate3 = self.gate3()
        for run in ("red_run", "green_run"):
            self.gate3_runs(gate3)[run]["tests_hash"] = OTHER_HASH
        self.assert_payload_fails(
            "Gate 3 tests_hash differs from the Gate 1 tests hash", self.gate1(), self.gate2(), gate3
        )

    def test_gate3_red_run_must_be_the_gate1_red_run(self):
        gate3 = self.gate3()
        self.gate3_runs(gate3)["red_run"]["head_sha"] = "b" * 40
        self.assert_payload_fails(
            "Gate 3 red_run is not the red run that Gate 1 recorded", self.gate1(), gate3
        )

    def test_approval_of_a_locked_packet_needs_the_hash(self):
        self.assert_payload_fails(
            "the packet names test_paths but the Gate 3 payload records no tests_hash",
            HandoffCase.gate3(self),
        )

    def test_coder_does_not_write_the_locked_tests(self):
        gate1, gate2 = self.gate1(), self.gate2()
        gate2["provenance"]["worker"]["agent_id"] = gate1["tests"]["author"]["agent_id"]
        self.assert_payload_fails("The coder does not write the locked tests", gate1, gate2)

    def test_gatekeeper_packet_has_one_agent_for_the_tests_and_the_code(self):
        gate1, gate2 = self.gate1(), self.gate2()
        for payload in (gate1, gate2):
            payload["provenance"]["worker"] = copy.deepcopy(payload["provenance"]["author"])
            payload["provenance"]["author"] = copy.deepcopy(OWNER)
        gate1["tests"]["author"] = copy.deepcopy(gate1["provenance"]["worker"])
        report = self.check(gate1, gate2)
        self.assertTrue(report.is_clean(), str(report))


def model(letter: str) -> dict:
    return {"provider": "OTHER", "name": f"model-{letter}", "family": f"vendor-{letter}/model-{letter}"}


class IndependentChainTest(LockedChainTest):
    """policy.model_independence is true. The gatekeeper of the examples is a human."""

    def setUp(self) -> None:
        super().setUp()
        repo_fixture.edit_json(
            self.root,
            ".governance/project.json",
            lambda project: project["policy"].update(model_independence=True),
        )

    def gate1(self) -> dict:
        payload = super().gate1()
        payload["provenance"]["worker"]["model"] = model("b")
        payload["tests"]["author"]["model"] = model("b")
        return payload

    def gate2(self) -> dict:
        payload = super().gate2()
        payload["provenance"]["worker"]["model"] = model("c")
        return payload

    def gate3(self) -> dict:
        payload = super().gate3()
        payload["provenance"]["worker"]["model"] = model("b")
        return payload

    def test_chain_with_a_family_for_each_job_agrees(self):
        report = self.check(self.gate1(), self.gate2(), self.gate3())
        self.assertTrue(report.is_clean(), str(report))

    def test_gate3_judge_must_not_have_the_family_of_the_coder(self):
        gate3 = self.gate3()
        gate3["provenance"]["author"]["model"] = model("c")
        self.assert_payload_fails(
            "the Gate 3 author has the model family of the coder (vendor-c/model-c)",
            self.gate2(),
            gate3,
        )

    def test_test_author_must_not_have_the_family_of_the_coder(self):
        gate1 = self.gate1()
        gate1["tests"]["author"]["model"] = model("c")
        self.assert_payload_fails(
            "the test author has the model family of the coder (vendor-c/model-c)",
            gate1,
            self.gate2(),
        )

    def test_gatekeeper_packet_has_one_family_for_the_tests_and_the_code(self):
        gate1, gate2 = self.gate1(), self.gate2()
        for payload in (gate1, gate2):
            payload["provenance"]["worker"] = copy.deepcopy(payload["provenance"]["author"])
            payload["provenance"]["worker"]["model"] = model("a")
            payload["provenance"]["author"] = copy.deepcopy(OWNER)
        gate1["tests"]["author"] = copy.deepcopy(gate1["provenance"]["worker"])
        report = self.check(gate1, gate2)
        self.assertTrue(report.is_clean(), str(report))


class FleetChainTest(HandoffCase):
    """The lane of the coder must be a lane that can take the packet."""

    FLEET = {
        "gates": {"G1": "vendor-a/model-a", "G2": "vendor-b/model-b", "G3": "vendor-c/model-c"},
        "lanes": [
            {
                "id": "cloud-lane-01",
                "runtime": "CLOUD",
                "host_kind": "CURSOR_CLOUD",
                "family": "vendor-d/model-d",
                "provides": [],
            },
            {
                "id": "local-lane-01",
                "runtime": "LOCAL",
                "host_kind": "OWNER_MACHINE",
                "family": "vendor-e/model-e",
                "provides": ["DISPLAY"],
            },
        ],
    }

    def setUp(self) -> None:
        super().setUp()

        def seats(project):
            project["fleet"] = self.FLEET
            project["policy"]["model_independence"] = True

        repo_fixture.edit_json(self.root, ".governance/project.json", seats)

    def gate1(self) -> dict:
        payload = super().gate1()
        payload["provenance"]["author"]["model"] = model("a")
        payload["provenance"]["worker"]["model"] = model("b")
        return payload

    def gate2(self) -> dict:
        payload = super().gate2()
        payload["provenance"]["author"]["model"] = model("b")
        payload["provenance"]["worker"]["model"] = model("d")
        return payload

    def gate3(self) -> dict:
        payload = super().gate3()
        payload["provenance"]["author"]["model"] = model("c")
        payload["provenance"]["worker"]["model"] = model("b")
        payload["merge"]["merged_by"]["model"] = model("c")
        return payload

    def need_display(self) -> None:
        def lane(packet):
            packet["lane"] = {
                "runtime": "LOCAL",
                "reason": "The owner must look at the window on the owner machine.",
                "requires": ["DISPLAY"],
            }

        self.packet = repo_fixture.edit_json(self.root, "docs/design/packets/PKT-0001.json", lane)

    def on_local_lane(self, gate2: dict) -> dict:
        worker = gate2["provenance"]["worker"]
        worker.update(runtime="LOCAL", model=model("e"))
        worker["host"]["kind"] = "OWNER_MACHINE"
        return gate2

    def test_chain_of_a_fleet_agrees(self):
        report = self.check(self.gate1(), self.gate2(), self.gate3())
        self.assertTrue(report.is_clean(), str(report))

    def test_lane_of_the_coder_must_take_the_packet(self):
        self.need_display()
        self.assert_payload_fails(
            "the lane of the coder (cloud-lane-01) cannot take this packet", self.gate2()
        )

    def test_lane_that_provides_the_capability_passes(self):
        self.need_display()
        report = self.check(self.on_local_lane(self.gate2()))
        self.assertTrue(report.is_clean(), str(report))

    def test_packet_for_either_runtime_can_go_to_each_lane(self):
        def either(packet):
            packet["lane"]["runtime"] = "EITHER"

        repo_fixture.edit_json(self.root, "docs/design/packets/PKT-0001.json", either)
        self.assertTrue(self.check(self.gate2()).is_clean())
        self.assertTrue(self.check(self.on_local_lane(self.gate2())).is_clean())


class TimelineTest(HandoffCase):
    """The checker reads many verdicts of each gate as one timeline."""

    def stamp(self, payload: dict, produced_at: str, url_suffix: str) -> dict:
        payload["provenance"]["produced_at"] = produced_at
        payload["handoff_artifact"]["url"] = payload["handoff_artifact"]["url"] + url_suffix
        return payload

    def reject(self, review_round: int, next_step: str | None = None) -> dict:
        payload = self.gate2()
        payload["verdict"] = "REJECT_AND_REVERT"
        payload["violations"] = ["NOISY_DIFF"]
        payload["overseer_critique"] = (
            "The diff changes the format of lines that the plan does not name."
        )
        payload["review_round"] = review_round
        if next_step is not None:
            payload["next_step"] = next_step
        return payload

    def stale(self, review_round: int) -> dict:
        payload = self.gate2()
        payload["verdict"] = "REJECT_STALE_BASE"
        payload["github"]["merge_base_is_main_head"] = False
        payload["violations"] = ["STALE_BASE"]
        payload["overseer_critique"] = (
            "The pull request base is not the current main head. Rebase the same branch and push it."
        )
        payload["review_round"] = review_round
        return payload

    def later_pass(self, review_round: int, produced_at: str, url_suffix: str) -> dict:
        payload = self.stamp(self.gate2(), produced_at, url_suffix)
        payload["review_round"] = review_round
        return payload

    def test_reject_then_pass_in_the_next_round_agrees(self):
        gate1 = self.stamp(self.gate1(), "2026-11-28T18:00:00Z", "")
        reject = self.stamp(self.reject(1), "2026-11-28T19:00:00Z", "-r1")
        gate2 = self.later_pass(2, "2026-11-28T20:00:00Z", "-r2")
        gate3 = self.stamp(self.gate3(), "2026-11-28T21:00:00Z", "")
        gate3["gate2_verdict_url"] = gate2["handoff_artifact"]["url"]
        report = self.check(gate1, reject, gate2, gate3)
        self.assertTrue(report.is_clean(), str(report))

    def test_first_review_round_must_be_one(self):
        gate2 = self.gate2()
        gate2["review_round"] = 2
        self.assert_payload_fails("review_round 2 is not the timeline round 1", gate2)

    def test_reject_adds_one_to_the_next_round(self):
        reject = self.stamp(self.reject(1), "2026-11-28T19:00:00Z", "-r1")
        gate2 = self.later_pass(1, "2026-11-28T20:00:00Z", "-r2")
        self.assert_payload_fails("review_round 1 is not the timeline round 2", reject, gate2)

    def test_stale_base_is_not_a_round(self):
        stale = self.stamp(self.stale(1), "2026-11-28T19:00:00Z", "-stale")
        gate2 = self.later_pass(1, "2026-11-28T20:00:00Z", "-r1")
        report = self.check(self.gate1(), stale, gate2)
        self.assertTrue(report.is_clean(), str(report))

    def test_stale_base_must_not_add_a_round(self):
        stale = self.stamp(self.stale(1), "2026-11-28T19:00:00Z", "-stale")
        gate2 = self.later_pass(2, "2026-11-28T20:00:00Z", "-r2")
        self.assert_payload_fails("review_round 2 is not the timeline round 1", stale, gate2)

    def test_gate3_agrees_with_the_last_gate2_pass_on_its_head(self):
        first = self.stamp(self.gate2(), "2026-11-28T19:00:00Z", "-a")
        first["review_round"] = 1
        reject = self.stamp(self.reject(1), "2026-11-28T20:00:00Z", "-r1")
        second = self.later_pass(2, "2026-11-28T21:00:00Z", "-b")
        gate3 = self.stamp(self.gate3(), "2026-11-28T22:00:00Z", "")
        gate3["gate2_verdict_url"] = second["handoff_artifact"]["url"]
        report = self.check(self.gate1(), first, reject, second, gate3)
        self.assertTrue(report.is_clean(), str(report))

    def test_gate3_must_not_cite_an_earlier_gate2_pass(self):
        first = self.stamp(self.gate2(), "2026-11-28T19:00:00Z", "-a")
        first["review_round"] = 1
        reject = self.stamp(self.reject(1), "2026-11-28T20:00:00Z", "-r1")
        second = self.later_pass(2, "2026-11-28T21:00:00Z", "-b")
        gate3 = self.stamp(self.gate3(), "2026-11-28T22:00:00Z", "")
        gate3["gate2_verdict_url"] = first["handoff_artifact"]["url"]
        self.assert_payload_fails(
            "Gate 3 gate2_verdict_url is not the last Gate 2 PASS on its head SHA",
            first,
            reject,
            second,
            gate3,
        )

    def test_gate2_after_return_to_gate1_needs_a_new_gate1_pass(self):
        gate1 = self.stamp(self.gate1(), "2026-11-28T18:00:00Z", "")
        reject = self.stamp(self.reject(1, "RETURN_TO_GATE1"), "2026-11-28T19:00:00Z", "-r1")
        gate2 = self.later_pass(2, "2026-11-28T20:00:00Z", "-r2")
        self.assert_payload_fails(
            "After RETURN_TO_GATE1, a new Gate 1 PASS comes before the next Gate 2 verdict",
            gate1,
            reject,
            gate2,
        )

    def test_new_gate1_pass_after_return_to_gate1_permits_gate2(self):
        first = self.stamp(self.gate1(), "2026-11-28T18:00:00Z", "")
        reject = self.stamp(self.reject(1, "RETURN_TO_GATE1"), "2026-11-28T19:00:00Z", "-r1")
        second = self.stamp(self.gate1(), "2026-11-28T20:00:00Z", "-g1b")
        gate2 = self.later_pass(2, "2026-11-28T21:00:00Z", "-r2")
        gate2["gate1_verdict_url"] = second["handoff_artifact"]["url"]
        report = self.check(first, reject, second, gate2)
        self.assertTrue(report.is_clean(), str(report))


class ArchitectureApprovalTest(HandoffCase):
    """When a planner writes an architecture packet, the owner signs Gate 3."""

    def setUp(self) -> None:
        super().setUp()

        def permit(project):
            project["architecture"]["change_worker_roles"] = ["OWNER", "PLANNER"]

        def packet(value):
            value["architecture_change"] = True
            value["subsystem_scope"]["allowed_files"] = [
                "docs/design/ARCHITECTURE.md",
                "docs/design/packets/PKT-0001.json",
            ]
            value["layer"] = "domain"
            value["state_machines"] = []
            value["use_cases"] = ["UC-01"]

        repo_fixture.edit_json(self.root, ".governance/project.json", permit)
        self.packet = repo_fixture.edit_json(self.root, "docs/design/packets/PKT-0001.json", packet)
        _schemas, self.project = gatecheck.load_context(self.root)

    def gate1(self) -> dict:
        payload = super().gate1()
        payload["provenance"]["author"] = copy.deepcopy(OWNER)
        return payload

    def gate2(self) -> dict:
        payload = super().gate2()
        payload["provenance"]["worker"] = copy.deepcopy(self.gate1()["provenance"]["worker"])
        payload["diff_hygiene"]["files_modified"] = ["docs/design/ARCHITECTURE.md"]
        payload["diff_hygiene"]["touches_protected_paths"] = False
        return payload

    def gate3(self) -> dict:
        payload = super().gate3()
        payload["provenance"]["author"] = copy.deepcopy(OWNER)
        payload["merge"]["merged_by"] = copy.deepcopy(OWNER)
        return payload

    def test_owner_signs_gate3_of_a_planner_architecture_packet(self):
        report = self.check(self.gate1(), self.gate2(), self.gate3())
        self.assertTrue(report.is_clean(), str(report))

    def test_gatekeeper_must_not_approve_a_planner_architecture_packet(self):
        gate3 = super().gate3()
        self.assert_payload_fails(
            "the owner signs the Gate 3 approval of an architecture packet that a planner wrote",
            self.gate1(),
            self.gate2(),
            gate3,
        )


class UnlockedChainTest(HandoffCase):
    def test_hash_needs_test_paths_in_the_packet(self):
        gate3 = self.gate3()
        for run in ("red_run", "green_run"):
            gate3["test_integrity_audit"]["regression_test"][run]["tests_hash"] = TESTS_HASH
        self.assert_payload_fails(
            "the Gate 3 payload records a tests hash but the packet names no test_paths", gate3
        )


if __name__ == "__main__":
    unittest.main()
