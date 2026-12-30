#!/usr/bin/env python3
# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Measure the facts that a gate verdict records.

The pull request check reads the diff, the packet, the tests, and the tree
from Git commits. It gives the head SHA, the base SHA, the file list,
and the scope result for the packet.
The report check reads a test report and a coverage report from CI.
A gatekeeper copies these lines. A gatekeeper does not estimate them.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import subprocess
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Any, Mapping

import payloadrules
import projectfile
import repofiles
from paths import PACKETS_DIR
DEFAULT_BASE = "origin/main"
NOT_PRODUCT_PREFIXES = ("docs/", ".governance/", ".github/", "tools/gatecheck/")
IGNORED_STATUS = {"skipped", "disabled", "ignored", "notrun"}


class Findings:
    """Evidence lines and failure lines from one check."""

    def __init__(self) -> None:
        self.facts: list[str] = []
        self.errors: list[str] = []

    def fact(self, line: str) -> None:
        self.facts.append(line)

    def error(self, line: str) -> None:
        self.errors.append(line)


class GitError(Exception):
    """Git could not answer."""


def pull_request(
    root: Path,
    project: dict,
    base_ref: str | None = None,
    branch: str | None = None,
    env: Mapping[str, str] | None = None,
    head: str | None = None,
) -> Findings:
    """Check the commits between the base and the head commit."""
    env = os.environ if env is None else env
    found = Findings()
    try:
        _measure(found, root, project, base_ref or _default_base(env), branch, env, head)
    except GitError as exc:
        found.error(str(exc))
    return found


def _measure(
    found: Findings,
    root: Path,
    project: dict,
    base_ref: str,
    branch: str | None,
    env: Mapping[str, str],
    head_ref: str | None,
) -> None:
    branch = branch or env.get("GITHUB_HEAD_REF") or _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    head = _resolve_head(root, head_ref)
    base = _resolve(root, base_ref)
    merge_base = _git(root, "merge-base", head, base)
    found.fact(f"head_sha {head}")
    found.fact(f"base_sha {base} ({base_ref})")
    _check_fresh(found, base_ref, base, merge_base)
    changed = _changed_files(root, merge_base, head)
    protected = [path for path in changed if projectfile.path_is_protected(path, project)]
    found.fact(f"commits_in_pr {_git(root, 'rev-list', '--count', f'{merge_base}..{head}')}")
    found.fact(f"files_modified {len(changed)}")
    for path in changed:
        found.fact(f"modified {path}" + (" (protected)" if path in protected else ""))
    found.fact(f"touches_protected_paths {'true' if protected else 'false'}")
    _check_branch(found, root, project, branch, (merge_base, head), changed, protected, base)


def _default_base(env: Mapping[str, str]) -> str:
    name = env.get("GITHUB_BASE_REF")
    return f"origin/{name}" if name else DEFAULT_BASE


def _resolve(root: Path, ref: str) -> str:
    try:
        return _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    except GitError:
        raise GitError(f"base ref {ref} does not exist. Fetch the base branch.") from None


def _resolve_head(root: Path, head_ref: str | None) -> str:
    if head_ref is None:
        return _git(root, "rev-parse", "HEAD")
    try:
        return _git(root, "rev-parse", "--verify", "--quiet", f"{head_ref}^{{commit}}")
    except GitError:
        raise GitError(f"head ref {head_ref} does not exist.") from None


def _check_fresh(found: Findings, base_ref: str, base: str, merge_base: str) -> None:
    fresh = merge_base == base
    found.fact(f"merge_base_is_main_head {'true' if fresh else 'false'}")
    if not fresh:
        found.error(
            f"STALE_BASE: the merge base {merge_base} is not the head of {base_ref}. "
            "Rebase the branch and push it."
        )


def _changed_files(root: Path, merge_base: str, head: str) -> list[str]:
    text = _git(root, "diff", "--name-only", "--no-renames", "-z", merge_base, head, strip=False)
    return sorted(item for item in text.split("\0") if item)


