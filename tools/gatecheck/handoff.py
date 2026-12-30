#!/usr/bin/env python3
# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Rules for handoff payloads that a person gives to the checker by file.

A file holds one JSON object, or text with json gate-payload blocks.
These rules compare a payload with its packet file.
They also compare the payloads of one packet with each other.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import payloadrules
from paths import PACKETS_DIR
GATE_ORDER = ("G1_PLANNING", "G2_CODING", "G3_QA_MERGE")

_FENCE = re.compile(
    r"^```json gate-payload[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL
)


def read_payloads(text: str) -> tuple[list[dict], list[str]]:
    """Return the payloads in one text and the errors from the read."""
    text = text.replace("\r\n", "\n")
    if text.lstrip().startswith("{"):
        blocks = [text]
    else:
        blocks = _FENCE.findall(text)
    if not blocks:
        return [], ["the file has no JSON object and no json gate-payload block"]
    payloads: list[dict] = []
    errors: list[str] = []
    for index, block in enumerate(blocks, start=1):
        try:
            value = json.loads(block)
        except json.JSONDecodeError as exc:
            errors.append(f"block {index} is not JSON: {exc}")
            continue
        if isinstance(value, dict):
            payloads.append(value)
        else:
            errors.append(f"block {index} is not a JSON object")
    return payloads, errors


