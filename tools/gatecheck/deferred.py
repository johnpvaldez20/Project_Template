#!/usr/bin/env python3
# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""The ledger of deferred work.

A Gate 1 verdict can cut work from a plan. The planner records that work
in the ledger. Each item has a packet id, a reason, and the criteria that
unblock it. A packet lists the items that its plan left out.
An item stays in the ledger until a packet file takes its id.

The project file names the ledger in architecture.deferred_ledger.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import projectfile
from paths import PACKETS_DIR


def ledger_path(project: dict) -> str | None:
    """Return the ledger path of the project file, or None when it names no ledger."""
    path = project["architecture"].get("deferred_ledger")
    return path if isinstance(path, str) else None


def read(root: Path, project: dict) -> tuple[Any, list[str]]:
    """Return the ledger document with the project tokens filled in, and the read errors."""
    relative = ledger_path(project)
    if relative is None:
        return {"deferred": []}, []
    path = root / relative
    if not path.is_file():
        return None, [f"missing deferred ledger {relative}"]
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, [f"{relative}: invalid JSON: {exc}"]
    return projectfile.expand_placeholders(document, project), []


def items(root: Path, project: dict) -> tuple[list[dict], list[str]]:
    """Return the items of the ledger, and the read errors."""
    document, errors = read(root, project)
    rows = document.get("deferred") if isinstance(document, dict) else None
    if errors or not isinstance(rows, list):
        return [], errors or [f"{ledger_path(project)} needs a deferred list"]
    return [row for row in rows if isinstance(row, dict)], []


def ledger_errors(
    rows: list[dict], root: Path, use_cases: set[str], machines: set[str] | None = None
) -> list[str]:
    """Return the failure lines for a ledger that matches its schema."""
    errors: list[str] = []
    seen: set[Any] = set()
    known_machines = machines if machines is not None else set()
    for row in rows:
        item_id = row.get("id")
        if item_id in seen:
            errors.append(f"deferred item {item_id} is in the ledger twice")
        seen.add(item_id)
        if _packet_file(root, item_id).is_file():
            errors.append(
                f"deferred item {item_id} is also a packet file. Remove the item from the ledger."
            )
        for use_case in row.get("use_cases", []):
            if use_case not in use_cases:
                errors.append(f"deferred item {item_id} cites the unknown use case {use_case}")
        for machine in row.get("state_machines", []):
            if machine not in known_machines:
                errors.append(
                    f"deferred item {item_id} cites the unknown state machine {machine}"
                )
    return errors


def payload_errors(payload: dict, project: dict, root: Path | None) -> list[str]:
    """Each deferred item of a packet is in the ledger, or is a packet file."""
    listed = payload.get("deferred_items")
    if payload.get("gate") != "PACKET" or not isinstance(listed, list) or root is None:
        return []
    rows, errors = items(root, project)
    if errors:
        return errors
    known = {row.get("id") for row in rows}
    for item_id in listed:
        if item_id == payload.get("packet_id"):
            errors.append(f"deferred item {item_id} is the packet itself")
        elif item_id not in known and not _packet_file(root, item_id).is_file():
            errors.append(
                f"deferred item {item_id} is not in the ledger and is not a packet file"
            )
    return errors


def use_cases(root: Path, project: dict) -> set[str]:
    """Return the use cases that the items of the ledger cite."""
    rows, _errors = items(root, project)
    return {
        use_case
        for row in rows
        for use_case in row.get("use_cases", [])
        if isinstance(use_case, str)
    }


def state_machines(root: Path, project: dict) -> set[str]:
    """Return the state machines that the items of the ledger cite."""
    rows, _errors = items(root, project)
    return {
        machine
        for row in rows
        for machine in row.get("state_machines", [])
        if isinstance(machine, str)
    }


def _packet_file(root: Path, item_id: Any) -> Path:
    return root / PACKETS_DIR / f"{item_id}.json"
