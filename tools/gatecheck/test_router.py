# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Tests for the router that gives packets to the coder lanes of a fleet.

Run: python3 -m unittest discover -s tools/gatecheck -v
"""

from __future__ import annotations

import contextlib
import io
import json
import unittest

import repo_fixture
import router

FLEET = {
    "gates": {"G1": "vendor-a/model-a", "G2": "vendor-b/model-b", "G3": "vendor-c/model-c"},
    "lanes": [
        {
            "id": "local-lane-01",
            "runtime": "LOCAL",
            "host_kind": "OWNER_MACHINE",
            "family": "vendor-e/model-e",
            "provides": ["DISPLAY"],
        },
        {
            "id": "local-lane-02",
            "runtime": "LOCAL",
            "host_kind": "OWNER_MACHINE",
            "family": "vendor-f/model-f",
            "provides": [],
        },
        {
            "id": "cloud-lane-01",
            "runtime": "CLOUD",
            "host_kind": "CURSOR_CLOUD",
            "family": "vendor-d/model-d",
            "provides": [],
        },
    ],
}
PASSED = ["gate-1:pass"]
MERGED = ["gate-1:pass", "gate-2:pass", "gate-3:merge-approved"]


def issue(number: int, packet_id: str, labels: list, state: str = "OPEN") -> dict:
    return {
        "number": number,
        "title": f"{packet_id}: one packet",
        "state": state,
        "labels": [{"name": name} for name in labels],
    }


class RouterCase(repo_fixture.RepoCopyCase):
    """A template repository with a fleet of three lanes."""

    def setUp(self) -> None:
        super().setUp()

        def fleet(project):
            project["fleet"] = FLEET
            project["policy"]["model_independence"] = True

        self.project = repo_fixture.edit_json(self.root, ".governance/project.json", fleet)
        self.set_lane("PKT-0001", "EITHER")

    def set_lane(self, packet_id: str, runtime: str, requires=("NONE",), depends=()) -> None:
        """Write one READY packet with this lane block."""
        packet = repo_fixture.read_json(self.root, "docs/design/packets/PKT-0001.json")
        packet["packet_id"] = packet_id
        packet["lane"]["runtime"] = runtime
        packet["lane"]["requires"] = list(requires)
        packet["subsystem_scope"]["depends_on_packets"] = list(depends)
        repo_fixture.write_json(self.root, f"docs/design/packets/{packet_id}.json", packet)

    def steps(self, issues: list, choices: dict | None = None) -> list:
        packets = router.ready_packets(self.root)
        return router.plan(packets, router.read_issues(json.dumps(issues)), self.project, choices or {})

    def lines(self, issues: list, choices: dict | None = None) -> list:
        return [router.line(step) for step in self.steps(issues, choices)]


class PlanTest(RouterCase):
    def test_ready_packet_gets_the_first_lane_that_can_take_it(self):
        self.assertEqual(
            self.lines([issue(11, "PKT-0001", PASSED)]),
            ["assign PKT-0001 issue 11 lane local-lane-01"],
        )

    def test_cloud_packet_goes_to_the_cloud_lane(self):
        self.set_lane("PKT-0001", "CLOUD")
        self.assertEqual(
            self.lines([issue(11, "PKT-0001", PASSED)]),
            ["assign PKT-0001 issue 11 lane cloud-lane-01"],
        )

    def test_packet_goes_to_a_lane_that_provides_its_capability(self):
        self.set_lane("PKT-0001", "LOCAL", ["DISPLAY"])
        busy = issue(10, "PKT-0002", PASSED + ["lane:local-lane-02"])
        self.set_lane("PKT-0002", "LOCAL")
        self.assertEqual(
            self.lines([busy, issue(11, "PKT-0001", PASSED)]),
            ["assign PKT-0001 issue 11 lane local-lane-01"],
        )

    def test_packet_that_no_lane_can_take_stops(self):
        self.set_lane("PKT-0001", "CLOUD", ["DISPLAY"])
        self.assertEqual(
            self.lines([issue(11, "PKT-0001", PASSED)]),
            [
                "stop PKT-0001 issue 11: no lane in fleet.lanes can take it. "
                "The packet lane has runtime CLOUD and requires ['DISPLAY']."
            ],
        )

    def test_packet_waits_for_a_dependency_that_is_not_merged(self):
        self.set_lane("PKT-0002", "EITHER", depends=["PKT-0001"])
        issues = [issue(11, "PKT-0001", PASSED + ["lane:cloud-lane-01"]), issue(12, "PKT-0002", PASSED)]
        self.assertEqual(self.lines(issues), ["wait PKT-0002 issue 12: PKT-0001 is not merged"])

    def test_packet_starts_when_its_dependency_is_merged(self):
        self.set_lane("PKT-0002", "EITHER", depends=["PKT-0001"])
        issues = [issue(11, "PKT-0001", MERGED, "CLOSED"), issue(12, "PKT-0002", PASSED)]
        self.assertEqual(self.lines(issues), ["assign PKT-0002 issue 12 lane local-lane-01"])

    def test_dependency_that_was_reverted_is_not_merged(self):
        self.set_lane("PKT-0002", "EITHER", depends=["PKT-0001"])
        issues = [issue(11, "PKT-0001", MERGED + ["reverted"]), issue(12, "PKT-0002", PASSED)]
        self.assertEqual(self.lines(issues), ["wait PKT-0002 issue 12: PKT-0001 is not merged"])

    def test_dependency_with_no_issue_is_not_merged(self):
        self.set_lane("PKT-0002", "EITHER", depends=["PKT-0001"])
        self.assertEqual(
            self.lines([issue(12, "PKT-0002", PASSED)]),
            ["wait PKT-0002 issue 12: PKT-0001 is not merged"],
        )

    def test_one_lane_takes_one_packet_at_a_time(self):
        self.set_lane("PKT-0001", "CLOUD")
        self.set_lane("PKT-0002", "CLOUD")
        issues = [issue(11, "PKT-0001", PASSED), issue(12, "PKT-0002", PASSED)]
        self.assertEqual(
            self.lines(issues),
            [
                "assign PKT-0001 issue 11 lane cloud-lane-01",
                "wait PKT-0002 issue 12: each lane that can take it is busy (cloud-lane-01)",
            ],
        )

    def test_lane_with_a_packet_in_work_is_busy(self):
        self.set_lane("PKT-0002", "EITHER")
        issues = [issue(11, "PKT-0001", PASSED + ["lane:local-lane-01"]), issue(12, "PKT-0002", PASSED)]
        self.assertEqual(self.lines(issues), ["assign PKT-0002 issue 12 lane local-lane-02"])

    def test_packet_before_gate1_pass_is_not_ready(self):
        self.assertEqual(self.lines([issue(11, "PKT-0001", ["gate-1:pending"])]), [])

    def test_reverted_packet_is_not_ready(self):
        self.assertEqual(self.lines([issue(11, "PKT-0001", MERGED + ["reverted"])]), [])

    def test_closed_issue_is_not_ready(self):
        self.assertEqual(self.lines([issue(11, "PKT-0001", PASSED, "CLOSED")]), [])

    def test_issue_that_names_no_packet_file_is_not_ready(self):
        self.assertEqual(self.lines([issue(11, "PKT-0009", PASSED)]), [])

    def test_packet_that_is_not_ready_is_not_given_to_a_lane(self):
        def block(packet):
            packet["status"] = "BLOCKED"
            packet["blocked_on"] = ["OQ-1"]

        repo_fixture.edit_json(self.root, "docs/design/packets/PKT-0001.json", block)
        self.assertEqual(self.lines([issue(11, "PKT-0001", PASSED)]), [])


class MoveTest(RouterCase):
    def moved(self, lane: str) -> list:
        return [issue(11, "PKT-0001", PASSED + [f"lane:{lane}", "gate-2:reject", "gate-2:move-lane"])]

    def test_moved_packet_goes_to_the_next_lane_in_the_list(self):
        self.assertEqual(
            self.lines(self.moved("local-lane-01")),
            ["assign PKT-0001 issue 11 lane local-lane-02 (from local-lane-01)"],
        )

    def test_moved_packet_does_not_go_back_to_an_earlier_lane(self):
        self.assertEqual(
            self.lines(self.moved("local-lane-02")),
            ["assign PKT-0001 issue 11 lane cloud-lane-01 (from local-lane-02)"],
        )

    def test_packet_in_the_last_lane_returns_to_gate1(self):
        self.assertEqual(
            self.lines(self.moved("cloud-lane-01")),
            [
                "stop PKT-0001 issue 11: no lane after cloud-lane-01 can take it. "
                "Return the packet to Gate 1."
            ],
        )

    def test_lane_of_a_packet_that_moves_is_free(self):
        self.set_lane("PKT-0002", "LOCAL", ["DISPLAY"])
        issues = self.moved("local-lane-01") + [issue(12, "PKT-0002", PASSED)]
        self.assertEqual(
            self.lines(issues),
            [
                "assign PKT-0001 issue 11 lane local-lane-02 (from local-lane-01)",
                "assign PKT-0002 issue 12 lane local-lane-01",
            ],
        )


class ChoiceTest(RouterCase):
    def test_router_model_can_choose_a_lane_that_the_script_permits(self):
        self.assertEqual(
            self.lines([issue(11, "PKT-0001", PASSED)], {"PKT-0001": "cloud-lane-01"}),
            ["assign PKT-0001 issue 11 lane cloud-lane-01"],
        )

    def test_router_model_cannot_choose_a_lane_that_the_script_does_not_permit(self):
        self.set_lane("PKT-0001", "LOCAL")
        self.assertEqual(
            self.lines([issue(11, "PKT-0001", PASSED)], {"PKT-0001": "cloud-lane-01"}),
            [
                "stop PKT-0001 issue 11: the script does not permit lane cloud-lane-01. "
                "The permitted lanes are local-lane-01, local-lane-02."
            ],
        )


class ApplyTest(RouterCase):
    def setUp(self) -> None:
        super().setUp()
        self.calls: list = []

    def run_command(self, command: list) -> tuple[int, str]:
        self.calls.append(command)
        return 0, ""

    def test_apply_writes_the_lane_label(self):
        steps = self.steps([issue(11, "PKT-0001", PASSED)])
        self.assertEqual(router.apply(steps, "example/widget", self.run_command), [])
        self.assertEqual(
            self.calls,
            [["gh", "issue", "edit", "11", "--repo", "example/widget", "--add-label", "lane:local-lane-01"]],
        )

    def test_apply_of_a_move_removes_the_old_labels(self):
        labels = PASSED + ["lane:local-lane-01", "gate-2:move-lane"]
        steps = self.steps([issue(11, "PKT-0001", labels)])
        router.apply(steps, "example/widget", self.run_command)
        self.assertEqual(
            self.calls[0][6:],
            [
                "--add-label", "lane:local-lane-02",
                "--remove-label", "lane:local-lane-01",
                "--remove-label", "gate-2:move-lane",
            ],
        )

    def test_apply_does_not_write_for_a_packet_that_waits(self):
        self.set_lane("PKT-0002", "EITHER", depends=["PKT-0001"])
        steps = self.steps([issue(12, "PKT-0002", PASSED)])
        router.apply(steps, "example/widget", self.run_command)
        self.assertEqual(self.calls, [])

    def test_apply_reports_a_host_command_that_fails(self):
        steps = self.steps([issue(11, "PKT-0001", PASSED)])
        errors = router.apply(steps, "example/widget", lambda command: (1, "no label"))
        self.assertEqual(errors, ["PKT-0001: the host command failed: no label"])


class CommandTest(RouterCase):
    def run_router(self, issues: list, *options: str) -> tuple[int, str]:
        path = self.root.parent / f"{self.root.name}-issues.json"
        path.write_text(json.dumps(issues), encoding="utf-8")
        self.addCleanup(path.unlink)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = router.main([str(self.root), "--issues", str(path), *options])
        return code, output.getvalue()

    def test_command_prints_the_plan(self):
        code, text = self.run_router([issue(11, "PKT-0001", PASSED)])
        self.assertEqual(code, 0, text)
        self.assertIn("info  assign PKT-0001 issue 11 lane local-lane-01", text)

    def test_command_fails_on_a_packet_that_stops(self):
        self.set_lane("PKT-0001", "CLOUD", ["DISPLAY"])
        code, text = self.run_router([issue(11, "PKT-0001", PASSED)])
        self.assertEqual(code, 1)
        self.assertIn("FAIL  stop PKT-0001 issue 11", text)

    def test_command_takes_the_choice_of_the_router_model(self):
        code, text = self.run_router([issue(11, "PKT-0001", PASSED)], "--choose", "PKT-0001=cloud-lane-01")
        self.assertEqual(code, 0, text)
        self.assertIn("info  assign PKT-0001 issue 11 lane cloud-lane-01", text)

    def test_command_rejects_a_choice_with_a_wrong_form(self):
        code, text = self.run_router([issue(11, "PKT-0001", PASSED)], "--choose", "PKT-0001")
        self.assertEqual(code, 1)
        self.assertIn("--choose needs PACKET=LANE", text)

    def test_command_needs_a_fleet(self):
        repo_fixture.edit_json(self.root, ".governance/project.json", lambda project: project.pop("fleet"))
        code, text = self.run_router([issue(11, "PKT-0001", PASSED)])
        self.assertEqual(code, 1)
        self.assertIn("the project file has no fleet block", text)

    def test_command_says_when_no_packet_is_ready(self):
        code, text = self.run_router([])
        self.assertEqual(code, 0, text)
        self.assertIn("info  no packet is ready for a lane", text)


class IssueReadTest(unittest.TestCase):
    def test_reads_the_issue_list_of_the_host_cli(self):
        text = json.dumps([issue(7, "PKT-0001", ["gate-1:pass", "lane:cloud-lane-01"], "open")])
        self.assertEqual(
            router.read_issues(text),
            [
                {
                    "number": 7,
                    "title": "PKT-0001: one packet",
                    "open": True,
                    "labels": {"gate-1:pass", "lane:cloud-lane-01"},
                }
            ],
        )

    def test_text_that_is_not_a_list_is_an_error(self):
        with self.assertRaises(ValueError):
            router.read_issues('{"number": 7}')


if __name__ == "__main__":
    unittest.main()
