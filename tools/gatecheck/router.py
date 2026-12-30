#!/usr/bin/env python3
# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Give the packets that are ready to the coder lanes of the fleet.

The router is a script. It reads the packet files, the fleet block of the
project file, and the tracking issues on the repository host. It prints each
packet that can start and the lane that takes it. It gives no verdict. It
does not merge. It keeps no state: each decision is a label on an issue.

A packet is ready when its issue is open and has the label gate-1:pass.
A packet with the label reverted is not ready. Its fix is a new packet.
A lane takes one packet at a time. The label lane:<lane id> holds the lane.
The label gate-2:move-lane sends a packet to a later lane of fleet.lanes.

    python3 tools/gatecheck/router.py
    python3 tools/gatecheck/router.py --issues issues.json
    python3 tools/gatecheck/router.py --choose PKT-0007=cloud-lane-01 --apply
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

import gatecheck
import payloadrules

PACKETS_DIR = "docs/design/packets"
READY_LABEL = "gate-1:pass"
MOVE_LABEL = "gate-2:move-lane"
MERGED_LABEL = "gate-3:merge-approved"
REVERTED_LABEL = "reverted"
LANE_PREFIX = "lane:"
ISSUE_FIELDS = "number,title,state,labels"

Runner = Callable[[list], tuple[int, str]]


def ready_packets(root: Path) -> dict[str, dict]:
    """Return each READY packet file. The key is the packet id."""
    packets: dict[str, dict] = {}
    for path in sorted((root / PACKETS_DIR).glob("*.json")):
        try:
            packet = payloadrules.json_object(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if packet.get("status") == "READY" and packet.get("packet_id") == path.stem:
            packets[path.stem] = packet
    return packets


def read_issues(text: str) -> list[dict]:
    """Read the issue list that the host CLI gives as JSON."""
    rows = json.loads(text)
    if not isinstance(rows, list):
        raise ValueError("the issue list is not a JSON list")
    issues: list[dict] = []
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("number"), int):
            issues.append(
                {
                    "number": row["number"],
                    "title": str(row.get("title", "")),
                    "open": str(row.get("state", "")).upper() == "OPEN",
                    "labels": {_label_name(item) for item in row.get("labels") or []},
                }
            )
    return issues


def _label_name(item: Any) -> str:
    return str(item.get("name", "")) if isinstance(item, dict) else str(item)


def plan(packets: dict[str, dict], issues: list[dict], project: dict, choices: dict) -> list[dict]:
    """Return one step for each packet that is ready: assign, wait, or stop."""
    lanes = project["fleet"]["lanes"]
    tracked = _tracking_issues(issues, project)
    merged = {packet_id for packet_id, issue in tracked.items() if _is_merged(issue)}
    busy = _busy_lanes(tracked, lanes)
    steps: list[dict] = []
    for packet_id in sorted(packets):
        issue = tracked.get(packet_id)
        if issue is None or not _is_ready(issue, lanes):
            continue
        step = _step(packets[packet_id], issue, lanes, merged, busy, choices.get(packet_id))
        if step["kind"] == "assign":
            busy.add(step["lane"])
        steps.append(dict(step, packet=packet_id, issue=issue["number"]))
    return steps


def _busy_lanes(tracked: dict[str, dict], lanes: list[dict]) -> set[str]:
    busy: set[str] = set()
    for issue in tracked.values():
        if not issue["open"] or MOVE_LABEL in issue["labels"]:
            continue
        lane = _lane_of(issue, lanes)
        if lane is not None:
            busy.add(lane)
    return busy


def _tracking_issues(issues: list[dict], project: dict) -> dict[str, dict]:
    """Map each packet id to its tracking issue. The title starts with the id."""
    prefix = re.escape(project["packet"]["id_prefix"])
    tracked: dict[str, dict] = {}
    for issue in sorted(issues, key=lambda item: item["number"]):
        match = re.match(rf"({prefix}-[0-9]{{4,}}):", issue["title"])
        if match:
            tracked[match.group(1)] = issue
    return tracked


def _is_merged(issue: dict) -> bool:
    labels = issue["labels"]
    return not issue["open"] and MERGED_LABEL in labels and REVERTED_LABEL not in labels


def _lane_of(issue: dict, lanes: list[dict]) -> str | None:
    """Return the lane that the labels of an issue name."""
    for lane in lanes:
        if LANE_PREFIX + lane["id"] in issue["labels"]:
            return lane["id"]
    return None


def _is_ready(issue: dict, lanes: list[dict]) -> bool:
    """True for an open issue after Gate 1 PASS that has no lane, or that must move.

    A reverted packet is not ready. The fix of a reverted packet is a new packet.
    """
    labels = issue["labels"]
    if not issue["open"] or READY_LABEL not in labels or REVERTED_LABEL in labels:
        return False
    return _lane_of(issue, lanes) is None or MOVE_LABEL in labels


def _step(
    packet: dict,
    issue: dict,
    lanes: list[dict],
    merged: set[str],
    busy: set[str],
    choice: str | None,
) -> dict:
    waits = sorted(set(_depends(packet)) - merged)
    if waits:
        verb = "is" if len(waits) == 1 else "are"
        return _hold("wait", f"{' and '.join(waits)} {verb} not merged")
    previous = _lane_of(issue, lanes)
    permitted = _permitted(packet, lanes, previous)
    if not permitted:
        return _hold("stop", _no_lane_note(packet, previous))
    idle = [lane for lane in permitted if lane not in busy]
    if not idle:
        return _hold("wait", f"each lane that can take it is busy ({', '.join(permitted)})")
    if choice is not None and choice not in idle:
        return _hold(
            "stop",
            f"the script does not permit lane {choice}. "
            f"The permitted lanes are {', '.join(idle)}.",
        )
    return {"kind": "assign", "lane": choice or idle[0], "previous": previous}