def _check_branch(
    found: Findings,
    root: Path,
    project: dict,
    branch: str,
    commits: tuple[str, str],
    changed: list[str],
    protected: list[str],
    base: str,
) -> None:
    """Apply the packet rules to the diff from the merge base to the head."""
    merge_base = commits[0]
    packet_id = _packet_id(branch, project)
    if packet_id is None and branch.startswith("pkt/"):
        found.error(
            f"branch {branch} starts with pkt/ but does not name a packet. "
            "Use pkt/<packet id>-<slug> with lower-case letters, digits, and hyphens."
        )
        return
    if packet_id is None:
        _check_other_branch(found, root, project, branch, commits, changed, base)
        return
    packet = _load_packet(found, root, packet_id, merge_base, commits[1])
    if packet is None:
        return
    _check_new_packet_privilege(found, root, packet_id, packet, merge_base)
    _check_scope(found, project, packet_id, packet, changed, protected)
    _check_binary_files(found, root, packet, changed, commits)
    locked = _locked_files(found, root, packet_id, packet, commits[1])
    _check_planned_tests(found, root, packet_id, packet, locked, commits[1])
    _check_size(found, root, project, packet_id, packet, commits)


def _packet_id(branch: str, project: dict) -> str | None:
    prefix = re.escape(project["packet"]["id_prefix"])
    match = re.fullmatch(rf"pkt/({prefix}-[0-9]{{4,}})-[a-z0-9]+(?:-[a-z0-9]+)*", branch)
    return match.group(1) if match else None


def _check_other_branch(
    found: Findings,
    root: Path,
    project: dict,
    branch: str,
    commits: tuple[str, str],
    changed: list[str],
    base: str,
) -> None:
    """Apply the other-branch rules. The template keeps a notice."""
    if projectfile.is_template(project):
        found.fact(
            f"branch {branch} is not a packet branch. The packet scope rules do not apply. "
            "The owner must review this pull request."
        )
        return
    rule = _other_branch_rule(project, branch)
    if rule is None:
        found.error(
            f"NOT_A_PACKET_BRANCH: branch {branch} is not a packet branch "
            "and does not match scope.other_branches."
        )
        return
    if rule.get("revert_only") is True:
        _check_revert_only(found, root, branch, commits, base)
        return
    _check_other_allowed(found, branch, rule, changed)


def _other_branch_rule(project: dict, branch: str) -> dict | None:
    for item in project["scope"].get("other_branches", []):
        if isinstance(item, dict) and re.search(item.get("pattern", ""), branch):
            return item
    return None


def _check_other_allowed(found: Findings, branch: str, rule: dict, changed: list[str]) -> None:
    allowed = [item for item in rule.get("allowed_files", []) if isinstance(item, str)]
    outside = [
        path
        for path in changed
        if not any(payloadrules.paths_overlap(entry, path) for entry in allowed)
    ]
    for path in outside:
        found.error(f"SCOPE_VIOLATION: {path} is not in the allowed_files of branch {branch}")
    if not outside:
        found.fact(f"each modified file is in the allowed_files of branch {branch}")


def _check_revert_only(
    found: Findings, root: Path, branch: str, commits: tuple[str, str], base: str
) -> None:
    merge_base, head = commits
    inverse = _diff_text(root, head, merge_base)
    if inverse and _matches_base_commit(root, base, inverse):
        found.fact(f"branch {branch} is the exact inverse of one commit on the base branch")
        return
    found.error(
        f"REVERT_NOT_INVERSE: branch {branch} is revert_only. "
        "Its diff must be the exact inverse of one commit on the base branch."
    )


def _matches_base_commit(root: Path, base: str, inverse: str) -> bool:
    for commit in _git(root, "rev-list", "--no-merges", base).splitlines():
        parent = _commit_parent(root, commit)
        if parent is not None and _diff_text(root, parent, commit) == inverse:
            return True
    return False


def _commit_parent(root: Path, commit: str) -> str | None:
    try:
        return _git(root, "rev-parse", "--verify", "--quiet", f"{commit}^")
    except GitError:
        return None


def _diff_text(root: Path, left: str, right: str) -> str:
    return _git(root, "diff", "--no-renames", "--binary", left, right, strip=False)


def _load_packet(
    found: Findings, root: Path, packet_id: str, merge_base: str, head: str
) -> dict | None:
    """Read the packet from the base commit. A branch cannot widen its own scope.

    When the packet is new, read it from the head commit. Do not read the work tree.
    """
    relative = f"{PACKETS_DIR}/{packet_id}.json"
    text = _commit_text(root, merge_base, relative)
    if text is not None:
        found.fact(f"packet {packet_id} is read from the base commit")
    else:
        text = _commit_text(root, head, relative)
        if text is None:
            found.error(f"no packet file {relative} for this branch")
            return None
        found.fact(f"packet {packet_id} is new on this branch")
    try:
        packet = payloadrules.json_object(text)
    except ValueError as exc:
        found.error(f"{relative}: {exc}")
        return None
    if packet.get("status") != "READY":
        found.error(f"packet {packet_id} is not READY. Do not code a packet that is not READY.")
        return None
    return packet


