#!/usr/bin/env python3
# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Rules on the project file that a schema cannot state.

The schema is docs/governance/schemas/project.schema.json.
The gate checker applies the schema first. Then it applies these rules.
"""

from __future__ import annotations

import re
from typing import Any

PLACEHOLDER_IDENTITY = {
    "name": "PROJECT-NAME",
    "full_name": "Replace with the full project name",
    "repository": "replace-me/project",
    "owner_login": "replace-me",
}
UNSET_LANGUAGE = "undecided"
OPTIONAL_BLOCKS = ("fleet",)
OPTIONAL_VALUES = {
    "hosts": ("local_engines",),
    "policy": ("gate2_round_limit", "locked_tests", "model_independence", "packet_limits"),
    "scope": ("other_branches",),
}

_LAYER_NAME = re.compile(r"^[a-z][a-z0-9-]*$")


def is_template(project: dict) -> bool:
    """True when each identity field still holds the template placeholder."""
    identity = project["project"]
    return all(identity.get(key) == value for key, value in PLACEHOLDER_IDENTITY.items())


def expand_placeholders(value: Any, project: dict) -> Any:
    """Replace project tokens. Examples stay free of a slug and a language id."""
    repository = project["project"]["repository"]
    base = f"https://github.com/{repository}"
    prefix = project["packet"]["id_prefix"]
    language = project.get("toolchain", {}).get("language", "undecided")

    def one(text: str) -> str:
        text = text.replace("{{repository}}", repository).replace("{{github_base}}", base)
        text = text.replace("{{toolchain_language}}", language)
        return re.sub(
            r"\{\{packet:([0-9]{4,})\}\}",
            lambda match: f"{prefix}-{match.group(1)}",
            text,
        )

    def walk(node: Any) -> Any:
        if isinstance(node, str):
            return one(node)
        if isinstance(node, list):
            return [walk(item) for item in node]
        if isinstance(node, dict):
            return {key: walk(item) for key, item in node.items()}
        return node

    return walk(value)


def plain(project: dict) -> dict:
    """Return a copy of the project file without its optional values.

    The examples do not follow the optional policies of a project.
    An example set names the values that it needs.
    """
    copy = {key: value for key, value in project.items() if key not in OPTIONAL_BLOCKS}
    for section, names in OPTIONAL_VALUES.items():
        copy[section] = {
            key: value for key, value in project[section].items() if key not in names
        }
    return copy


def overlay(project: dict, values: dict) -> dict:
    """Return a copy of the project file with the values of an example set.

    A value that is an object replaces only the keys that it names.
    """
    merged = dict(project)
    for key, value in values.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = {**merged[key], **value}
        else:
            merged[key] = value
    return merged


def path_is_protected(path: str, project: dict) -> bool:
    """True for a protected path pattern and for the toolchain pin file."""
    pin = project.get("toolchain", {}).get("pin_file")
    if isinstance(pin, str) and path == pin:
        return True
    return any(re.search(pattern, path) for pattern in project["scope"]["protected_path_patterns"])


def governance_paths(project: dict) -> list[str]:
    """One path from each part of the gate process. Each must be protected."""
    return [
        ".governance/project.json",
        "docs/governance/GOVERNANCE_LINUS.md",
        "docs/governance/schemas/common.schema.json",
        "docs/governance/examples/valid/gate1-pass.json",
        f".github/workflows/{project['ci']['workflow_file']}",
        "CODEOWNERS",
        "tools/gatecheck/gatecheck.py",
    ]


def semantic_errors(project: dict) -> list[str]:
    """Return the failure lines for a project file that matches the schema."""
    errors = _pattern_errors(project)
    if errors:
        return errors
    return (
        _ci_errors(project)
        + _layer_errors(project)
        + _import_rule_errors(project)
        + _construct_errors(project)
        + _protection_errors(project)
        + _ledger_errors(project)
        + fleet_errors(project)
        + _other_branch_errors(project)
        + _identity_errors(project)
    )


def _pattern_errors(project: dict) -> list[str]:
    groups = {
        "scope.protected_path_patterns": project["scope"]["protected_path_patterns"],
        "scope.amendment_path_patterns": project["scope"]["amendment_path_patterns"],
        "scope.other_branches": [
            item["pattern"]
            for item in project["scope"].get("other_branches", [])
            if isinstance(item, dict) and isinstance(item.get("pattern"), str)
        ],
        "gatekeeper.agent_id_pattern": [project["gatekeeper"]["agent_id_pattern"]],
        "owner.agent_id_pattern": [project["owner"]["agent_id_pattern"]],
    }
    errors: list[str] = []
    for label, patterns in groups.items():
        errors.extend(_regex_list_errors(label, patterns))
    return errors


def _other_branch_errors(project: dict) -> list[str]:
    """Each other-branch entry has allowed_files, or revert_only, and not both."""
    errors: list[str] = []
    for index, item in enumerate(project["scope"].get("other_branches", [])):
        if not isinstance(item, dict):
            continue
        has_files = "allowed_files" in item
        revert_only = item.get("revert_only") is True
        if has_files == revert_only:
            errors.append(
                f"scope.other_branches[{index}] needs allowed_files, or revert_only true"
            )
    return errors


def regex_problem(pattern: str) -> str | None:
    """Return the compile error text, or None when the pattern compiles."""
    try:
        re.compile(pattern)
    except re.error as exc:
        return str(exc)
    return None


def _ci_errors(project: dict) -> list[str]:
    ci = project["ci"]
    errors = [
        f"ci.check_commands has no command for the required check {name}"
        for name in ci["required_checks"]
        if name not in ci["check_commands"]
    ]
    if ci["test_check"] not in ci["required_checks"]:
        errors.append("ci.test_check must be one of ci.required_checks")
    errors.extend(_command_prefix_errors(project))
    gatekeeper = project["gatekeeper"]
    if re.fullmatch(gatekeeper["agent_id_pattern"], gatekeeper["persona_id"]) is None:
        errors.append("gatekeeper.persona_id does not match gatekeeper.agent_id_pattern")
    reports = [item is None for item in ci["evidence"].values()]
    if any(reports) and not all(reports):
        errors.append("ci.evidence must name the test report and the coverage report, or no report")
    return errors


def _command_prefix_errors(project: dict) -> list[str]:
    prefixes = project["verification"]["command_prefixes"]
    return [
        f"ci.check_commands.{name} does not start with a prefix in verification.command_prefixes"
        for name, command in project["ci"]["check_commands"].items()
        if not any(command.startswith(prefix) for prefix in prefixes)
    ]


def _layer_errors(project: dict) -> list[str]:
    layers = project["architecture"]["layers"]
    errors = [
        f"architecture.layers has the invalid layer name {name!r}"
        for name in layers
        if _LAYER_NAME.fullmatch(name) is None
    ]
    owned = [(path, name) for name, paths in layers.items() for path in paths]
    for index, (path_a, name_a) in enumerate(owned):
        for path_b, name_b in owned[index + 1 :]:
            if name_a != name_b and (path_a.startswith(path_b) or path_b.startswith(path_a)):
                errors.append(f"layer paths {path_a} and {path_b} overlap")
    return errors


def _import_rule_errors(project: dict) -> list[str]:
    architecture = project["architecture"]
    rules = architecture["import_rules"]
    layers = set(architecture["layers"])
    errors = _allowed_map_errors(rules["allowed"], layers)
    for layer, patterns in rules["forbidden"].items():
        if layer not in layers:
            errors.append(f"import_rules.forbidden names the unknown layer {layer}")
        errors.extend(_regex_list_errors(f"import_rules.forbidden.{layer}", patterns))
    errors.extend(_scanner_errors(rules, layers))
    return errors


def _allowed_map_errors(allowed: dict, layers: set[str]) -> list[str]:
    errors: list[str] = []
    if set(allowed) != layers:
        errors.append("import_rules.allowed needs one key for each layer in architecture.layers")
    for layer, targets in allowed.items():
        for target in targets:
            if target == layer:
                errors.append(f"import_rules.allowed.{layer} names itself")
            elif target not in layers:
                errors.append(f"import_rules.allowed.{layer} names the unknown layer {target}")
    if not errors and _has_cycle(allowed):
        errors.append("import_rules.allowed contains a cycle. Imports must have one direction.")
    return errors


def _has_cycle(graph: dict) -> bool:
    done: set[str] = set()
    active: set[str] = set()

    def visit(node: str) -> bool:
        if node in active:
            return True
        if node in done:
            return False
        active.add(node)
        found = any(visit(target) for target in graph.get(node, []))
        active.remove(node)
        done.add(node)
        return found

    return any(visit(node) for node in graph)


def _scanner_errors(rules: dict, layers: set[str]) -> list[str]:
    errors: list[str] = []
    owner: dict[str, int] = {}
    non_source = {item.lower() for item in rules["non_source_extensions"]}
    for index, scanner in enumerate(rules["scanners"]):
        label = f"import_rules.scanners[{index}]"
        for extension in scanner["extensions"]:
            key = extension.lower()
            if key in owner:
                errors.append(f"{label} reads {extension}, which scanner {owner[key]} also reads")
            owner.setdefault(key, index)
            if key in non_source:
                errors.append(f"{label} reads {extension}, which is in non_source_extensions")
        if scanner["parser"] == "regex":
            errors.extend(_regex_scanner_errors(label, scanner, layers))
    return errors


def _regex_scanner_errors(label: str, scanner: dict, layers: set[str]) -> list[str]:
    errors = _regex_list_errors(f"{label}.import_patterns", scanner["import_patterns"])
    for pattern in scanner["import_patterns"]:
        if regex_problem(pattern) is None and re.compile(pattern).groups < 1:
            errors.append(f"{label} import pattern {pattern!r} needs one group for the imported name")
    for layer, patterns in scanner["layer_patterns"].items():
        if layer not in layers:
            errors.append(f"{label}.layer_patterns names the unknown layer {layer}")
        errors.extend(_regex_list_errors(f"{label}.layer_patterns.{layer}", patterns))
    return errors


def _regex_list_errors(label: str, patterns: list[str]) -> list[str]:
    errors: list[str] = []
    for pattern in patterns:
        problem = regex_problem(pattern)
        if problem:
            errors.append(f"{label}: {pattern!r} is not a regular expression: {problem}")
    return errors


def _construct_errors(project: dict) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for construct in project["policy"]["forbidden_constructs"]:
        name = construct["id"]
        if name in seen:
            errors.append(f"policy.forbidden_constructs has the id {name} twice")
        seen.add(name)
        errors.extend(_regex_list_errors(f"policy.forbidden_constructs.{name}", [construct["pattern"]]))
    return errors


def _protection_errors(project: dict) -> list[str]:
    return [
        f"{path} must match scope.protected_path_patterns"
        for path in governance_paths(project)
        if not path_is_protected(path, project)
    ]


def _ledger_errors(project: dict) -> list[str]:
    """A worker packet must not change the ledger of deferred work."""
    ledger = project["architecture"].get("deferred_ledger")
    if ledger is None or path_is_protected(ledger, project):
        return []
    if any(re.search(pattern, ledger) for pattern in project["scope"]["amendment_path_patterns"]):
        return []
    return [
        "architecture.deferred_ledger must match scope.amendment_path_patterns. "
        "A worker packet must not change the ledger."
    ]


def fleet_errors(project: dict) -> list[str]:
    """Rules on the fleet block: three different gates, and no coder lane with a gate family."""
    fleet = project.get("fleet")
    if fleet is None:
        return []
    errors: list[str] = []
    seats = set(fleet["gates"].values())
    errors.extend(_gate_family_errors(fleet, seats))
    if project["policy"].get("model_independence") is not True:
        errors.append(
            "fleet needs policy.model_independence true. The gates use the model families."
        )
    errors.extend(_lane_list_errors(fleet["lanes"], seats, project))
    errors.extend(_role_family_errors(fleet, seats))
    return errors


def _role_family_errors(fleet: dict, seats: set[str]) -> list[str]:
    """fleet.planner and fleet.qa differ from each other, from each gate, and from each lane."""
    lanes = {lane["family"] for lane in fleet["lanes"]}
    planner = fleet.get("planner")
    qa = fleet.get("qa")
    errors = _one_role_family("planner", planner, seats, lanes)
    errors.extend(_one_role_family("qa", qa, seats, lanes))
    if isinstance(planner, str) and planner == qa:
        errors.append("fleet.qa has the model family of fleet.planner")
    return errors


def _one_role_family(name: str, family: Any, seats: set[str], lanes: set[str]) -> list[str]:
    if not isinstance(family, str):
        return []
    errors: list[str] = []
    if family in seats:
        errors.append(f"fleet.{name} has the model family of a gate ({family})")
    if family in lanes:
        errors.append(f"fleet.{name} has the model family of a lane ({family})")
    return errors


def _gate_family_errors(fleet: dict, seats: set[str]) -> list[str]:
    """Three families are the default. Only one_gatekeeper_family true permits one family."""
    if len(seats) == len(fleet["gates"]):
        return []
    if fleet.get("one_gatekeeper_family") is True and len(seats) == 1:
        return []
    return [
        "fleet.gates needs three different model families. One model does not have two gates."
    ]


def _lane_list_errors(lanes: list[dict], seats: set[str], project: dict) -> list[str]:
    kinds = {"LOCAL": project["hosts"]["local_kinds"], "CLOUD": project["hosts"]["cloud_kinds"]}
    local_only = set(project["lane"]["local_only_requires"])
    errors: list[str] = []
    seen: set[str] = set()
    for lane in lanes:
        label = f"fleet lane {lane['id']}"
        runtime = lane["runtime"]
        if lane["id"] in seen:
            errors.append(f"{label} is in the list twice")
        seen.add(lane["id"])
        if not lane["id"].startswith(runtime.lower() + "-"):
            errors.append(
                f"{label} has runtime {runtime}. Its id must start with {runtime.lower()}-"
            )
        if lane["family"] in seats:
            errors.append(
                f"{label} has the model family of a gate ({lane['family']}). "
                "A gate model writes no product code."
            )
        if lane["host_kind"] not in kinds[runtime]:
            errors.append(f"{label} host kind {lane['host_kind']} does not match runtime {runtime}")
        if runtime != "LOCAL" and local_only & set(lane["provides"]):
            errors.append(f"{label} is not LOCAL but provides a local-only capability")
    return errors


def _identity_errors(project: dict) -> list[str]:
    identity = project["project"]
    unset = sorted(
        key for key, value in PLACEHOLDER_IDENTITY.items() if identity.get(key) == value
    )
    if not unset:
        return []
    if len(unset) < len(PLACEHOLDER_IDENTITY):
        return [f"project.{key} still holds the template placeholder" for key in unset]
    return _template_errors(project)


def _template_errors(project: dict) -> list[str]:
    """A template has no product stack. Set the identity, then choose the stack."""
    toolchain = project["toolchain"]
    errors: list[str] = []
    if toolchain["language"] != UNSET_LANGUAGE:
        errors.append("toolchain.language is set but the project identity is a placeholder")
    if toolchain["pin_file"] is not None:
        errors.append("toolchain.pin_file is set but the project identity is a placeholder")
    if project["architecture"]["import_rules"]["scanners"]:
        errors.append("import_rules.scanners is set but the project identity is a placeholder")
    if any(value is not None for value in project["ci"]["evidence"].values()):
        errors.append("ci.evidence is set but the project identity is a placeholder")
    if project["policy"]["forbidden_constructs"]:
        errors.append("policy.forbidden_constructs is set but the project identity is a placeholder")
    return errors
