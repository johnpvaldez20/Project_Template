# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Tests for the payload rules.

Each test changes one fact in a valid example. The checker must reject it.
Run: python3 -m unittest discover -s tools/gatecheck -v
"""

from __future__ import annotations

import copy
import unittest

import gatecheck
import paths
import payloadrules
import repo_fixture

OWNER = {
    "agent_id": "owner-example",
    "role": "OWNER",
    "runtime": "LOCAL",
    "host": {"kind": "OWNER_MACHINE", "name": "owner-host"},
    "model": {"provider": "HUMAN", "name": "owner"},
}


class ValidExampleTest(repo_fixture.ExampleCase):
    def test_each_valid_example_has_no_error(self):
        for name in (
            "gate1-pass",
            "gate1-reject-prose-plan",
            "gate1-reject-with-a-scope-decision",
            "gate2-pass",
            "gate2-reject-stale-base",
            "gate3-merge-approved",
            "gate3-reject-ci-missing",
            "gate3-reject-test-sabotage",
        ):
            self.assertEqual(self.errors(self.example(name)), [], name)

    def test_example_packet_has_no_error(self):
        self.assertEqual(self.errors(self.packet(), live=True), [])


class VersionTest(repo_fixture.ExampleCase):
    """An old payload stays valid. The schema accepts each version in its list."""

    def test_payload_of_the_first_version_stays_valid(self):
        payload = self.example("gate2-pass")
        self.assertEqual(payload["provenance"]["schema_version"], "2.0.0")
        self.assertEqual(self.errors(payload), [])

    def test_payload_of_the_current_version_is_valid(self):
        payload = self.example("gate2-pass")
        payload["provenance"]["schema_version"] = self.project["schema_version"]
        self.assertEqual(self.errors(payload), [])

    def test_version_outside_the_list_is_rejected(self):
        payload = self.example("gate2-pass")
        payload["provenance"]["schema_version"] = "1.0.0"
        self.assert_rejected(payload, "$/provenance/schema_version: value is not in enum")


class SignerTest(repo_fixture.ExampleCase):
    """A worker does not sign its own gate. A worker does not merge."""

    def test_gate1_needs_a_gatekeeper_or_owner_author(self):
        payload = self.example("gate1-pass")
        payload["provenance"]["author"]["role"] = "PLANNER"
        self.assert_rejected(payload, "$/provenance/author/role: value is not in enum")

    def test_gate2_needs_a_gatekeeper_or_owner_author(self):
        payload = self.example("gate2-pass")
        payload["provenance"]["author"]["role"] = "CODER"
        self.assert_rejected(payload, "$/provenance/author/role: value is not in enum")

    def test_gate3_needs_a_gatekeeper_or_owner_author(self):
        payload = self.example("gate3-merge-approved")
        payload["provenance"]["author"]["role"] = "QA"
        self.assert_rejected(payload, "$/provenance/author/role: value is not in enum")

    def test_worker_that_writes_a_verdict_gets_a_clear_message(self):
        payload = self.example("gate1-pass")
        payload["provenance"]["author"] = copy.deepcopy(payload["provenance"]["worker"])
        self.assert_rejected(payload, "Ask the gatekeeper for the verdict.")
        self.assert_rejected(payload, "author is the worker")

    def test_coder_cannot_approve_its_own_gate3(self):
        payload = self.example("gate3-merge-approved")
        payload["provenance"]["worker"]["role"] = "CODER"
        payload["provenance"]["author"] = copy.deepcopy(payload["provenance"]["worker"])
        self.assert_rejected(payload, "author is the worker")
        self.assert_rejected(payload, "$/provenance/author/role: value is not in enum")

    def test_author_cannot_be_the_worker_on_gate1(self):
        payload = self.example("gate1-pass")
        payload["provenance"]["worker"]["agent_id"] = payload["provenance"]["author"]["agent_id"]
        self.assert_rejected(payload, "author is the worker")

    def test_author_cannot_be_the_worker_on_gate2(self):
        payload = self.example("gate2-pass")
        payload["provenance"]["worker"]["agent_id"] = payload["provenance"]["author"]["agent_id"]
        self.assert_rejected(payload, "author is the worker")

    def test_packet_author_can_be_its_worker(self):
        packet = self.packet()
        self.assertEqual(
            packet["provenance"]["author"]["agent_id"], packet["provenance"]["worker"]["agent_id"]
        )
        self.assertEqual(self.errors(packet, live=True), [])

    def test_owner_can_sign_a_verdict(self):
        payload = self.example("gate2-pass")
        payload["provenance"]["author"] = copy.deepcopy(OWNER)
        self.assertEqual(self.errors(payload), [])

    def test_merger_cannot_be_the_worker(self):
        payload = self.example("gate3-merge-approved")
        payload["provenance"]["worker"]["agent_id"] = "owner-example"
        payload["merge"]["merged_by"] = copy.deepcopy(OWNER)
        self.assert_rejected(payload, "merged_by is the worker")

    def test_merger_with_gatekeeper_role_needs_a_gatekeeper_id(self):
        payload = self.example("gate3-merge-approved")
        payload["merge"]["merged_by"]["agent_id"] = "cursor-cloud-coder-01"
        self.assert_rejected(payload, "merged_by gatekeeper agent_id does not match")

    def test_owner_role_needs_an_owner_id(self):
        payload = self.example("gate2-pass")
        payload["provenance"]["author"] = copy.deepcopy(OWNER)
        payload["provenance"]["author"]["agent_id"] = "cursor-cloud-coder-02"
        self.assert_rejected(payload, "author owner agent_id does not match owner.agent_id_pattern")

    def test_local_run_agent_is_checked(self):
        payload = self.example("gate3-merge-approved")
        agent = copy.deepcopy(payload["provenance"]["worker"])
        agent["host"]["kind"] = "OWNER_MACHINE"
        payload["local_runs"] = [
            {
                "agent": agent,
                "command": "python3 -m unittest discover -s tools/gatecheck -v",
                "exit_code": 0,
                "advisory": True,
            }
        ]
        self.assert_rejected(payload, "local_runs[0] agent host kind OWNER_MACHINE does not match")


class ModelSettingsTest(repo_fixture.ExampleCase):
    def test_current_reasoning_effort_names_are_valid(self):
        for effort in ("none", "minimal", "low", "medium", "high", "xhigh", "max"):
            payload = self.example("gate2-pass")
            payload["provenance"]["worker"]["model"]["settings"]["reasoning_effort"] = effort
            self.assertEqual(self.errors(payload), [], effort)

    def test_unknown_reasoning_effort_is_rejected(self):
        payload = self.example("gate2-pass")
        payload["provenance"]["worker"]["model"]["settings"]["reasoning_effort"] = "extreme"
        self.assert_rejected(payload, "reasoning_effort: value is not in enum")


class ScopePathTest(repo_fixture.ExampleCase):
    def test_path_is_normal(self):
        for path in ("src/domain/item.md", "src/domain/", "README.md", ".github/workflows/ci.yml"):
            self.assertTrue(payloadrules.path_is_normal(path), path)
        for path in ("src/../x", "./src", "src//x", "/src", "..", "", "/", "src/./x"):
            self.assertFalse(payloadrules.path_is_normal(path), path)
        self.assertIs(payloadrules.path_is_normal, paths.path_is_normal)

    def test_dot_segments_cannot_hide_a_protected_path(self):
        packet = self.packet()
        packet["subsystem_scope"]["allowed_files"] = ["src/domain/../../.github/workflows/ci.yml"]
        self.assert_rejected(packet, "is not a normal repository path", live=True)

    def test_definition_path_must_be_normal(self):
        packet = self.packet()
        packet["data_contracts"]["definitions"][0]["path"] = "src/domain/../item.md"
        self.assert_rejected(packet, "definition path src/domain/../item.md", live=True)

    def test_worker_packet_cannot_list_the_checker(self):
        packet = self.packet()
        packet["subsystem_scope"]["allowed_files"] = ["tools/gatecheck/gatecheck.py"]
        self.assert_rejected(packet, "requires gatekeeper_packet true", live=True)

    def test_gatekeeper_packet_can_list_the_checker(self):
        packet = self.packet()
        packet["subsystem_scope"]["allowed_files"] = ["tools/gatecheck/gatecheck.py"]
        packet["gatekeeper_packet"] = True
        packet["provenance"]["worker"] = dict(OWNER)
        self.assertEqual(self.errors(packet, live=True), [])

    def test_gatekeeper_packet_needs_a_gatekeeper_or_owner_worker(self):
        packet = self.packet()
        packet["gatekeeper_packet"] = True
        self.assert_rejected(
            packet,
            "gatekeeper_packet true needs a worker with the role GATEKEEPER or OWNER",
            live=True,
        )

    def test_gatekeeper_packet_with_a_gatekeeper_worker_passes(self):
        packet = self.packet()
        packet["gatekeeper_packet"] = True
        packet["provenance"]["worker"] = {
            "agent_id": "overseer-linus-v1",
            "role": "GATEKEEPER",
            "runtime": "LOCAL",
            "host": {"kind": "OWNER_MACHINE", "name": "owner-host"},
            "model": {"provider": "HUMAN", "name": "gatekeeper"},
        }
        self.assertEqual(self.errors(packet, live=True), [])


class Gate2DiffTest(repo_fixture.ExampleCase):
    def test_protected_file_needs_the_flag(self):
        payload = self.example("gate2-pass")
        payload["diff_hygiene"]["files_modified"].append("tools/gatecheck/gatecheck.py")
        self.assert_rejected(payload, "names the protected path tools/gatecheck/gatecheck.py")

    def test_protected_flag_needs_a_gatekeeper_or_owner_worker(self):
        payload = self.example("gate2-pass")
        payload["diff_hygiene"]["files_modified"].append(".github/workflows/ci.yml")
        payload["diff_hygiene"]["touches_protected_paths"] = True
        self.assert_rejected(payload, "$/allOf2/provenance/worker/role: value is not in enum")

    def test_out_of_scope_file_must_be_a_modified_file(self):
        payload = self.example("gate2-reject-stale-base")
        payload["diff_hygiene"]["out_of_scope_files"] = ["src/other.md"]
        self.assert_rejected(payload, "out_of_scope_files names src/other.md")

    def test_diff_path_must_be_normal(self):
        payload = self.example("gate2-pass")
        payload["diff_hygiene"]["files_modified"] = ["docs/../.github/workflows/ci.yml"]
        self.assert_rejected(payload, "diff path docs/../.github/workflows/ci.yml")

    def test_complexity_limit_comes_from_the_project_file(self):
        payload = self.example("gate2-pass")
        limit = self.project["policy"]["max_cyclomatic_complexity"]
        payload["taste_metrics"]["max_cyclomatic_complexity"] = limit
        self.assertEqual(self.errors(payload), [])
        payload["taste_metrics"]["max_cyclomatic_complexity"] = limit + 1
        self.assert_rejected(payload, "is above the configured limit")


class Gate3EvidenceTest(repo_fixture.ExampleCase):
    def test_approval_must_record_each_test_counter(self):
        for counter in payloadrules.TEST_COUNTERS:
            payload = self.example("gate3-merge-approved")
            del payload["ci_evidence"]["checks"]["test"][counter]
            self.assert_rejected(payload, f"test must record {counter}")

    def test_approval_rejects_an_ignored_test(self):
        payload = self.example("gate3-merge-approved")
        payload["ci_evidence"]["checks"]["test"]["ignored_tests"] = 1
        self.assert_rejected(payload, "test ignored_tests is not 0")

    def test_approval_rejects_a_failed_test(self):
        payload = self.example("gate3-merge-approved")
        payload["ci_evidence"]["checks"]["test"]["failed_tests"] = 1
        self.assert_rejected(payload, "test failed_tests is not 0")

    def test_approval_needs_one_test(self):
        payload = self.example("gate3-merge-approved")
        payload["ci_evidence"]["checks"]["test"]["total_tests"] = 0
        self.assert_rejected(payload, "test total_tests is below 1")

    def test_red_run_and_green_run_are_two_commits(self):
        payload = self.example("gate3-merge-approved")
        runs = payload["test_integrity_audit"]["regression_test"]
        runs["red_run"]["head_sha"] = runs["green_run"]["head_sha"]
        self.assert_rejected(payload, "red_run and green_run name the same commit")

    def test_red_run_and_green_run_are_two_runs(self):
        payload = self.example("gate3-merge-approved")
        runs = payload["test_integrity_audit"]["regression_test"]
        runs["red_run"]["run_url"] = runs["green_run"]["run_url"]
        self.assert_rejected(payload, "red_run and green_run name the same CI run")

    def test_run_url_must_end_with_the_run_id(self):
        payload = self.example("gate3-merge-approved")
        payload["ci_evidence"]["run_id"] = 7
        self.assert_rejected(payload, "ci_evidence.run_url does not end with ci_evidence.run_id")

    def test_coverage_below_the_floor_needs_a_waiver(self):
        payload = self.example("gate3-merge-approved")
        payload["coverage"]["line_percentage"] = 0
        self.assert_rejected(payload, "coverage 0 is below the configured floor")
        payload["coverage"]["waiver"] = {
            "granted": True,
            "reason": "The owner accepts this result for one packet only.",
        }
        self.assertEqual(self.errors(payload), [])

    def test_ci_head_must_be_the_pull_request_head(self):
        payload = self.example("gate3-merge-approved")
        payload["ci_evidence"]["head_sha"] = "b" * 40
        self.assert_rejected(payload, "does not match github.head_sha")

    def test_short_sha_is_rejected(self):
        payload = self.example("gate3-merge-approved")
        payload["github"]["head_sha"] = "5e6d7c8"
        self.assert_rejected(payload, "$/github/head_sha: does not match pattern")


TESTS_HASH = "0f1e2d3c4b5a6978" * 4
OTHER_HASH = "f0e1d2c3b4a59687" * 4
LOCKED = {"policy": {"locked_tests": True}}


class LockedTestsCase(repo_fixture.ExampleCase):
    """Payloads of a packet that names test_paths."""

    def locked_gate1(self) -> dict:
        payload = self.example("gate1-pass")
        payload["subsystem_scope"]["allowed_files"].append("docs/design/tests/")
        payload["verification_plan"]["test_paths"] = ["docs/design/tests/"]
        author = copy.deepcopy(payload["provenance"]["worker"])
        author.update(agent_id="local-qa-01", role="QA")
        payload["tests"] = {
            "hash": TESTS_HASH,
            "red_run": {
                "head_sha": "a" * 40,
                "command": "python3 -m unittest discover -s tools/gatecheck -v",
                "exit_code": 1,
                "run_url": payload["handoff_artifact"]["url"].split("/issues/")[0]
                + "/actions/runs/1001",
            },
            "author": author,
        }
        return payload

    def locked_gate3(self) -> dict:
        payload = self.example("gate3-merge-approved")
        runs = payload["test_integrity_audit"]["regression_test"]
        runs["red_run"]["tests_hash"] = TESTS_HASH
        runs["green_run"]["tests_hash"] = TESTS_HASH
        return payload


class LockedPlanTest(LockedTestsCase):
    def test_gate1_pass_with_locked_tests_is_valid(self):
        self.assertEqual(self.errors(self.locked_gate1()), [])
        self.assertEqual(self.errors(self.locked_gate1(), values=LOCKED), [])

    def test_test_path_must_be_in_allowed_files(self):
        payload = self.locked_gate1()
        payload["verification_plan"]["test_paths"] = ["docs/other/tests/"]
        self.assert_rejected(payload, "test path docs/other/tests/ is not in allowed_files")

    def test_allowed_file_does_not_put_its_directory_in_scope(self):
        payload = self.locked_gate1()
        payload["subsystem_scope"]["allowed_files"][-1] = "docs/design/tests/item_test.md"
        self.assert_rejected(payload, "test path docs/design/tests/ is not in allowed_files")

    def test_test_path_can_be_one_file_in_an_allowed_directory(self):
        payload = self.locked_gate1()
        payload["verification_plan"]["test_paths"] = ["docs/design/tests/item_test.md"]
        self.assertEqual(self.errors(payload), [])

    def test_test_path_must_be_normal(self):
        payload = self.locked_gate1()
        payload["verification_plan"]["test_paths"] = ["docs/design/tests/../tests/"]
        self.assert_rejected(payload, "test path docs/design/tests/../tests/ is not a normal")

    def test_packet_test_path_must_be_in_allowed_files(self):
        packet = self.packet()
        packet["verification_plan"]["test_paths"] = ["src/domain/tests/"]
        self.assert_rejected(packet, "test path src/domain/tests/ is not in allowed_files", live=True)

    def test_gate1_pass_with_test_paths_needs_the_tests_block(self):
        payload = self.locked_gate1()
        del payload["tests"]
        self.assert_rejected(payload, "Gate 1 PASS names test_paths but has no tests block")

    def test_gate1_reject_can_come_before_the_tests(self):
        payload = self.example("gate1-reject-prose-plan")
        payload["subsystem_scope"]["allowed_files"].append("docs/design/tests/")
        payload["verification_plan"]["test_paths"] = ["docs/design/tests/"]
        self.assertEqual(self.errors(payload), [])

    def test_tests_block_needs_test_paths(self):
        payload = self.locked_gate1()
        del payload["verification_plan"]["test_paths"]
        self.assert_rejected(payload, "the tests block needs verification_plan.test_paths")

    def test_red_run_of_the_tests_must_fail(self):
        payload = self.locked_gate1()
        payload["tests"]["red_run"]["exit_code"] = 0
        self.assert_rejected(payload, "$/tests/red_run/exit_code: matched not schema")

    def test_tests_hash_must_be_a_sha256(self):
        payload = self.locked_gate1()
        payload["tests"]["hash"] = "0f1e2d3"
        self.assert_rejected(payload, "$/tests/hash: does not match pattern")

    def test_gatekeeper_does_not_judge_its_own_tests(self):
        payload = self.locked_gate1()
        payload["tests"]["author"] = copy.deepcopy(payload["provenance"]["author"])
        self.assert_rejected(payload, "author is the test author")

    def test_test_author_agent_is_checked(self):
        payload = self.locked_gate1()
        payload["tests"]["author"]["runtime"] = "CLOUD"
        self.assert_rejected(payload, "tests.author host kind OWNER_MACHINE does not match runtime CLOUD")

    def test_policy_requires_test_paths_on_a_gate1_pass(self):
        payload = self.example("gate1-pass")
        self.assertEqual(self.errors(payload), [])
        self.assert_rejected(
            payload, "policy.locked_tests requires verification_plan.test_paths", values=LOCKED
        )

    def test_policy_requires_test_paths_on_a_ready_packet(self):
        self.assert_rejected(
            self.packet(),
            "policy.locked_tests requires verification_plan.test_paths",
            live=True,
            values=LOCKED,
        )

    def test_policy_does_not_apply_to_a_reject(self):
        self.assertEqual(self.errors(self.example("gate1-reject-prose-plan"), values=LOCKED), [])


class LockedEvidenceTest(LockedTestsCase):
    def test_approval_with_one_hash_on_the_two_runs_is_valid(self):
        self.assertEqual(self.errors(self.locked_gate3()), [])
        self.assertEqual(self.errors(self.locked_gate3(), values=LOCKED), [])

    def test_green_run_must_have_the_hash_of_the_red_run(self):
        payload = self.locked_gate3()
        payload["test_integrity_audit"]["regression_test"]["green_run"]["tests_hash"] = OTHER_HASH
        self.assert_rejected(payload, "green_run.tests_hash differs from red_run.tests_hash")

    def test_each_run_must_record_the_hash(self):
        payload = self.locked_gate3()
        del payload["test_integrity_audit"]["regression_test"]["red_run"]["tests_hash"]
        self.assert_rejected(payload, "red_run and green_run must each record tests_hash")

    def test_policy_requires_the_hash_on_an_approval(self):
        payload = self.example("gate3-merge-approved")
        self.assertEqual(self.errors(payload), [])
        self.assert_rejected(
            payload, "policy.locked_tests requires tests_hash on red_run and on green_run", values=LOCKED
        )

    def test_reject_can_report_a_changed_test(self):
        payload = self.locked_gate3()
        payload["test_integrity_audit"]["regression_test"]["green_run"]["tests_hash"] = OTHER_HASH
        payload["verdict"] = "REJECT_TO_CODING"
        del payload["merge"]
        payload["blocking_defects"] = [
            {"code": "LOCKED_TEST_CHANGED", "message": "The tests hash of the green run is not the hash of the red run."}
        ]
        self.assertEqual(self.errors(payload, values=LOCKED), [])


class ScopeDecisionTest(repo_fixture.ExampleCase):
    """A Gate 1 REJECT can propose a cut of the plan as data."""

    def test_pass_cannot_carry_a_scope_decision(self):
        payload = self.example("gate1-pass")
        payload["scope_decision"] = self.example("gate1-reject-with-a-scope-decision")["scope_decision"]
        self.assert_rejected(payload, "$/allOf0: matched not schema")

    def test_scope_decision_needs_one_deferred_item(self):
        payload = self.example("gate1-reject-with-a-scope-decision")
        payload["scope_decision"]["defer"] = []
        self.assert_rejected(payload, "$/scope_decision/defer: fewer than 1 items")

    def test_deferred_item_needs_a_reason(self):
        payload = self.example("gate1-reject-with-a-scope-decision")
        del payload["scope_decision"]["defer"][0]["reason"]
        self.assert_rejected(payload, "$/scope_decision/defer/0: missing required property reason")

    def test_packet_of_an_example_can_defer_an_item_of_the_example_ledger(self):
        packet = self.example_packet()
        self.assertEqual(self.errors(packet), [])
        packet["deferred_items"].append("PKT-0999")
        self.assert_rejected(
            packet, "deferred item PKT-0999 is not in the ledger and is not a packet file"
        )

    def example_packet(self) -> dict:
        payload = repo_fixture.read_json(self.root, "docs/governance/examples/chain/valid/packet.json")
        return gatecheck.expand_placeholders(payload, self.context)


def limits(max_files, max_changed_lines=None) -> dict:
    return {
        "policy": {
            "packet_limits": {"max_files": max_files, "max_changed_lines": max_changed_lines}
        }
    }


WAIVER = {"granted": True, "reason": "The three files are one record and cannot merge alone."}


class SizeLimitTest(repo_fixture.ExampleCase):
    """A final plan lists no more files than the limit of the project file."""

    def plan(self, name: str, count: int) -> dict:
        payload = self.example(name)
        payload["subsystem_scope"]["allowed_files"] = [
            f"docs/design/item-{number}.md" for number in range(1, count + 1)
        ]
        for definition in payload["data_contracts"]["definitions"]:
            definition["path"] = "docs/design/item-1.md"
        return payload

    def test_plan_above_the_file_limit_is_rejected(self):
        self.assert_rejected(
            self.plan("gate1-pass", 3),
            "allowed_files has 3 entries. policy.packet_limits.max_files is 2.",
            values=limits(2),
        )

    def test_plan_at_the_file_limit_passes(self):
        self.assertEqual(self.errors(self.plan("gate1-pass", 2), values=limits(2)), [])

    def test_waiver_with_a_reason_lets_a_large_plan_pass(self):
        payload = self.plan("gate1-pass", 3)
        payload["size_waiver"] = dict(WAIVER)
        self.assertEqual(self.errors(payload, values=limits(2)), [])

    def test_waiver_that_is_not_granted_does_not_count(self):
        payload = self.plan("gate1-pass", 3)
        payload["size_waiver"] = dict(WAIVER, granted=False)
        self.assert_rejected(payload, "allowed_files has 3 entries", values=limits(2))

    def test_waiver_needs_a_reason(self):
        payload = self.plan("gate1-pass", 3)
        payload["size_waiver"] = {"granted": True, "reason": "Large."}
        self.assert_rejected(payload, "$/size_waiver/reason: shorter than 30")

    def test_limit_that_is_null_is_no_limit(self):
        self.assertEqual(self.errors(self.plan("gate1-pass", 9), values=limits(None)), [])

    def test_project_without_limits_has_no_size_rule(self):
        self.assertEqual(self.errors(self.plan("gate1-pass", 9)), [])

    def test_limit_applies_to_a_final_plan_only(self):
        payload = self.plan("gate1-reject-prose-plan", 3)
        self.assertEqual(self.errors(payload, values=limits(2)), [])

    def test_limit_applies_to_a_ready_packet(self):
        packet = self.packet()
        packet["subsystem_scope"]["allowed_files"] = ["src/domain/a.md", "src/domain/b.md"]
        packet["data_contracts"]["definitions"][0]["path"] = "src/domain/a.md"
        self.assert_rejected(packet, "allowed_files has 2 entries", live=True, values=limits(1))

    def test_file_limit_does_not_count_test_paths(self):
        payload = self.plan("gate1-pass", 2)
        payload["subsystem_scope"]["allowed_files"].append("docs/design/tests/")
        payload["verification_plan"]["test_paths"] = ["docs/design/tests/"]
        payload["tests"] = {
            "hash": "0f1e2d3c4b5a6978" * 4,
            "red_run": {
                "head_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                "command": "python3 -m unittest discover -s tools/gatecheck -v",
                "exit_code": 1,
                "run_url": "https://github.com/replace-me/project/actions/runs/1",
            },
            "author": {
                "agent_id": "qa-example-01",
                "role": "QA",
                "runtime": "CLOUD",
                "host": {"kind": "CURSOR_CLOUD", "name": "worker-host"},
                "model": {"provider": "OTHER", "name": "qa"},
            },
        }
        self.assertEqual(self.errors(payload, values=limits(2)), [])

    def test_directory_entry_outside_test_paths_fails_when_max_files_is_set(self):
        payload = self.plan("gate1-pass", 1)
        payload["subsystem_scope"]["allowed_files"] = ["docs/design/"]
        payload["data_contracts"]["definitions"][0]["path"] = "docs/design/item-1.md"
        self.assert_rejected(
            payload,
            "allowed_files names the directory docs/design/ outside test_paths",
            values=limits(2),
        )


ENGINES = {"hosts": {"local_engines": ["LLAMA_CPP"]}}


class EngineTest(repo_fixture.ExampleCase):
    """An engine in hosts.local_engines runs only on the owner machine."""

    def coded_with(self, engine: str, local: bool) -> dict:
        payload = self.example("gate2-pass")
        worker = payload["provenance"]["worker"]
        worker["model"] = {"provider": "OTHER", "name": "model-c", "engine": engine}
        if local:
            worker["runtime"] = "LOCAL"
            worker["host"]["kind"] = "OWNER_MACHINE"
        return payload

    def test_local_engine_outside_local_runtime_is_rejected(self):
        self.assert_rejected(
            self.coded_with("LLAMA_CPP", local=False),
            "worker names the local engine LLAMA_CPP outside LOCAL runtime",
            values=ENGINES,
        )

    def test_local_engine_on_the_owner_machine_passes(self):
        self.assertEqual(self.errors(self.coded_with("LLAMA_CPP", local=True), values=ENGINES), [])

    def test_engine_that_is_not_in_the_list_can_run_in_the_cloud(self):
        self.assertEqual(self.errors(self.coded_with("OTHER_ENGINE", local=False), values=ENGINES), [])

    def test_project_without_the_list_has_no_engine_rule(self):
        self.assertEqual(self.errors(self.coded_with("LLAMA_CPP", local=False)), [])

    def test_engine_name_is_upper_case(self):
        self.assert_rejected(
            self.coded_with("llama_cpp", local=True),
            "$/provenance/worker/model/engine: does not match pattern",
        )

    def test_template_lists_its_local_engines(self):
        self.assertIn("LLAMA_CPP", self.project["hosts"]["local_engines"])


INDEPENDENT = {"policy": {"model_independence": True}}


def model(letter: str) -> dict:
    return {"provider": "OTHER", "name": f"model-{letter}", "family": f"vendor-{letter}/model-{letter}"}


class IndependenceTest(LockedTestsCase):
    """No model family judges its own work. The project file turns the rule on."""

    def judged_by_models(self, payload: dict, author: str, worker: str) -> dict:
        payload["provenance"]["author"]["model"] = model(author)
        payload["provenance"]["worker"]["model"] = model(worker)
        return payload

    def test_rule_is_off_when_the_project_file_does_not_set_it(self):
        payload = self.judged_by_models(self.example("gate2-pass"), "a", "a")
        self.assertEqual(self.errors(payload), [])

    def test_judge_must_not_have_the_family_of_the_coder(self):
        payload = self.judged_by_models(self.example("gate2-pass"), "a", "a")
        self.assert_rejected(
            payload,
            "author and worker have the model family vendor-a/model-a. "
            "A model family does not judge its own work.",
            values=INDEPENDENT,
        )

    def test_two_families_pass(self):
        payload = self.judged_by_models(self.example("gate2-pass"), "a", "b")
        self.assertEqual(self.errors(payload, values=INDEPENDENT), [])

    def test_human_judge_has_no_family(self):
        payload = self.example("gate2-pass")
        self.assertEqual(payload["provenance"]["author"]["model"]["provider"], "HUMAN")
        payload["provenance"]["worker"]["model"] = model("a")
        self.assertEqual(self.errors(payload, values=INDEPENDENT), [])

    def test_worker_must_declare_its_family(self):
        payload = self.example("gate2-pass")
        self.assertNotIn("family", payload["provenance"]["worker"]["model"])
        self.assert_rejected(
            payload, "policy.model_independence needs model.family on worker", values=INDEPENDENT
        )

    def test_judge_that_is_a_model_must_declare_its_family(self):
        payload = self.judged_by_models(self.example("gate2-pass"), "a", "b")
        del payload["provenance"]["author"]["model"]["family"]
        self.assert_rejected(
            payload, "policy.model_independence needs model.family on author", values=INDEPENDENT
        )

    def test_gate1_judge_must_not_have_the_family_of_the_planner(self):
        payload = self.judged_by_models(self.example("gate1-pass"), "a", "a")
        self.assert_rejected(payload, "author and worker have the model family", values=INDEPENDENT)

    def test_gate1_judge_must_not_have_the_family_of_the_test_author(self):
        payload = self.judged_by_models(self.locked_gate1(), "a", "b")
        payload["tests"]["author"]["model"] = model("a")
        self.assert_rejected(
            payload, "author and tests.author have the model family", values=INDEPENDENT
        )
        payload["tests"]["author"]["model"] = model("b")
        self.assertEqual(self.errors(payload, values=INDEPENDENT), [])

    def test_test_author_must_declare_its_family(self):
        payload = self.judged_by_models(self.locked_gate1(), "a", "b")
        self.assert_rejected(
            payload, "policy.model_independence needs model.family on tests.author", values=INDEPENDENT
        )

    def test_gate3_judge_of_tests_that_gate1_did_not_judge(self):
        payload = self.judged_by_models(self.example("gate3-merge-approved"), "a", "a")
        self.assert_rejected(payload, "author and worker have the model family", values=INDEPENDENT)

    def test_gate3_judge_can_have_the_family_of_the_author_of_locked_tests(self):
        payload = self.judged_by_models(self.locked_gate3(), "a", "a")
        self.assertEqual(self.errors(payload, values=INDEPENDENT), [])

    def test_family_is_lower_case(self):
        payload = self.judged_by_models(self.example("gate2-pass"), "a", "b")
        payload["provenance"]["worker"]["model"]["family"] = "Vendor-B/Model-B"
        self.assert_rejected(payload, "$/provenance/worker/model/family: does not match pattern")


ROUNDS = {"policy": {"gate2_round_limit": 2}}


class RoundLimitTest(repo_fixture.ExampleCase):
    """At the round limit, a Gate 2 reject moves the packet or returns it to Gate 1."""

    def rejected(self, review_round=None, next_step=None) -> dict:
        payload = self.example("gate2-pass")
        payload["verdict"] = "REJECT_AND_REVERT"
        payload["violations"] = ["NOISY_DIFF"]
        payload["overseer_critique"] = "The diff changes the format of lines that the plan does not name."
        if review_round is not None:
            payload["review_round"] = review_round
        if next_step is not None:
            payload["next_step"] = next_step
        return payload

    def test_reject_below_the_limit_needs_no_next_step(self):
        self.assertEqual(self.errors(self.rejected(1), values=ROUNDS), [])

    def test_reject_at_the_limit_needs_a_next_step(self):
        self.assert_rejected(
            self.rejected(2),
            "review_round 2 is at policy.gate2_round_limit 2. "
            "Set next_step to MOVE_LANE or RETURN_TO_GATE1.",
            values=ROUNDS,
        )

    def test_reject_at_the_limit_cannot_stay_in_its_lane(self):
        self.assert_rejected(
            self.rejected(3, "SAME_LANE"), "Set next_step to MOVE_LANE or RETURN_TO_GATE1", values=ROUNDS
        )

    def test_reject_at_the_limit_can_move_the_packet_or_return_it(self):
        for step in ("MOVE_LANE", "RETURN_TO_GATE1"):
            self.assertEqual(self.errors(self.rejected(2, step), values=ROUNDS), [], step)

    def test_gatekeeper_can_move_a_packet_before_the_limit(self):
        self.assertEqual(self.errors(self.rejected(1, "MOVE_LANE"), values=ROUNDS), [])

    def test_reject_must_record_its_round(self):
        self.assert_rejected(
            self.rejected(),
            "policy.gate2_round_limit needs review_round on a Gate 2 REJECT_AND_REVERT",
            values=ROUNDS,
        )

    def test_project_without_the_limit_has_no_round_rule(self):
        self.assertEqual(self.errors(self.rejected()), [])
        self.assertEqual(self.errors(self.rejected(9)), [])

    def test_stale_base_is_not_a_review_round(self):
        self.assertEqual(self.errors(self.example("gate2-reject-stale-base"), values=ROUNDS), [])

    def test_pass_has_no_next_step(self):
        payload = self.example("gate2-pass")
        payload["review_round"] = 2
        self.assertEqual(self.errors(payload, values=ROUNDS), [])
        payload["next_step"] = "MOVE_LANE"
        self.assert_rejected(payload, "$/allOf0: matched not schema")

    def test_round_is_one_or_more(self):
        self.assert_rejected(self.rejected(0), "$/review_round: below minimum")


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
    "router": {"runtime": "LOCAL", "family": "vendor-e/model-e"},
}
SEATED = {"policy": {"model_independence": True}, "fleet": FLEET}


class FleetSeatTest(LockedTestsCase):
    """With a fleet, the author of a verdict has the model family of its seat."""

    def seated(self, name: str, author: str, worker: str) -> dict:
        payload = self.locked_gate1() if name == "gate1" else self.example(name)
        payload["provenance"]["author"]["model"] = model(author)
        payload["provenance"]["worker"]["model"] = model(worker)
        if "tests" in payload:
            payload["tests"]["author"]["model"] = model("c")
        return payload

    def test_author_with_the_family_of_its_seat_passes(self):
        self.assertEqual(self.errors(self.seated("gate1", "a", "b"), values=SEATED), [])
        self.assertEqual(self.errors(self.seated("gate2-pass", "b", "d"), values=SEATED), [])
        self.assertEqual(self.errors(self.seated("gate3-merge-approved", "c", "b"), values=SEATED), [])

    def test_author_with_another_family_is_rejected(self):
        self.assert_rejected(
            self.seated("gate2-pass", "a", "d"),
            "the author of this verdict must have the model family vendor-b/model-b",
            values=SEATED,
        )

    def test_gate1_author_must_have_the_gate1_seat(self):
        self.assert_rejected(
            self.seated("gate1", "c", "b"),
            "the author of this verdict must have the model family vendor-a/model-a",
            values=SEATED,
        )

    def test_human_gatekeeper_does_not_hold_a_seat(self):
        payload = self.example("gate2-pass")
        payload["provenance"]["worker"]["model"] = model("d")
        self.assert_rejected(
            payload, "the author of this verdict must have the model family vendor-b/model-b", values=SEATED
        )

    def test_owner_can_sign_in_place_of_a_seat(self):
        payload = self.seated("gate2-pass", "b", "d")
        payload["provenance"]["author"] = copy.deepcopy(OWNER)
        self.assertEqual(self.errors(payload, values=SEATED), [])

    def test_coder_must_agree_with_a_lane(self):
        self.assert_rejected(
            self.seated("gate2-pass", "b", "x"),
            "the Gate 2 worker agrees with no lane in fleet.lanes",
            values=SEATED,
        )

    def test_coder_with_the_family_of_a_gate_agrees_with_no_lane(self):
        self.assert_rejected(
            self.seated("gate2-pass", "b", "c"),
            "the Gate 2 worker agrees with no lane in fleet.lanes",
            values=SEATED,
        )

    def test_coder_on_a_host_that_is_not_its_lane_is_rejected(self):
        payload = self.seated("gate2-pass", "b", "d")
        payload["provenance"]["worker"]["runtime"] = "LOCAL"
        payload["provenance"]["worker"]["host"]["kind"] = "OWNER_MACHINE"
        self.assert_rejected(payload, "the Gate 2 worker agrees with no lane", values=SEATED)

    def test_coder_on_the_local_lane_passes(self):
        payload = self.seated("gate2-pass", "b", "e")
        payload["provenance"]["worker"]["runtime"] = "LOCAL"
        payload["provenance"]["worker"]["host"]["kind"] = "OWNER_MACHINE"
        self.assertEqual(self.errors(payload, values=SEATED), [])

    def test_gatekeeper_packet_has_no_coder_lane(self):
        payload = self.seated("gate2-pass", "b", "b")
        payload["provenance"]["worker"].update(agent_id="overseer-linus-v1", role="GATEKEEPER")
        payload["provenance"]["author"] = copy.deepcopy(OWNER)
        self.assertEqual(self.errors(payload, values=SEATED), [])

    def test_planner_of_gate1_has_the_planner_family(self):
        values = {
            "policy": {"model_independence": True},
            "fleet": dict(FLEET, planner="vendor-f/model-f", qa="vendor-g/model-g"),
        }
        payload = self.seated("gate1", "a", "f")
        payload["tests"]["author"]["model"] = model("g")
        self.assertEqual(self.errors(payload, values=values), [])
        payload["provenance"]["worker"]["model"] = model("b")
        self.assert_rejected(
            payload, "the planner of Gate 1 must have the model family vendor-f/model-f", values=values
        )

    def test_test_author_has_the_qa_family(self):
        values = {
            "policy": {"model_independence": True},
            "fleet": dict(FLEET, planner="vendor-f/model-f", qa="vendor-g/model-g"),
        }
        payload = self.seated("gate1", "a", "f")
        payload["tests"]["author"]["model"] = model("c")
        self.assert_rejected(
            payload, "the test author must have the model family vendor-g/model-g", values=values
        )

    def test_qa_worker_of_gate3_has_the_qa_family(self):
        values = {
            "policy": {"model_independence": True},
            "fleet": dict(FLEET, planner="vendor-f/model-f", qa="vendor-g/model-g"),
        }
        payload = self.seated("gate3-merge-approved", "c", "g")
        self.assertEqual(self.errors(payload, values=values), [])
        payload["provenance"]["worker"]["model"] = model("b")
        self.assert_rejected(
            payload, "the QA worker must have the model family vendor-g/model-g", values=values
        )

    def test_lane_takes_a_packet_by_runtime_and_capability(self):
        cloud, local = FLEET["lanes"]
        self.assertTrue(payloadrules.lane_permits(cloud, {"runtime": "CLOUD", "requires": ["NONE"]}))
        self.assertTrue(payloadrules.lane_permits(cloud, {"runtime": "EITHER", "requires": []}))
        self.assertFalse(payloadrules.lane_permits(cloud, {"runtime": "LOCAL", "requires": ["NONE"]}))
        self.assertFalse(payloadrules.lane_permits(cloud, {"runtime": "EITHER", "requires": ["DISPLAY"]}))
        self.assertTrue(payloadrules.lane_permits(local, {"runtime": "LOCAL", "requires": ["DISPLAY"]}))
        self.assertFalse(payloadrules.lane_permits(local, {"runtime": "LOCAL", "requires": ["OWNER_EYES"]}))


PLANNER_CHANGE = {"architecture": {"change_worker_roles": ["OWNER", "PLANNER"]}}


class ArchitectureRoleTest(repo_fixture.ExampleCase):
    """architecture.change_worker_roles names who can write an architecture packet."""

    def architecture_packet(self, role: str = "PLANNER") -> dict:
        packet = repo_fixture.read_json(
            self.root, "docs/governance/examples/invalid/packet-architecture-change-by-planner.json"
        )
        packet = gatecheck.expand_placeholders(packet, self.context)
        if role == "OWNER":
            packet["provenance"]["worker"] = copy.deepcopy(OWNER)
            packet["provenance"]["author"] = copy.deepcopy(OWNER)
        return packet

    def test_default_roles_keep_owner_only(self):
        self.assert_rejected(
            self.architecture_packet(),
            "an architecture change packet requires worker role OWNER",
        )

    def test_planner_can_write_an_architecture_packet_when_the_list_permits_it(self):
        self.assertEqual(self.errors(self.architecture_packet(), values=PLANNER_CHANGE), [])

    def test_coder_cannot_write_an_architecture_packet(self):
        packet = self.architecture_packet()
        packet["provenance"]["worker"]["role"] = "CODER"
        packet["provenance"]["worker"]["agent_id"] = "coder-example-01"
        self.assert_rejected(
            packet,
            "an architecture change packet requires a worker role in architecture.change_worker_roles",
            values=PLANNER_CHANGE,
        )

    def test_owner_signs_gate1_of_a_planner_architecture_packet(self):
        payload = self.example("gate1-pass")
        payload["architecture_change"] = True
        payload["subsystem_scope"]["allowed_files"] = ["docs/design/ARCHITECTURE.md"]
        payload["provenance"]["worker"]["role"] = "PLANNER"
        self.assert_rejected(
            payload,
            "the owner signs the Gate 1 PASS of an architecture packet that a planner wrote",
            values=PLANNER_CHANGE,
        )
        payload["provenance"]["author"] = copy.deepcopy(OWNER)
        self.assertEqual(self.errors(payload, values=PLANNER_CHANGE), [])


if __name__ == "__main__":
    unittest.main()