def _check_new_packet_privilege(
    found: Findings, root: Path, packet_id: str, packet: dict, merge_base: str
) -> None:
    """A packet that is new on its branch cannot use a privilege of the base."""
    relative = f"{PACKETS_DIR}/{packet_id}.json"
    if _commit_text(root, merge_base, relative) is not None:
        return
    used = _privileges_in(packet)
    if not used:
        return
    found.error(
        f"PRIVILEGE_NOT_ON_BASE: packet {packet_id} is new on this branch and uses {used}. "
        "File the packet on the base branch first."
    )


def _privileges_in(packet: dict) -> str:
    names = []
    if packet.get("gatekeeper_packet") is True:
        names.append("gatekeeper_packet")
    if packet.get("architecture_change") is True:
        names.append("architecture_change")
    if payloadrules.size_is_waived(packet):
        names.append("size_waiver")
    return ", ".join(names)


def _check_scope(
    found: Findings,
    project: dict,
    packet_id: str,
    packet: dict,
    changed: list[str],
    protected: list[str],
) -> None:
    allowed = payloadrules.allowed_files(packet)
    outside = [
        path
        for path in changed
        if not any(payloadrules.paths_overlap(entry, path) for entry in allowed)
    ]
    for path in outside:
        found.error(f"SCOPE_VIOLATION: {path} is not in the allowed_files of {packet_id}")
    _check_protected(found, packet, protected)
    if packet.get("architecture_change") is not True:
        for path in _architecture_paths(changed, project):
            found.error(
                f"{path} is an architecture path. It needs its own packet "
                "with architecture_change true."
            )
    if not outside:
        found.fact(f"each modified file is in the allowed_files of {packet_id}")


def _check_protected(found: Findings, packet: dict, protected: list[str]) -> None:
    if packet.get("gatekeeper_packet") is not True:
        for path in protected:
            found.error(f"PROTECTED_PATH: {path} needs a packet with gatekeeper_packet true")
        return
    for line in payloadrules.gatekeeper_packet_role_errors(packet):
        found.error(line)


def _check_binary_files(
    found: Findings,
    root: Path,
    packet: dict,
    changed: list[str],
    commits: tuple[str, str],
) -> None:
    """A binary file must be named exactly in allowed_files."""
    allowed = set(payloadrules.allowed_files(packet))
    for path in _binary_paths(root, *commits):
        if path in changed and path not in allowed:
            found.error(
                f"BINARY_FILE: {path} is a binary file. "
                "Name that exact file in allowed_files."
            )


def _binary_paths(root: Path, merge_base: str, head: str) -> list[str]:
    text = _git(root, "diff", "--numstat", "--no-renames", "-z", merge_base, head, strip=False)
    found: list[str] = []
    for row in text.split("\0"):
        fields = row.split("\t", 2)
        if len(fields) == 3 and fields[0] == "-" and fields[1] == "-":
            found.append(fields[2])
    return found


def _check_size(
    found: Findings,
    root: Path,
    project: dict,
    packet_id: str,
    packet: dict,
    commits: tuple[str, str],
) -> None:
    """Measure the files and the changed lines outside test_paths. Apply the limits.

    Gate 1 judged the locked tests. They are not in the count.
    """
    locked = payloadrules.locked_paths(packet)
    sizes = [
        lines
        for path, lines in _changed_lines(root, *commits)
        if not any(payloadrules.path_covers(entry, path) for entry in locked)
    ]
    found.fact(f"lines_changed {sum(sizes)}")
    if payloadrules.size_is_waived(packet):
        found.fact(f"size_waiver is granted for {packet_id}. The size limits do not apply.")
        return
    measured = (
        ("max_files", len(sizes), "files are modified"),
        ("max_changed_lines", sum(sizes), "lines are changed"),
    )
    for name, value, text in measured:
        limit = payloadrules.packet_limit(project, name)
        if limit is not None and value > limit:
            found.error(
                f"PACKET_TOO_LARGE: {value} {text} outside test_paths. The limit is {limit}. "
                "Split the packet, or let the gatekeeper record size_waiver in the packet file."
            )


def _changed_lines(root: Path, merge_base: str, head: str) -> list[tuple[str, int]]:
    """Return each changed file with its count of added and removed lines."""
    text = _git(root, "diff", "--numstat", "--no-renames", "-z", merge_base, head, strip=False)
    rows: list[tuple[str, int]] = []
    for row in text.split("\0"):
        fields = row.split("\t", 2)
        if len(fields) == 3:
            counts = [int(item) if item.isdigit() else 0 for item in fields[:2]]
            rows.append((fields[2], sum(counts)))
    return rows