def load_packet(root: Path, packet_id: Any) -> dict | None:
    """Return the packet file for one id, or None when no correct file exists."""
    if not isinstance(packet_id, str) or re.fullmatch(r"[A-Z][A-Z0-9]*-[0-9]{4,}", packet_id) is None:
        return None
    path = root / PACKETS_DIR / f"{packet_id}.json"
    if not path.is_file():
        return None
    try:
        return payloadrules.json_object(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def packet_errors(payload: dict, packet: dict | None, project: dict) -> list[str]:
    """Compare one verdict with the packet file that CI reads."""
    gate = payload.get("gate")
    if gate not in GATE_ORDER:
        return []
    if packet is None:
        if gate == "G1_PLANNING":
            return []
        return [f"no packet file for {payload.get('packet_id')} in {PACKETS_DIR}/"]
    if gate == "G1_PLANNING":
        return _gate1_packet_errors(payload, packet)
    if gate == "G2_CODING":
        return _gate2_packet_errors(payload, packet) + _lane_errors(payload, packet, project)
    return _gate3_packet_errors(payload, packet, project)


def _lane_errors(payload: dict, packet: dict, project: dict) -> list[str]:
    """With a fleet, the lane of the coder is a lane that can take the packet."""
    fleet = project.get("fleet")
    worker = _worker(payload)
    if fleet is None or worker.get("role") != "CODER":
        return []
    lanes = payloadrules.lanes_of(worker, fleet)
    wanted = _dict(packet.get("lane"))
    if not lanes or any(payloadrules.lane_permits(lane, wanted) for lane in lanes):
        return []
    names = ", ".join(lane["id"] for lane in lanes)
    runtime, requires = wanted.get("runtime"), wanted.get("requires")
    return [
        f"the lane of the coder ({names}) cannot take this packet. "
        f"The packet lane has runtime {runtime} and requires {requires}."
    ]


def _gate1_packet_errors(payload: dict, packet: dict) -> list[str]:
    """A PASS restates the plan. The packet file must say the same."""
    if payload.get("verdict") != "PASS":
        return []
    errors: list[str] = []
    if packet.get("status") != "READY":
        errors.append("Gate 1 PASS on a packet file that is not READY")
    pairs = {
        "allowed_files": (_allowed(payload), _allowed(packet)),
        "use_cases": (_names(payload.get("use_cases")), _names(packet.get("use_cases"))),
        "state_machines": (
            _names(payload.get("state_machines")),
            _names(packet.get("state_machines")),
        ),
        "regression test names": (_tests(payload), _tests(packet)),
        "test_paths": (
            set(payloadrules.locked_paths(payload)),
            set(payloadrules.locked_paths(packet)),
        ),
        "size_waiver": (
            payloadrules.size_is_waived(payload),
            payloadrules.size_is_waived(packet),
        ),
        "layer": (payload.get("layer"), packet.get("layer")),
        "architecture_change": (
            payload.get("architecture_change") is True,
            packet.get("architecture_change") is True,
        ),
    }
    for label, (verdict_value, packet_value) in pairs.items():
        if verdict_value != packet_value:
            errors.append(f"Gate 1 {label} differs from the packet file")
    return errors


def _gate2_packet_errors(payload: dict, packet: dict) -> list[str]:
    """Each modified file is in the packet scope, or the verdict names it."""
    hygiene = _dict(payload.get("diff_hygiene"))
    allowed = sorted(_allowed(packet))
    outside = _names(hygiene.get("out_of_scope_files"))
    errors: list[str] = []
    for path in sorted(_names(hygiene.get("files_modified"))):
        if path in outside:
            continue
        if not any(payloadrules.paths_overlap(entry, path) for entry in allowed):
            errors.append(
                f"{path} is outside the packet allowed_files and is not in out_of_scope_files"
            )
    return errors


def _gate3_packet_errors(payload: dict, packet: dict, project: dict) -> list[str]:
    if payload.get("verdict") != "MERGE_APPROVED":
        return []
    regression = _dict(_dict(payload.get("test_integrity_audit")).get("regression_test"))
    errors: list[str] = []
    if packet.get("regression_required") is True and regression.get("required") is not True:
        errors.append("the packet requires a regression test but regression_test.required is not true")
    name = regression.get("name")
    if isinstance(name, str) and name not in _tests(packet):
        errors.append(f"regression test {name} is not in the packet verification plan")
    locked = bool(payloadrules.locked_paths(packet))
    recorded = _tests_hash(payload) is not None
    if locked and not recorded:
        errors.append("the packet names test_paths but the Gate 3 payload records no tests_hash")
    if recorded and not locked:
        errors.append("the Gate 3 payload records a tests hash but the packet names no test_paths")
    errors.extend(_architecture_approval_errors(payload, packet, project))
    return errors


def _architecture_approval_errors(payload: dict, packet: dict, project: dict) -> list[str]:
    """When a planner writes an architecture packet, the owner signs the Gate 3 approval."""
    if payload.get("verdict") != "MERGE_APPROVED":
        return []
    if packet.get("architecture_change") is not True:
        return []
    if _worker(packet).get("role") != "PLANNER":
        return []
    roles = project.get("architecture", {}).get("change_worker_roles", ["OWNER"])
    if "PLANNER" not in roles:
        return []
    if _author(payload).get("role") == "OWNER":
        return []
    return ["the owner signs the Gate 3 approval of an architecture packet that a planner wrote"]


def chain_errors(payloads: list[dict], project: dict) -> list[str]:
    """Compare the verdicts of each packet as one timeline."""
    by_packet: dict[str, list[tuple[int, dict]]] = {}
    for index, payload in enumerate(payloads):
        gate = payload.get("gate")
        packet_id = payload.get("packet_id")
        if gate not in GATE_ORDER or not isinstance(packet_id, str):
            continue
        by_packet.setdefault(packet_id, []).append((index, payload))
    errors: list[str] = []
    for packet_id in sorted(by_packet):
        ordered = _ordered(by_packet[packet_id])
        for message in _packet_chain_errors(ordered, project):
            errors.append(f"{packet_id}: {message}")
    return errors


def _ordered(items: list[tuple[int, dict]]) -> list[dict]:
    """Order verdicts by produced_at. Keep the input order when the times are equal."""

    def key(item: tuple[int, dict]) -> tuple[str, int]:
        produced = _dict(item[1].get("provenance")).get("produced_at")
        stamp = produced if isinstance(produced, str) else ""
        return (stamp, item[0])

    return [payload for _index, payload in sorted(items, key=key)]


def _by_gate(payloads: list[dict]) -> dict[str, list[dict]]:
    gates: dict[str, list[dict]] = {gate: [] for gate in GATE_ORDER}
    for payload in payloads:
        gate = payload.get("gate")
        if gate in gates:
            gates[gate].append(payload)
    return gates


def _packet_chain_errors(payloads: list[dict], project: dict) -> list[str]:
    gates = _by_gate(payloads)
    errors = _branch_errors(payloads)
    errors.extend(_round_errors(gates["G2_CODING"]))
    errors.extend(_return_errors(payloads))
    errors.extend(_each_gate2_errors(payloads, gates["G2_CODING"]))
    errors.extend(_each_gate3_errors(gates))
    last_gate2 = gates["G2_CODING"][-1] if gates["G2_CODING"] else None
    if last_gate2 is not None and payloadrules.policy_is_on(project, "model_independence"):
        last_gate1 = gates["G1_PLANNING"][-1] if gates["G1_PLANNING"] else None
        last_gate3 = gates["G3_QA_MERGE"][-1] if gates["G3_QA_MERGE"] else None
        errors.extend(_coder_family_errors(last_gate1, last_gate2, last_gate3))
    return errors


def _round_errors(gate2s: list[dict]) -> list[str]:
    """Each REJECT_AND_REVERT adds one to review_round. A stale base is not a round."""
    expected = 1
    errors: list[str] = []
    for payload in gate2s:
        recorded = payload.get("review_round")
        if isinstance(recorded, int) and recorded != expected:
            errors.append(f"review_round {recorded} is not the timeline round {expected}")
        if payload.get("verdict") == "REJECT_AND_REVERT":
            expected += 1
    return errors


def _return_errors(payloads: list[dict]) -> list[str]:
    """After RETURN_TO_GATE1, a new Gate 1 PASS comes before the next Gate 2 verdict."""
    waiting = False
    errors: list[str] = []
    for payload in payloads:
        if waiting and payload.get("gate") == "G2_CODING":
            errors.append(
                "After RETURN_TO_GATE1, a new Gate 1 PASS comes before the next Gate 2 verdict"
            )
        if payload.get("gate") == "G1_PLANNING" and payload.get("verdict") == "PASS":
            waiting = False
        if payload.get("next_step") == "RETURN_TO_GATE1":
            waiting = True
    return errors


def _each_gate2_errors(payloads: list[dict], gate2s: list[dict]) -> list[str]:
    errors: list[str] = []
    for gate2 in gate2s:
        gate1 = _gate1_for(payloads, gate2)
        if gate1 is not None:
            errors.extend(_gate1_gate2_errors(gate1, gate2))
    return errors


def _gate1_for(payloads: list[dict], gate2: dict) -> dict | None:
    """Return the last Gate 1 PASS before this Gate 2, or the last Gate 1 before it."""
    last: dict | None = None
    last_pass: dict | None = None
    for payload in payloads:
        if payload is gate2:
            break
        if payload.get("gate") != "G1_PLANNING":
            continue
        last = payload
        if payload.get("verdict") == "PASS":
            last_pass = payload
    return last_pass if last_pass is not None else last


def _each_gate3_errors(gates: dict[str, list[dict]]) -> list[str]:
    errors: list[str] = []
    gate2s = gates["G2_CODING"]
    last_gate1 = _last_pass(gates["G1_PLANNING"])
    if last_gate1 is None and gates["G1_PLANNING"]:
        last_gate1 = gates["G1_PLANNING"][-1]
    for gate3 in gates["G3_QA_MERGE"]:
        gate2 = _gate2_for(gate2s, gate3)
        if gate2 is not None:
            errors.extend(_gate2_gate3_errors(gate2, gate3, gate2s))
        if last_gate1 is not None:
            errors.extend(_gate1_gate3_errors(last_gate1, gate3))
    return errors


def _last_pass(payloads: list[dict]) -> dict | None:
    found: dict | None = None
    for payload in payloads:
        if payload.get("verdict") == "PASS":
            found = payload
    return found


def _gate2_for(gate2s: list[dict], gate3: dict) -> dict | None:
    """Return the last Gate 2 PASS on the head SHA of Gate 3, or the last Gate 2."""
    head = _dict(gate3.get("github")).get("head_sha")
    found: dict | None = None
    for payload in gate2s:
        same_head = _dict(payload.get("github")).get("head_sha") == head
        if payload.get("verdict") == "PASS" and same_head:
            found = payload
    if found is not None:
        return found
    return gate2s[-1] if gate2s else None


def _coder_family_errors(gate1: dict | None, gate2: dict, gate3: dict | None) -> list[str]:
    """The coder does not have the model family of the Gate 3 author or of the test author."""
    coder = payloadrules.model_family(_worker(gate2))
    if coder is None:
        return []
    errors: list[str] = []
    if gate3 is not None and payloadrules.model_family(_author(gate3)) == coder:
        errors.append(
            f"the Gate 3 author has the model family of the coder ({coder}). "
            "A model family does not judge its own work."
        )
    if gate1 is not None and not _one_agent_packet(gate1):
        test_author = _dict(_dict(gate1.get("tests")).get("author"))
        if payloadrules.model_family(test_author) == coder:
            errors.append(
                f"the test author has the model family of the coder ({coder}). "
                "The locked tests judge the code."
            )
    return errors


def _branch_errors(payloads: list[dict]) -> list[str]:
    branches = {_dict(payload.get("github")).get("branch") for payload in payloads}
    if len(branches) > 1:
        return ["the payloads name different branches. A packet has one branch."]
    return []


def _gate1_gate2_errors(gate1: dict, gate2: dict) -> list[str]:
    errors: list[str] = []
    if gate2.get("gate1_verdict_url") != _dict(gate1.get("handoff_artifact")).get("url"):
        errors.append("Gate 2 gate1_verdict_url is not the Gate 1 handoff_artifact.url")
    if gate2.get("verdict") == "PASS" and gate1.get("verdict") != "PASS":
        errors.append("Gate 2 PASS needs a Gate 1 PASS")
    if _planner_codes(gate1, gate2):
        errors.append(
            "the Gate 2 worker is the Gate 1 worker. The planner does not code that plan "
            "unless the Gate 1 verdict sets planner_may_code."
        )
    if _test_author_codes(gate1, gate2):
        errors.append(
            "the Gate 2 worker is the test author. The coder does not write the locked tests."
        )
    return errors


def _planner_codes(gate1: dict, gate2: dict) -> bool:
    """True when the planner codes its plan and Gate 1 did not permit that.

    On a gatekeeper packet and on an architecture packet, one agent plans and codes.
    """
    if _one_agent_packet(gate1):
        return False
    if _dict(gate1.get("planner_may_code")).get("allowed") is True:
        return False
    planner = _worker_id(gate1)
    return planner is not None and planner == _worker_id(gate2)


def _test_author_codes(gate1: dict, gate2: dict) -> bool:
    """True when the coder wrote the tests that Gate 1 locked."""
    if _one_agent_packet(gate1):
        return False
    author = _dict(_dict(gate1.get("tests")).get("author")).get("agent_id")
    return isinstance(author, str) and author == _worker_id(gate2)


def _one_agent_packet(gate1: dict) -> bool:
    """True for a gatekeeper packet and for an architecture packet."""
    if gate1.get("architecture_change") is True:
        return True
    return _worker(gate1).get("role") in payloadrules.PRIVILEGED_ROLES


def _gate2_url_error(gate2: dict, gate3: dict, gate2s: list[dict] | None) -> list[str]:
    wanted = _dict(gate2.get("handoff_artifact")).get("url")
    if gate3.get("gate2_verdict_url") == wanted:
        return []
    passes = [item for item in (gate2s or []) if item.get("verdict") == "PASS"]
    if len(passes) > 1:
        return ["Gate 3 gate2_verdict_url is not the last Gate 2 PASS on its head SHA"]
    return ["Gate 3 gate2_verdict_url is not the Gate 2 handoff_artifact.url"]


def _gate2_gate3_errors(gate2: dict, gate3: dict, gate2s: list[dict] | None = None) -> list[str]:
    errors = _gate2_url_error(gate2, gate3, gate2s)
    for key in ("head_sha", "pr_number"):
        if _dict(gate3.get("github")).get(key) != _dict(gate2.get("github")).get(key):
            errors.append(f"Gate 3 {key} differs from Gate 2. A new head starts Gate 2 again.")
    if gate3.get("verdict") == "MERGE_APPROVED" and gate2.get("verdict") != "PASS":
        errors.append("Gate 3 MERGE_APPROVED needs a Gate 2 PASS")
    coder = _worker_id(gate2)
    if coder is not None and coder == _worker_id(gate3):
        errors.append("the Gate 3 worker is the Gate 2 worker. The coder does not QA that packet.")
    return errors


def _gate1_gate3_errors(gate1: dict, gate3: dict) -> list[str]:
    """Gate 3 approves the tests that Gate 1 judged."""
    tests = gate1.get("tests")
    if gate3.get("verdict") != "MERGE_APPROVED" or not isinstance(tests, dict):
        return []
    errors: list[str] = []
    if _tests_hash(gate3) != tests.get("hash"):
        errors.append(
            "Gate 3 tests_hash differs from the Gate 1 tests hash. "
            "A changed test needs a new Gate 1 verdict."
        )
    if _regression(gate3, "red_run").get("head_sha") != _dict(tests.get("red_run")).get("head_sha"):
        errors.append("Gate 3 red_run is not the red run that Gate 1 recorded")
    return errors


def _regression(gate3: dict, run: str) -> dict:
    """Return the red run or the green run of a Gate 3 payload."""
    audit = _dict(gate3.get("test_integrity_audit"))
    return _dict(_dict(audit.get("regression_test")).get(run))


def _tests_hash(gate3: dict) -> str | None:
    """Return the tests hash of the green run."""
    value = _regression(gate3, "green_run").get("tests_hash")
    return value if isinstance(value, str) else None


def _author(payload: dict) -> dict:
    return _dict(_dict(payload.get("provenance")).get("author"))


def _worker(payload: dict) -> dict:
    return _dict(_dict(payload.get("provenance")).get("worker"))


def _worker_id(payload: dict) -> str | None:
    agent_id = _worker(payload).get("agent_id")
    return agent_id if isinstance(agent_id, str) else None


def _allowed(payload: dict) -> set[str]:
    return set(payloadrules.allowed_files(payload))


def _tests(payload: dict) -> set[str]:
    return payloadrules.regression_test_names(payload)


def _names(value: Any) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {item for item in value if isinstance(item, str)}


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}
