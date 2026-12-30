#!/usr/bin/env python3
# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Checks on the repository tree.

Each function reads the project values from .governance/project.json.
Each function returns a list of failure lines. An empty list is success.
This module does not name a product or a product language.
"""

from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath

import yamlsubset

TEMPLATE_DIRS = ("docs/governance", ".github", "tools/gatecheck")
WORKFLOWS_DIR = ".github/workflows/"
PRODUCT_CI_PATHS = (WORKFLOWS_DIR, ".github/dependabot.yml")
RULESET_PATH = ".github/rulesets/main.json"
ISSUE_FORM = ".github/ISSUE_TEMPLATE/work-packet.yml"
REQUIRED_RULES = (
    "deletion",
    "non_fast_forward",
    "required_linear_history",
    "pull_request",
    "required_status_checks",
)
ENV_EXAMPLE_SUFFIXES = (".example", ".sample", ".template")
PERMITTED_EVENTS = ("pull_request", "push")
WORKER_TEXT_EVENTS = (
    "issue_comment",
    "pull_request_review",
    "pull_request_review_comment",
    "commit_comment",
    "issues",
    "discussion",
    "discussion_comment",
)
CI_PERMISSIONS = {"contents": "read"}
REVIEW_FLAGS = (
    "dismiss_stale_reviews_on_push",
    "require_code_owner_review",
    "require_last_push_approval",
)

_USES = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?([^'\"\s]+)['\"]?\s*$", re.MULTILINE)


def _banned_patterns() -> tuple[re.Pattern[str], ...]:
    """Build the denylist without placing those words in this file."""
    parts = (
        ("ka", "te"),
        ("ktext", "editor"),
        (r"\b", "kd", "e", r"\b"),
        ("mac", "os"),
        ("mac", "book"),
        ("ap", "fs"),
        ("met", "al"),
        ("upstream", "/"),
        ("clip", "py"),
        (r"\b", "car", "go", r"\b"),
        ("rust-", "toolchain"),
        ("rust", "fmt"),
        ("owner_", "mac", "book"),
    )
    return tuple(re.compile("".join(item), re.IGNORECASE) for item in parts)


def under(path: str, prefix: str) -> bool:
    """True when path is the prefix file, or sits in the prefix directory."""
    if prefix.endswith("/"):
        return path.startswith(prefix)
    return path == prefix or path.startswith(prefix + "/")


def top_level_errors(files: list[str], project: dict) -> list[str]:
    allowed = set(project["scope"]["allowed_top_level"])
    names = sorted({path.split("/", 1)[0] for path in files})
    return [
        f"top-level path {name} is not in the project config"
        for name in names
        if name not in allowed
    ]


CODEOWNERS_PATHS = ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS")


def codeowners_errors(root: Path, files: list[str], project: dict) -> list[str]:
    """The root file must exist. Each rule must name the owner login."""
    present = [path for path in CODEOWNERS_PATHS if path in files]
    if "CODEOWNERS" not in present:
        return ["missing CODEOWNERS at the repository root"]
    errors = [
        f"{path} must not exist. Keep one CODEOWNERS file at the repository root."
        for path in present
        if path != "CODEOWNERS"
    ]
    login = "@" + project["project"]["owner_login"].lower()
    rules = _codeowners_rules(_read_text(root / "CODEOWNERS"))
    if not any(pattern == "*" for pattern, _owners in rules):
        errors.append("CODEOWNERS needs a rule for *")
    for pattern, owners in rules:
        if login not in owners:
            errors.append(f"CODEOWNERS rule {pattern} does not name {login}")
    return errors


def _codeowners_rules(text: str) -> list[tuple[str, list[str]]]:
    rules: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        parts = line.split("#", 1)[0].split()
        if parts:
            rules.append((parts[0], [owner.lower() for owner in parts[1:]]))
    return rules


def workflow_errors(root: Path, files: list[str], project: dict) -> list[str] | None:
    """Check the CI workflow and the hardening of each workflow file.

    Return None when the repository has no .github directory.
    """
    if not any(path.startswith(".github/") for path in files):
        return None
    name = WORKFLOWS_DIR + project["ci"]["workflow_file"]
    if name not in files:
        return [f"missing {name}"]
    errors = _subset_errors(root, name)
    text = _read_text(root / name)
    code = _yaml_code(text)
    errors.extend(_ci_workflow_errors(code, project))
    errors.extend(_ci_structure_errors(text, project))
    errors.extend(_ci_permission_errors(text))
    for path in files:
        if path.startswith(WORKFLOWS_DIR) and path.endswith((".yml", ".yaml")):
            if path != name:
                errors.extend(_subset_errors(root, path))
            workflow_text = _read_text(root / path)
            code = _yaml_code(workflow_text)
            errors.extend(f"{path}: {item}" for item in _hardening_errors(code))
            errors.extend(f"{path}: {item}" for item in _script_errors(workflow_text))
    return errors


def _subset_errors(root: Path, relative: str) -> list[str]:
    """Text outside the YAML subset is an error."""
    try:
        yamlsubset.load(_read_text(root / relative))
    except yamlsubset.YamlSubsetError as exc:
        return [f"{relative}: YAML subset: {exc}"]
    return []


def _yaml_code(text: str) -> str:
    """Return the workflow text without comments."""
    lines = [
        re.sub(r"\s+#.*$", "", line)
        for line in text.splitlines()
        if not line.lstrip().startswith("#")
    ]
    return "\n".join(lines) + "\n"


def _ci_workflow_errors(code: str, project: dict) -> list[str]:
    """The CI workflow gives the evidence for one exact commit."""
    job = project["ci"]["job_name"]
    errors: list[str] = []
    if f"\n  {job}:\n" not in code or f"\n    name: {job}\n" not in code:
        errors.append(f"workflow job name must be {job}")
    if "pull_request:" not in code:
        errors.append("workflow must run on pull_request")
    for command in project["ci"]["check_commands"].values():
        if command not in code:
            errors.append(f"workflow is missing command: {command}")
    if re.search(r"cancel-in-progress:\s*true", code):
        errors.append("workflow must not cancel a run. Each run is evidence for one commit.")
    if "github.event.pull_request.head.sha" not in code:
        errors.append("workflow must check out github.event.pull_request.head.sha")
    if not re.search(r"fetch-depth:\s*0\b", code):
        errors.append("workflow checkout needs fetch-depth: 0 for the pull request check")
    return errors


def _ci_structure_errors(text: str, project: dict) -> list[str]:
    """Each required check is one step. The run value is the exact command."""
    try:
        data = yamlsubset.load(text)
    except yamlsubset.YamlSubsetError:
        return []
    if not isinstance(data, dict):
        return ["workflow must be a mapping"]
    errors = _ci_flag_errors(data)
    job = _required_job(data, project)
    if job is None:
        return errors
    if "if" in job:
        errors.append("the checker rejects an if on the required job")
    steps = job.get("steps")
    if not isinstance(steps, list):
        return errors
    errors.extend(_required_step_errors(steps, project))
    errors.extend(_scope_order_errors(steps, project))
    return errors


def _required_job(data: dict, project: dict) -> dict | None:
    jobs = data.get("jobs")
    if not isinstance(jobs, dict):
        return None
    job = jobs.get(project["ci"]["job_name"])
    return job if isinstance(job, dict) else None


def _ci_flag_errors(data: dict) -> list[str]:
    errors: list[str] = []
    jobs = data.get("jobs")
    if not isinstance(jobs, dict):
        return errors
    for job in jobs.values():
        errors.extend(_job_flag_errors(job))
    return errors


def _job_flag_errors(job: object) -> list[str]:
    if not isinstance(job, dict):
        return []
    errors: list[str] = []
    if "continue-on-error" in job:
        errors.append("the checker rejects continue-on-error")
    for step in job.get("steps") or []:
        errors.extend(_step_flag_errors(step))
    return errors


def _step_flag_errors(step: object) -> list[str]:
    if not isinstance(step, dict):
        return []
    errors: list[str] = []
    if "continue-on-error" in step:
        errors.append("the checker rejects continue-on-error")
    run = step.get("run")
    if isinstance(run, str) and "${{" in run:
        errors.append("the checker rejects ${{ in a run value")
    return errors


def _required_step_errors(steps: list, project: dict) -> list[str]:
    errors: list[str] = []
    commands = project["ci"]["check_commands"]
    for name in project["ci"]["required_checks"]:
        matched = [
            step for step in steps if isinstance(step, dict) and step.get("name") == name
        ]
        if len(matched) != 1:
            errors.append(f"required check {name} is one step")
            continue
        if matched[0].get("run") != commands.get(name):
            errors.append(f"required check {name} must run the exact command")
    return errors


def _scope_order_errors(steps: list, project: dict) -> list[str]:
    """The scope step comes before the test step by its position.

    A step that fails stops the job. The tests fail in the red run.
    That run must print the tests hash.
    """
    names = [step.get("name") for step in steps if isinstance(step, dict)]
    test = project["ci"]["test_check"]
    if "scope" not in names or test not in names:
        return []
    if names.index("scope") < names.index(test):
        return []
    return [
        "the pull request check must run before the test check. "
        "The red run must print the tests hash."
    ]


def _ci_permission_errors(text: str) -> list[str]:
    """The permissions of the CI workflow are contents: read only."""
    data = _load_mapping(text)
    if data is None:
        return []
    if data.get("permissions") != CI_PERMISSIONS:
        return ["permissions of the CI workflow are contents: read only"]
    return []


def _script_errors(text: str) -> list[str]:
    """CI is a script. Triggers stay on the permitted list. A pull request uses no secret."""
    data = _load_mapping(text)
    if data is None:
        return []
    events = _event_names(data.get("on"))
    errors = _trigger_errors(events)
    if "pull_request" in events and _uses_secret(data):
        errors.append("a workflow that runs on a pull request event uses no secret")
    return errors


def _load_mapping(text: str) -> dict | None:
    try:
        data = yamlsubset.load(text)
    except yamlsubset.YamlSubsetError:
        return None
    return data if isinstance(data, dict) else None


def _event_names(trigger: object) -> list[str]:
    if isinstance(trigger, str):
        return [trigger]
    if isinstance(trigger, list):
        return [item for item in trigger if isinstance(item, str)]
    if isinstance(trigger, dict):
        return [str(name) for name in trigger]
    return []


def _trigger_errors(events: list[str]) -> list[str]:
    errors: list[str] = []
    for event in events:
        if event in WORKER_TEXT_EVENTS:
            errors.append(f"{event} starts from text that a worker writes")
        elif event not in PERMITTED_EVENTS:
            errors.append(f"trigger {event} is not a permitted event")
    return errors


def _uses_secret(value: object) -> bool:
    if isinstance(value, str):
        return "secrets." in value
    if isinstance(value, dict):
        return any(_uses_secret(item) for item in value.values())
    if isinstance(value, list):
        return any(_uses_secret(item) for item in value)
    return False


def _hardening_errors(code: str) -> list[str]:
    errors = [
        f"action {target} is not pinned to a full commit SHA"
        for target in _USES.findall(code)
        if not _is_pinned(target)
    ]
    if not re.search(r"^permissions:", code, re.MULTILINE):
        errors.append("the workflow needs a top-level permissions block")
    if re.search(r"^permissions:\s*write-all", code, re.MULTILINE):
        errors.append("permissions: write-all is not least privilege")
    if re.search(r"\bpull_request_target\b", code):
        errors.append("pull_request_target gives a write token to untrusted code. Use pull_request.")
    checkouts = len(re.findall(r"uses:\s*['\"]?actions/checkout@", code))
    if checkouts > len(re.findall(r"persist-credentials:\s*false", code)):
        errors.append("each actions/checkout step needs persist-credentials: false")
    return errors


def _is_pinned(target: str) -> bool:
    if target.startswith("./"):
        return True
    if target.startswith("docker://"):
        return re.search(r"@sha256:[0-9a-f]{64}$", target) is not None
    return re.search(r"@[0-9a-f]{40}$", target) is not None


def ruleset_errors(root: Path, files: list[str], project: dict) -> list[str] | None:
    """Check the ruleset file that the owner imports on the host.

    Return None when the repository has no .github directory.
    """
    if not any(path.startswith(".github/") for path in files):
        return None
    if RULESET_PATH not in files:
        return [f"missing {RULESET_PATH}"]
    try:
        ruleset = json.loads(_read_text(root / RULESET_PATH))
    except json.JSONDecodeError as exc:
        return [f"{RULESET_PATH}: invalid JSON: {exc}"]
    if not isinstance(ruleset, dict):
        return [f"{RULESET_PATH} must be an object"]
    rules = {
        rule.get("type"): _dict(rule.get("parameters"))
        for rule in ruleset.get("rules") or []
        if isinstance(rule, dict)
    }
    errors = _ruleset_shape_errors(ruleset, rules)
    errors.extend(_review_rule_errors(rules.get("pull_request", {})))
    errors.extend(_status_rule_errors(rules.get("required_status_checks", {}), project))
    return [f"{RULESET_PATH}: {item}" for item in errors]


def _ruleset_shape_errors(ruleset: dict, rules: dict) -> list[str]:
    errors: list[str] = []
    if ruleset.get("target") != "branch":
        errors.append("target must be branch")
    if ruleset.get("enforcement") != "active":
        errors.append("enforcement must be active")
    include = _dict(_dict(ruleset.get("conditions")).get("ref_name")).get("include")
    if not isinstance(include, list) or "~DEFAULT_BRANCH" not in include:
        errors.append("conditions.ref_name.include must contain ~DEFAULT_BRANCH")
    for actor in ruleset.get("bypass_actors") or []:
        if _dict(actor).get("bypass_mode") != "pull_request":
            errors.append("a bypass actor must have bypass_mode pull_request")
    for name in REQUIRED_RULES:
        if name not in rules:
            errors.append(f"rule {name} is missing")
    return errors


def _review_rule_errors(parameters: dict) -> list[str]:
    errors = [
        f"pull_request.{key} must be true"
        for key in REVIEW_FLAGS
        if parameters.get(key) is not True
    ]
    count = parameters.get("required_approving_review_count")
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        errors.append("pull_request.required_approving_review_count must be 1 or more")
    if parameters.get("allowed_merge_methods") != ["squash"]:
        errors.append("pull_request.allowed_merge_methods must be squash only")
    return errors


def _status_rule_errors(parameters: dict, project: dict) -> list[str]:
    errors: list[str] = []
    if parameters.get("strict_required_status_checks_policy") is not True:
        errors.append("required_status_checks must require an up-to-date branch")
    job = project["ci"]["job_name"]
    checks = [_dict(item) for item in parameters.get("required_status_checks") or []]
    named = [item for item in checks if item.get("context") == job]
    if not named:
        errors.append(f"required_status_checks must contain the context {job}")
    elif not isinstance(named[0].get("integration_id"), int):
        errors.append(f"the context {job} needs an integration_id. Only CI can give that status.")
    return errors


def issue_form_errors(root: Path, files: list[str], project: dict) -> list[str] | None:
    """The layer list of the work packet form must equal the layers of the project.

    Return None when the repository has no work packet form.
    """
    if ISSUE_FORM not in files:
        return None
    subset = _subset_errors(root, ISSUE_FORM)
    if subset:
        return subset
    code = _yaml_code(_read_text(root / ISSUE_FORM))
    block = re.search(r"\n    id: layer\n(.*?)(?=\n  - type:|\Z)", code, re.DOTALL)
    if block is None:
        return [f"{ISSUE_FORM} has no field with the id layer"]
    options = set(re.findall(r"^\s+- ([a-z][a-z0-9-]*)\s*$", block.group(1), re.MULTILINE))
    layers = set(project["architecture"]["layers"])
    if options != layers:
        return [
            f"{ISSUE_FORM}: the layer options {sorted(options)} "
            f"are not the layers of the project file {sorted(layers)}"
        ]
    return []


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def spdx_errors(root: Path, files: list[str], project: dict) -> tuple[list[str], int]:
    """Return the failure lines and the count of files that need a header."""
    extensions = {item.lower() for item in project["spdx"]["extensions"]}
    basenames = set(project["spdx"].get("basenames", []))
    exempt = set(project["spdx"].get("exempt_basenames", []))
    copyright_line = project["spdx"]["copyright_line"]
    license_line = f"SPDX-License-Identifier: {project['spdx']['license_id']}"
    errors: list[str] = []
    checked = 0
    for relative in files:
        path = Path(relative)
        if path.name in exempt:
            continue
        if path.name not in basenames and path.suffix.lower() not in extensions:
            continue
        checked += 1
        head = "\n".join(_read_text(root / relative).splitlines()[:12])
        if copyright_line not in head:
            errors.append(f"{relative}: missing {copyright_line}")
        if license_line not in head:
            errors.append(f"{relative}: missing {license_line}")
    if checked == 0:
        errors.append("no files were checked for SPDX headers")
    return errors, checked


def neutrality_errors(root: Path, files: list[str], template: bool) -> list[str]:
    """Template paths must not name a product stack.

    A project names its build tool in its workflows and in its update file.
    Those files are checked only while the project identity is the template
    placeholder.
    """
    errors: list[str] = []
    patterns = _banned_patterns()
    for relative in files:
        if not any(under(relative, directory) for directory in TEMPLATE_DIRS):
            continue
        if relative.startswith(PRODUCT_CI_PATHS) and not template:
            continue
        text = _read_text(root / relative)
        for pattern in patterns:
            match = pattern.search(text)
            if match:
                errors.append(f"{relative} contains non-neutral text {match.group(0)!r}")
                break
    return errors


def construct_errors(root: Path, files: list[str], project: dict) -> list[str]:
    """Find each forbidden construct of the project file in the tree."""
    errors: list[str] = []
    for construct in project["policy"]["forbidden_constructs"]:
        pattern = re.compile(construct["pattern"])
        suffixes = {item.lower() for item in construct.get("extensions", [])}
        for relative in files:
            if not any(under(relative, prefix) for prefix in construct["paths"]):
                continue
            if suffixes and PurePosixPath(relative).suffix.lower() not in suffixes:
                continue
            for number, line in enumerate(_read_text(root / relative).splitlines(), start=1):
                if pattern.search(line):
                    errors.append(
                        f"{relative}:{number}: forbidden construct {construct['id']}. "
                        f"{construct['reason']}"
                    )
    return errors


def _secret_patterns() -> tuple[tuple[str, re.Pattern[str]], ...]:
    """Build the patterns so that this file does not contain a match."""
    dashes = "-" * 5
    return (
        ("private key", re.compile(dashes + "BEGIN [A-Z ]*PRIVATE KEY" + dashes)),
        ("cloud access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
        ("host access token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
        ("host fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{50,}\b")),
        ("chat service token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    )


def secret_errors(root: Path, files: list[str]) -> list[str]:
    """Find an environment file and text that has the shape of a secret."""
    errors: list[str] = []
    patterns = _secret_patterns()
    for relative in files:
        name = PurePosixPath(relative).name
        if (name == ".env" or name.startswith(".env.")) and not name.endswith(ENV_EXAMPLE_SUFFIXES):
            errors.append(f"{relative}: an environment file must not be in the repository")
            continue
        text = _read_text(root / relative)
        for label, pattern in patterns:
            match = pattern.search(text)
            if match:
                line = text.count("\n", 0, match.start()) + 1
                errors.append(f"{relative}:{line}: the text has the shape of a secret ({label})")
    return errors


def _read_text(path: Path) -> str:
    """Read text. A file that is not UTF-8 gives an empty string."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ""