def _architecture_paths(changed: list[str], project: dict) -> list[str]:
    prefixes = project["architecture"]["change_paths"]
    return [path for path in changed if any(_under(path, prefix) for prefix in prefixes)]


def _locked_files(
    found: Findings, root: Path, packet_id: str, packet: dict, head: str
) -> list[str] | None:
    """Print one hash of the locked tests of the head commit.

    Return the paths of those files. Return None when the packet names no test_paths.
    The hash reads the commit, not the work tree. It changes when a file under
    test_paths changes its text, its name, or its mode.
    """
    paths = payloadrules.locked_paths(packet)
    if not paths:
        found.fact(f"packet {packet_id} names no test_paths. Its tests are not locked.")
        return None
    entries = _tree_entries(root, paths, head)
    found.fact(f"test_files {len(entries)}")
    if not entries:
        found.error(
            f"LOCKED_TESTS_MISSING: no file is under the test_paths of {packet_id}. "
            "Push the red tests before the code."
        )
        return []
    listing = "".join(f"{mode} {blob}\t{path}\n" for path, mode, blob in entries)
    found.fact(f"tests_hash {hashlib.sha256(listing.encode('utf-8')).hexdigest()}")
    return [path for path, _mode, _blob in entries]


def _tree_entries(root: Path, paths: list[str], head: str) -> list[tuple[str, str, str]]:
    """Return the path, the mode, and the blob id of each file under the paths at the head."""
    text = _git(root, "ls-tree", "-r", "-z", head, "--", *paths, strip=False)
    entries: set[tuple[str, str, str]] = set()
    for row in text.split("\0"):
        meta, _tab, path = row.partition("\t")
        fields = meta.split(" ")
        if path and len(fields) == 3 and fields[1] == "blob":
            entries.add((path, fields[0], fields[2]))
    return sorted(entries)


def _check_planned_tests(
    found: Findings,
    root: Path,
    packet_id: str,
    packet: dict,
    locked: list[str] | None,
    head: str,
) -> None:
    """Each test that the plan names must be in the tree by name.

    When the tests are locked, the name must be in a file under test_paths.
    """
    names = sorted(payloadrules.regression_test_names(packet))
    if not names:
        return
    where = "product file" if locked is None else "file under test_paths"
    text = "\n".join(_tree_text(root, head, locked))
    missing = [name for name in names if not _has_word(text, name)]
    for name in missing:
        found.error(
            f"REGRESSION_TEST_MISSING: the plan of {packet_id} names {name}, "
            f"but no {where} contains that name"
        )
    if not missing:
        place = "tree" if locked is None else "locked tests"
        found.fact(f"each of the {len(names)} planned regression tests is in the {place}")


def _tree_text(root: Path, head: str, only: list[str] | None = None) -> list[str]:
    """Return the text of each product file, or of each listed file, at the head commit."""
    texts: list[str] = []
    for relative in _commit_files(root, head) if only is None else only:
        if only is None and relative.startswith(NOT_PRODUCT_PREFIXES):
            continue
        text = _commit_text(root, head, relative)
        if text is not None:
            texts.append(text)
    return texts


def _commit_files(root: Path, commit: str) -> list[str]:
    """Return each file path in the tree of one commit."""
    text = _git(root, "ls-tree", "-r", "--name-only", "-z", commit, strip=False)
    return [item for item in text.split("\0") if item]


def _commit_text(root: Path, commit: str, relative: str) -> str | None:
    """Return the UTF-8 text of one path at one commit. Return None when Git cannot read it."""
    try:
        raw = _git_bytes(root, "show", f"{commit}:{relative}")
    except GitError:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _has_word(text: str, name: str) -> bool:
    last = re.split(r"[.:]", name)[-1]
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(last)}(?![A-Za-z0-9_])", text) is not None


def _under(path: str, prefix: str) -> bool:
    return path.startswith(prefix) if prefix.endswith("/") else path == prefix


def _git(root: Path, *args: str, strip: bool = True) -> str:
    text = _git_bytes(root, *args).decode("utf-8", "surrogateescape")
    return text.strip() if strip else text


def _git_bytes(root: Path, *args: str) -> bytes:
    try:
        done = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            env=repofiles.git_env(),
            check=False,
        )
    except OSError as exc:
        raise GitError(f"git is not available: {exc}") from None
    if done.returncode != 0:
        detail = done.stderr.decode("utf-8", "replace").strip()
        raise GitError(f"git {args[0]} failed: {detail}")
    return done.stdout


