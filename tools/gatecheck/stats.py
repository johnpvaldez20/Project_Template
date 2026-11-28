#!/usr/bin/env python3
# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Count the verdicts in saved gate payloads.

The gatekeeper saves the verdicts of a packet in files. This module counts
them. It gives the count for each gate and verdict. It gives the count for
each worker role and each model family. The numbers show which model does
which job well. They are a record. They are not a gate.

This module does not check a payload. The --payload option does that.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

GATES = ("G1_PLANNING", "G2_CODING", "G3_QA_MERGE")
PASSED = {"PASS", "MERGE_APPROVED"}


def summary(payloads: list[dict]) -> list[str]:
    """Return the report lines for the verdicts in a list of payloads."""
    verdicts = [
        item
        for item in payloads
        if item.get("gate") in GATES and isinstance(item.get("verdict"), str)
    ]
    packets = {item.get("packet_id") for item in verdicts}
    lines = [f"payloads {len(verdicts)}", f"packets {len(packets)}"]
    counts = Counter((item["gate"], item["verdict"]) for item in verdicts)
    lines.extend(f"{gate} {verdict} {counts[gate, verdict]}" for gate, verdict in sorted(counts))
    lines.extend(_worker_lines(verdicts))
    lines.append(f"revert_orders {sum(1 for item in verdicts if _orders_revert(item))}")
    return lines


def _worker_lines(verdicts: list[dict]) -> list[str]:
    """One line for each gate, worker role, and model family."""
    total: Counter = Counter()
    not_passed: Counter = Counter()
    for item in verdicts:
        worker = _dict(_dict(item.get("provenance")).get("worker"))
        key = (item["gate"], str(worker.get("role")), family_label(worker))
        total[key] += 1
        if item["verdict"] not in PASSED:
            not_passed[key] += 1
    return [
        f"{gate} {role} {family}: {total[gate, role, family]} verdicts, "
        f"{not_passed[gate, role, family]} not passed"
        for gate, role, family in sorted(total)
    ]


def family_label(agent: dict) -> str:
    """Return the model family of an agent. Without one, return the provider and the name."""
    model = _dict(agent.get("model"))
    family = model.get("family")
    if isinstance(family, str):
        return family
    return f"{model.get('provider')}:{model.get('name')} (no family)"


def _orders_revert(payload: dict) -> bool:
    defects = payload.get("blocking_defects")
    if not isinstance(defects, list):
        return False
    return any(_dict(item).get("code") == "REVERT_ORDERED" for item in defects)


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}