def _hold(kind: str, note: str) -> dict:
    return {"kind": kind, "note": note}


def _depends(packet: dict) -> list[str]:
    values = packet.get("subsystem_scope", {}).get("depends_on_packets", [])
    return [item for item in values if isinstance(item, str)]


def _permitted(packet: dict, lanes: list[dict], previous: str | None) -> list[str]:
    """Return the lanes that can take the packet. A packet that moves goes to a later lane."""
    wanted = packet.get("lane", {})
    ids = [lane["id"] for lane in lanes]
    later = ids[ids.index(previous) + 1 :] if previous in ids else ids
    return [
        lane["id"]
        for lane in lanes
        if lane["id"] in later and payloadrules.lane_permits(lane, wanted)
    ]


def _no_lane_note(packet: dict, previous: str | None) -> str:
    if previous is not None:
        return f"no lane after {previous} can take it. Return the packet to Gate 1."
    wanted = packet.get("lane", {})
    runtime, requires = wanted.get("runtime"), wanted.get("requires")
    return (
        "no lane in fleet.lanes can take it. "
        f"The packet lane has runtime {runtime} and requires {requires}."
    )


def line(step: dict) -> str:
    """Return the report line of one step."""
    head = f"{step['kind']} {step['packet']} issue {step['issue']}"
    if step["kind"] != "assign":
        return f"{head}: {step['note']}"
    origin = f" (from {step['previous']})" if step["previous"] else ""
    return f"{head} lane {step['lane']}{origin}"


def apply(steps: list[dict], repository: str, runner: Runner) -> list[str]:
    """Write the lane label of each assigned packet on the host. Return the errors."""
    errors: list[str] = []
    for step in steps:
        if step["kind"] != "assign":
            continue
        command = ["gh", "issue", "edit", str(step["issue"]), "--repo", repository]
        command += ["--add-label", LANE_PREFIX + step["lane"]]
        if step["previous"]:
            command += ["--remove-label", LANE_PREFIX + step["previous"]]
            command += ["--remove-label", MOVE_LABEL]
        code, text = runner(command)
        if code != 0:
            errors.append(f"{step['packet']}: the host command failed: {text}")
    return errors


def _run(command: list) -> tuple[int, str]:
    try:
        done = subprocess.run(command, capture_output=True, check=False)
    except OSError as exc:
        return 1, str(exc)
    text = done.stdout if done.returncode == 0 else done.stderr
    return done.returncode, text.decode("utf-8", "replace").strip()


def _issue_text(args: argparse.Namespace, repository: str) -> str:
    """Return the issue list as JSON text, from the file or from the host CLI."""
    if args.issues:
        return Path(args.issues).read_text(encoding="utf-8")
    command = ["gh", "issue", "list", "--repo", repository, "--state", "all"]
    code, text = _run(command + ["--limit", "1000", "--json", ISSUE_FIELDS])
    if code != 0:
        raise ValueError(f"the host command failed: {text}")
    return text


def _choices(values: list[str]) -> dict[str, str]:
    choices: dict[str, str] = {}
    for value in values:
        packet_id, mark, lane = value.partition("=")
        if not mark or not packet_id or not lane:
            raise ValueError(f"--choose needs PACKET=LANE, not {value}")
        choices[packet_id] = lane
    return choices


def route(root: Path, args: argparse.Namespace) -> gatecheck.Report:
    """Make the plan. Write the labels when the caller asks for that."""
    report = gatecheck.Report()
    try:
        _schemas, project = gatecheck.load_context(root)
    except ValueError:
        report.fail("the schemas or the project file are not correct. Run the gate checker.")
        return report
    if project.get("fleet") is None:
        report.fail("the project file has no fleet block. The router needs fleet.lanes.")
        return report
    repository = project["project"]["repository"]
    try:
        issues = read_issues(_issue_text(args, repository))
        steps = plan(ready_packets(root), issues, project, _choices(args.choose))
    except (OSError, ValueError) as exc:
        report.fail(str(exc))
        return report
    for step in steps:
        (report.fail if step["kind"] == "stop" else report.info)(line(step))
    if not steps:
        report.info("no packet is ready for a lane")
    if args.apply:
        report.record(apply(steps, repository, _run), "the lane labels are on the host")
    return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="router.py",
        description="Give the packets that are ready to the coder lanes of the fleet.",
    )
    parser.add_argument("root", nargs="?", help="repository root. The default is this repository.")
    parser.add_argument(
        "--issues",
        metavar="FILE",
        help="read the issues from a file. The file holds the output of: "
        f"gh issue list --state all --limit 1000 --json {ISSUE_FIELDS}",
    )
    parser.add_argument(
        "--choose",
        action="append",
        default=[],
        metavar="PACKET=LANE",
        help="take this lane for this packet. The script must permit the lane.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write the lane labels on the host with the host CLI",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    root = Path(args.root) if args.root else gatecheck.default_root()
    report = route(root, args)
    sys.stdout.write(str(report))
    return 0 if report.is_clean() else 1


if __name__ == "__main__":
    sys.exit(main())