def reports(root: Path, project: dict) -> Findings:
    """Check the test report and the coverage report that the project file names."""
    found = Findings()
    evidence = project["ci"]["evidence"]
    test_report = evidence["test_report"]
    coverage_report = evidence["coverage_report"]
    if test_report is None and coverage_report is None:
        found.error(
            "ci.evidence names no report. Set test_report and coverage_report in the project file."
        )
        return found
    if test_report is not None:
        _check_test_report(found, root, test_report)
    if coverage_report is not None:
        _check_coverage_report(found, root, coverage_report, project)
    return found


def _check_test_report(found: Findings, root: Path, relative: str) -> None:
    """Count the test cases of a JUnit XML report. No test can be ignored."""
    document = _parse_xml(found, root, relative)
    if document is None:
        return
    cases = list(document.iter("testcase"))
    failed = sum(1 for case in cases if _has_child(case, ("failure", "error")))
    ignored = sum(1 for case in cases if _is_ignored(case))
    found.fact(f"total_tests {len(cases)}")
    found.fact(f"failed_tests {failed}")
    found.fact(f"ignored_tests {ignored}")
    if not cases:
        found.error(f"{relative} records no test")
    if failed:
        found.error(f"{relative} records {failed} failed tests")
    if ignored:
        found.error(
            f"{relative} records {ignored} ignored tests. "
            "A skipped test and an expected failure are ignored tests."
        )


def _has_child(case: ElementTree.Element, names: tuple[str, ...]) -> bool:
    return any(case.find(name) is not None for name in names)


def _is_ignored(case: ElementTree.Element) -> bool:
    if case.find("skipped") is not None:
        return True
    return (case.get("status") or "").lower() in IGNORED_STATUS


def _check_coverage_report(found: Findings, root: Path, relative: str, project: dict) -> None:
    percent = _coverage_percent(found, root, relative)
    if percent is None:
        return
    floor = project["policy"]["coverage_floor_percent"]
    shown = math.floor(percent * 100) / 100
    found.fact(f"line_percentage {shown:.2f} (floor {floor})")
    if percent < floor:
        found.error(f"COVERAGE_BELOW_FLOOR: {shown:.2f} is below the floor {floor}")


def _coverage_percent(found: Findings, root: Path, relative: str) -> float | None:
    """Read Cobertura XML, JaCoCo XML, or LCOV text. Return the line percentage."""
    path = root / relative
    if not path.is_file():
        found.error(f"missing coverage report {relative}")
        return None
    data = path.read_bytes()
    if data.lstrip().startswith(b"<"):
        try:
            counts = _xml_line_counts(ElementTree.fromstring(data))
        except ElementTree.ParseError as exc:
            found.error(f"{relative} is not XML: {exc}")
            return None
    else:
        counts = _lcov_line_counts(data.decode("utf-8", "replace"))
    if counts is None or counts[1] <= 0:
        found.error(f"{relative} is not a Cobertura, JaCoCo, or LCOV report with line counts")
        return None
    return 100.0 * counts[0] / counts[1]


def _xml_line_counts(document: ElementTree.Element) -> tuple[float, float] | None:
    if document.tag == "coverage":
        return _cobertura_counts(document)
    if document.tag == "report":
        for counter in document.findall("counter"):
            if counter.get("type") == "LINE":
                covered = _number(counter.get("covered"))
                missed = _number(counter.get("missed"))
                if covered is not None and missed is not None:
                    return covered, covered + missed
    return None


def _cobertura_counts(document: ElementTree.Element) -> tuple[float, float] | None:
    valid = _number(document.get("lines-valid"))
    covered = _number(document.get("lines-covered"))
    if valid is not None and covered is not None and valid > 0:
        return covered, valid
    rate = _number(document.get("line-rate"))
    if rate is not None:
        return rate * 100.0, 100.0
    return None


def _lcov_line_counts(text: str) -> tuple[float, float] | None:
    found = sum(int(value) for value in re.findall(r"^LF:(\d+)\s*$", text, re.MULTILINE))
    hit = sum(int(value) for value in re.findall(r"^LH:(\d+)\s*$", text, re.MULTILINE))
    if found == 0:
        return None
    return float(hit), float(found)


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_xml(found: Findings, root: Path, relative: str) -> ElementTree.Element | None:
    path = root / relative
    if not path.is_file():
        found.error(f"missing report {relative}")
        return None
    try:
        return ElementTree.parse(path).getroot()
    except ElementTree.ParseError as exc:
        found.error(f"{relative} is not XML: {exc}")
        return None
