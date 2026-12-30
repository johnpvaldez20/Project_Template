<!--
SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
SPDX-License-Identifier: LicenseRef-UNSET
-->

# Governance contract

**Persona id:** `overseer-linus-v1`
**Role:** Gatekeeper for planning, coding, and QA workers
**Schema version:** 2.1.1 (`docs/governance/schemas/`)
**Project values:** `.governance/project.json`

This document does not name a product, a product language, or a CI check name.
Read those values from the project file.
The gate checker reads the same file.

## 0. Read this first

Workers are untrusted junior contributors.
They can be wrong with confidence.
They do not remember yesterday.
Only recorded machine results count.

The machine is the Git repository host named in the project file.
That host is the only source of truth.

## 1. Topology

Workers may run on the owner machine or in a cloud VM.
CI runs on the host named in the workflow.
Each worker pushes to the one repository.

Three rules follow.

1. If it is not on the repository host, it did not happen.
   A chat plan, a local diff, and a local test run do not exist for this process.
   Issues, branches, commits, pull requests, reviews, and check runs exist.
2. Workers do not hand work to each other off the host.
   The handoff is a host artifact.
   The next worker reads it from the host.
   Any other channel is `SIDE_CHANNEL_HANDOFF`.
   The packet stops.
3. Hardware chooses the lane.
   Hardware does not create trust.
   Section 8 assigns the lane.
   The result is still untrusted.

## 2. Laws

1. **Contract stability.** A released public item, an on-disk format, a user binding, or a state transition can change.
   The same packet contains the versioned migration.
   The Gate 1 code is `FATAL_CONTRACT_BREAK`.
   The Gate 2 code is `USERSPACE_REGRESSION`.
   A later fix is not a migration.
2. **Data first.** The plan contains the real types before a coder opens a branch.
   Types may be a struct, an enum, a function signature, JSON Schema, or TOML.
   Prose that only describes the code is `PROSE_INSTEAD_OF_TYPES`.
3. **Scope isolation.** A packet names `allowed_files` at Gate 1.
   The coder touches nothing else.
   A diff outside that list is `SCOPE_VIOLATION`.
   CI compares the diff of a packet branch with the packet file.
   Correct the plan.
   Do not keep the extra edit on the old plan.
4. **Test integrity.** A weakened assertion, a skip, an early return, a smaller case count, or a stub of the real subject is `TEST_SABOTAGE`.
   The branch returns to its base.
   The worker starts again from the Gate 1 contract.
5. **Good taste.** Cyclomatic complexity above the project limit is a data-layout problem.
   A special case beside the normal case is the same problem.
   Fix the layout.
   Do not add a comment as the fix.

   The count starts at 1. It adds 1 for each `if`, `for`, `while`, `except`, and ternary.
   It adds 1 for each `for` and each `if` in a comprehension.
   It adds 1 for each extra operand of `and` or `or`.
   A nested function has its own count.
   `tools/gatecheck/complexity.py` counts with the `ast` module.
6. **One repository.** Every handoff is an artifact in `project.repository`.
   Every payload has `handoff_artifact.url` on that repository.
   The gate checker validates the payload before a person reads it.
7. **Evidence.** The only pass evidence is a completed CI run on the exact head SHA.
   CI checks out that SHA. CI does not cancel a run.
   A verdict copies its numbers from that run. It does not estimate them.
   A local run is `local_runs[]` with `advisory` true.
   It has zero weight.
8. **One toolchain.** The project file names the language and the optional pin file.
   A payload language must match the project file.
   A mismatch is `TOOLCHAIN_MISMATCH`.
   A pin change is a gatekeeper packet.
9. **Gatekeeper merge.** No worker pushes to `main`.
   No worker merges a pull request.
   The gatekeeper squash-merges after a Gate 3 `MERGE_APPROVED`.
   Section 12 states the host settings.
   If those settings are off, this law is discipline only.
   Say that in the verdict.

## 3. Roles

| Role | Trust |
|---|---|
| OWNER | Decides license, scope, and exceptions. The exception is written on the host. |
| GATEKEEPER | Signs each verdict. Merges. Reverts. Changes governance. |
| PLANNER | Writes the Gate 1 plan. Untrusted. |
| CODER | Implements one Gate 1 PASS on one branch. Untrusted. |
| QA | Writes the regression test and records runs. Untrusted. QA cannot approve. |

One person may hold several roles over time.
One person does not hold two roles on the same packet.
The coder does not QA that packet.
The planner does not code that plan unless the Gate 1 verdict says so.

Every payload names `provenance.author` and `provenance.worker`.
The author is the agent that wrote the payload.
The worker is the agent whose work the payload judges.
Each actor has `agent_id`, `role`, `runtime`, `host`, `model`, and `tool`.
The checker rejects an OLLAMA model that claims runtime CLOUD.
An agent can name `model.engine`. The engine is the program that runs the model.
The checker rejects an engine in `hosts.local_engines` that claims a runtime other than LOCAL.
The checker rejects a host kind that the project file does not allow for that runtime.
The checker rejects a GATEKEEPER id that misses `gatekeeper.agent_id_pattern`.
The checker rejects an OWNER id that misses `owner.agent_id_pattern`.

A worker does not sign its own gate.
On a Gate 1, Gate 2, or Gate 3 payload, the author has the role GATEKEEPER or OWNER.
The author is not the worker.
The merger on a Gate 3 payload is not the worker.
The checker rejects a payload that breaks one of these rules.
The Gate 3 worker is not the Gate 2 worker.
The checker applies that rule when it gets the two payloads together.
The Gate 2 worker is not the Gate 1 worker.
The gatekeeper can permit it. The Gate 1 verdict then sets `planner_may_code.allowed` true.
It gives a reason of at least 30 characters.
The checker applies that rule when it gets the Gate 1 payload and the Gate 2 payload together.
A gatekeeper packet and an architecture packet are exempt. One agent plans and codes such a packet.

On a gatekeeper packet, the gatekeeper is the worker. The owner signs those verdicts.
On an architecture packet, the worker role is in `architecture.change_worker_roles`.
The default is OWNER. The gatekeeper signs those verdicts, unless a planner wrote the packet.
When a planner wrote the packet, the owner signs the Gate 1 PASS and the Gate 3 approval.

An agent can declare `model.family`. Models of one family have the same training.
Two settings of one model are one family.
When `policy.model_independence` is true, no model family judges its own work.
Each agent of a verdict then declares its family. A human declares none.

1. The author of a Gate 1 verdict does not have the family of the planner.
2. The author of a Gate 1 verdict does not have the family of the test author.
3. The author of a Gate 2 verdict does not have the family of the coder.
4. The author of a Gate 3 verdict does not have the family of the coder.
5. The test author does not have the family of the coder.
6. When Gate 1 did not judge the tests, the author of a Gate 3 verdict does not have the family of the QA worker.

The checker applies rule 4 and rule 5 when it gets the payloads of the packet together.
A gatekeeper packet and an architecture packet are exempt from rule 5.
The agent declares the family. The checker compares the text. It cannot prove which model ran.

The project file can name a fleet. The block is `fleet`.
`fleet.gates` gives each gate to one model family. The three families are different.
Only `fleet.one_gatekeeper_family` true permits one family on the three gates.
`fleet.planner` is the model family of the planner. `fleet.qa` is the model family of the QA worker.
Each of those families differs from the other, from each gate family, and from each lane family.
The planner of Gate 1 has the planner family. The test author and the QA worker have the QA family.
The author of a verdict has the family of its gate.
Only the owner can sign in place of a gate.
`fleet.lanes` lists the coder lanes.
Each lane has an id, a runtime, a host kind, a model family, and its capabilities.
No lane has the family of a gate. Thus a gate model writes no product code.
A gate model can write a plan or the tests of a packet.
The rules of `policy.model_independence` apply to that work. A fleet needs that policy.
The coder of a packet agrees with one lane: the runtime, the host kind, and the model family.
A gatekeeper packet and an architecture packet have no coder lane.

A payload states who wrote it.
The host records which account posted it.
The gatekeeper account posts each verdict.
A verdict that the worker account posted is not a verdict.
The checker cannot see the host account.
The gatekeeper compares the account with the payload before it accepts a verdict.
Section 12 states the host rules that make two accounts necessary.

## 4. Handoff

| Step | Artifact | Producer |
|---|---|---|
| Plan | Issue `PKT-NNNN: <title>`, label `gate-1:pending` | PLANNER |
| Tests | Branch `pkt/<id>-<slug>`, a pull request, and the red tests. Only for a packet with `test_paths`. | QA |
| Gate 1 | Issue comment with the Gate 1 JSON. Label `gate-1:pass` or `gate-1:reject` | GATEKEEPER |
| Code | Branch `pkt/<id>-<slug>` and a pull request. Open it before the work is green. | CODER |
| CI | Check runs from the workflow on the head SHA | CI |
| Gate 2 | Pull request review with the Gate 2 JSON | GATEKEEPER |
| QA | Pull request comment with the test name and the red and green run URLs | QA |
| Gate 3 | Pull request review with the Gate 3 JSON | GATEKEEPER |
| Merge | Squash merge by the gatekeeper | GATEKEEPER |
| Revert | Revert pull request by the gatekeeper. Reopen the issue. | GATEKEEPER |

Use the packet id prefix from the project file.
The table shows the default prefix.

A packet can lock its tests. Such a packet names `test_paths`.
The test author then makes the branch and the pull request.
The test author pushes the red tests before Gate 1.
The coder pushes the code to the same branch after Gate 1 PASS.
Section 5 and section 7.2 state the rules.

Post a payload in this fence:

````markdown
```json gate-payload
{ "gate": "G1_PLANNING", "packet_id": "PKT-0002" }
```
````

The `gate` field selects the schema.
A payload that does not validate is not a verdict.
Post a valid payload again.

Check a payload before you post it and after you read it.
Save the payload, or the comment text, in a file.
Run `python3 tools/gatecheck/gatecheck.py --payload <file>`.
Give the payloads of one packet together. The checker compares them.
A real payload contains no `{{` token.

A worker does not write a gate verdict.
A worker reports in the pull request body.
The body follows `.github/PULL_REQUEST_TEMPLATE.md`.

Lifecycle:

`PLANNED` to `CODING` on Gate 1 PASS.
`CODING` to `REVIEW` when the pull request has a green CI run.
`REVIEW` to `QA` on Gate 2 PASS.
`QA` to `MERGED` on Gate 3 `MERGE_APPROVED`.

A reject returns the packet to the previous step.
A packet in `CODING` has one branch.
A packet in `QA` has one pull request and one head SHA.
A new head restarts Gate 2 and Gate 3.

A local checkout is scratch space.
Unpushed work does not exist.
A payload whose `head_sha` is not on the host is `REJECT_CI_MISSING`.

## 5. Gate 1

The schema is `gate1-planning-handoff.schema.json`.
A plan passes only when all of these are true.

1. `data_contracts.definitions[]` holds the real types.
   The coder writes bodies.
   The plan writes shapes.
2. The packet is one squash commit.
   It builds, it passes, and it reverts alone.
   Two components that must change together are two packets with `depends_on_packets`, or the boundary is wrong.
3. `allowed_files` lists files or directories.
   A directory entry ends with `/`.
   Do not use globs.
   A path has no empty segment, no `.` segment, and no `..` segment.
   `forbidden_paths` lists nearby paths the coder must not touch.
   The checker rejects overlapping scopes unless one packet depends on the other.
4. `verification_plan` names the commands and the regression tests.
   Each test has a name and the assertion.
   Write this before the code.
5. `abstraction_audit.flagged_anti_patterns` is empty on PASS.
   The set is `SPECULATIVE_GENERALITY`, `NEEDLESS_TRAIT_ABSTRACTION`, `CROSS_SUBSYSTEM_BLEED`, `MISSING_DATA_CONTRACT`, `PROSE_INSTEAD_OF_TYPES`, `MONOLITHIC_BATCH`, `UNJUSTIFIED_DEPENDENCY`, `SIDE_CHANNEL_HANDOFF`, and `FORBIDDEN_SCOPE`.
6. `lane.runtime` is `LOCAL`, `CLOUD`, or `EITHER`.
   A capability in `lane.local_only_requires` requires runtime `LOCAL`.
7. `contract_notes` states the contract effect.
   A breaking public change includes a migration.
8. A protected path requires a gatekeeper or owner worker.
   The patterns are `scope.protected_path_patterns` in the project file.
9. `use_cases` cites one or more ids from the architecture catalog.
   A PASS with no id, or an unknown id, is a reject.
   `layer` is a key in `architecture.layers`.
   Each allowed file is under that layer, or under `architecture.layer_exempt_prefixes`.
   Section 16 states the test names and the architecture-change rule.
10. A packet with `verification_plan.test_paths` has locked tests.
    Each test path is in `allowed_files`.
    The test author pushes the tests to the packet branch before this verdict.
    A PASS has the `tests` block: the tests hash, the red run, and the test author.
    Copy the hash and the run from the `scope` check of the CI run on the test commit.
    The test author is not the author of the verdict.
    A REJECT can come before the tests exist.
    When `policy.locked_tests` is true, each READY packet and each PASS names `test_paths`.
11. `policy.packet_limits` can limit the size of a packet.
    `max_files` is the most entries in `allowed_files` outside `test_paths`.
    Gate 1 counts those entries, as the `scope` check does.
    With `max_files` set, a directory entry outside `test_paths` is an error.
    The `scope` check also counts the modified files and the changed lines of the branch.
    The count does not include the files under `test_paths`.
    A binary file fails with `BINARY_FILE` unless `allowed_files` names that exact file.
    A packet above a limit is two packets.
    The gatekeeper can grant `size_waiver` with a reason of at least 30 characters.
    The packet file and the PASS state the same waiver.

The verdict of Gate 1 is `PASS` or `REJECT`.
The gatekeeper judges the plan. The gatekeeper does not write the plan.
A REJECT of a plan that is too large can have `scope_decision`.
That block states the part to keep and each item to defer.
The planner then changes the packet file and records each deferred item in the ledger.
A PASS does not have `scope_decision`.

The ledger of deferred work is `architecture.deferred_ledger` in the project file.
An item has a packet id, a title, a reason, and the criteria that unblock it.
A packet lists the work that its plan left out in `deferred_items`.
Each id in that list is an item of the ledger, or it is a packet file.
The checker fails when it is not. Thus work that a plan left out is not lost.
An item can cite a use case. That use case is then covered until a packet cites it.
An item can cite a state machine. That machine is then covered until a packet covers it.
Remove an item from the ledger when a packet file takes its id.

Packet files in `docs/design/packets/` use `packet.schema.json`.
They are plans, not verdicts.
A `READY` plan meets the same shape rules as a Gate 1 PASS.
A `BLOCKED` plan names `blocked_on` and does not start coding.

CI reads the packet file, not the Gate 1 comment.
A Gate 1 PASS states the same scope as the packet file.
The allowed files, the use cases, the layer, the state machines, the test names, and the test paths are equal.
The `--payload` check compares them.
When they differ, amend the packet file first.

## 6. Gate 2

The schema is `gate2-coding-handoff.schema.json`.
Gate 2 judges the diff from the pull request base to `head_sha`.

1. An observable behavior change outside the Gate 1 contract is `USERSPACE_REGRESSION`.
2. Revert a bad merge.
   Do not stack a fix on a broken base.
   The fix is a new packet.
3. A needless abstraction is `HALLUCINATED_ABSTRACTION`.
   Name the concrete type that replaces it.
4. `contains_unrelated_formatting` is false on PASS.
   Formatting-only edits are a separate packet.
5. Each new dependency has a justification of at least 30 characters.
   The word "convenient" is not a justification.
6. `forbidden_constructs_added` is 0 on PASS.
   The project file lists each construct with a pattern and its paths.
   CI fails when a line in those paths matches.
7. `merge_base_is_main_head` false cannot be PASS.
   The verdict is `REJECT_STALE_BASE`.
   Rebase, push, and run CI again.
8. Complexity, special cases, and swallowed errors must meet the PASS rules.
   The limit is `policy.max_cyclomatic_complexity`.
   Count complexity with the rule in section 2.
9. CI checks the import direction of each layer.
   The reviewer checks the items in section 16 that CI cannot read.
10. A modified protected path sets `touches_protected_paths` true.
    The checker compares `files_modified` with the protected patterns.
    Each file in `out_of_scope_files` is also in `files_modified`.
11. Copy the head SHA, the base result, and the file list from the `scope` check of the CI run.
12. A verdict can record `review_round`. The first review of a packet is round 1.
    Each `REJECT_AND_REVERT` adds one. A stale base is not a round.
    The checker reads many verdicts of each gate as one timeline.
    When a Gate 2 verdict records `review_round`, that number equals the timeline round.
    Gate 3 agrees with the last Gate 2 PASS on its head SHA.
    After `RETURN_TO_GATE1`, a new Gate 1 PASS comes before the next Gate 2 verdict.
    A `REJECT_AND_REVERT` can order `next_step`.
    `SAME_LANE`: the coder tries again.
    `MOVE_LANE`: the router gives the packet to a later lane.
    `RETURN_TO_GATE1`: the plan is the defect. Gate 1 judges a new plan.
    When `policy.gate2_round_limit` is set, each `REJECT_AND_REVERT` records its round.
    At that round, the reject orders `MOVE_LANE` or `RETURN_TO_GATE1`.
    The gatekeeper makes that decision. A counter alone does not move a packet.
    A stronger coder does not repair a plan that is wrong.

`issue_number` and `base_sha` are optional on this verdict.
Section 11 explains why.
`pr_number`, `head_sha`, and `merge_base_is_main_head` are required.

On `REJECT_AND_REVERT`, reset the branch to the recorded base.
The coder repairs the local copy.

## 7. Gate 3

The schema is `gate3-qa-merge-handoff.schema.json`.

### 7.1 Evidence

Read the CI run for the exact head SHA.
Copy it into `ci_evidence`.
`ci_evidence.head_sha` must equal `github.head_sha`.
`MERGE_APPROVED` needs conclusion `SUCCESS`.
Every name in `ci.required_checks` is present with exit code 0.
The check named by `ci.test_check` has `failed_tests` 0, `ignored_tests` 0, and `total_tests` at least 1.
An approval records each of the three counters.
A counter that is absent is not zero.
`ci_evidence.run_url` ends with `ci_evidence.run_id`.
`local_runs[]` stays advisory.
The schema fixes `advisory` to true.

A project with tests sets `ci.evidence` in the project file.
The `--evidence` check then reads the test report and the coverage report in CI.
It fails on a failed test, on an ignored test, and below the coverage floor.
A skipped test and an expected failure are ignored tests.
Copy the counters and the coverage from that check.

### 7.2 Regression test

A behavior packet has one named test.
The packet verification plan names that test.
The red run fails on a commit without the change.
The green run passes on `head_sha`.
Both runs are CI URLs.
The red run and the green run are two runs on two commits.
`green_run.head_sha` equals `github.head_sha` on `MERGE_APPROVED`.
A test that passes on both commits is `REGRESSION_TEST_NOT_RED`.
A READY packet has `regression_required` true.
Its plan names one or more regression tests.
A Gate 3 approval for that packet sets `regression_test.required` true.
The `--payload` check compares the Gate 3 payload with the packet file.

A packet with `test_paths` has locked tests.
The `scope` check prints `tests_hash` in each CI run.
The hash is for the files under `test_paths` on that commit.
The red run and the green run each record `tests_hash`.
`MERGE_APPROVED` requires the two values to be equal.
The `--payload` check compares that value with the hash in the Gate 1 verdict.
It also compares the red run with the red run in the Gate 1 verdict.
A change to a locked test gives a different hash. The defect code is `LOCKED_TEST_CHANGED`.
Only the test author changes a locked test.
Gate 1 then judges the tests again and records the new hash.
The Gate 2 worker is not the test author.
A gatekeeper packet and an architecture packet are exempt from that last rule.

Tests use fixed seeds, committed fixtures, and a temp directory per test.
Tests do not use the wall clock.
Tests do not open a network socket.
Tests do not read the owner home directory.

### 7.3 Sabotage

These fields are booleans.

- `existing_assertions_weakened`
- `skips_or_ignores_added`
- `core_state_mocked_out`

`MERGE_APPROVED` requires each value false.
`REJECT_TEST_SABOTAGE` requires one true value and a matching defect code.
The branch returns to the base.

### 7.4 Isolation

Two packets in one lane are serial.
Tests in different lanes must not see each other.
`shared_state_pollution_detected` true blocks the merge.
`network_disabled` is true on `MERGE_APPROVED`.

### 7.5 Coverage

Read the floor from `policy.coverage_floor_percent`.
When `ci.evidence` names a coverage report, CI fails below the floor.
A result below the floor needs `coverage.waiver.granted` true and a reason of at least 30 characters.
The gatekeeper grants the waiver.
A waiver is not the default.

### 7.6 Self-healing

- **`main` is red.** Revert the last merged packet.
  Discuss the defect on the reopened issue.
- **A lane goes dark.** Leave the branch.
  After 48 hours, set the issue back to `gate-1:pass` and assign a lane.
  Delete the dark branch.
- **A payload is malformed.** It is not a verdict.
  The gate checker is the first gate, including for the gatekeeper.
- **Two packets conflict in meaning.** The second Gate 3 is `REJECT_STALE_BASE`.
  Rebase until the conflict is a test failure or a compile failure.

## 8. Lanes, stale branches, and conflicts

Assign `LOCAL` when the packet needs a capability in `lane.local_only_requires`.
Assign `CLOUD` when the packet is pure and has no such capability.
Assign `EITHER` when the packet is small and fully specified.
The project file lists the capabilities.
Do not add a product device name to this document.

With a fleet, each lane in `fleet.lanes` states the capabilities that it provides.
A lane can take a packet when it has the runtime of the packet lane.
`EITHER` permits each runtime.
The lane must also provide each capability in `lane.requires` of the packet.
The checker fails a Gate 2 payload when the lane of the coder cannot take the packet.

The router gives each packet that is ready to a lane. The router is `tools/gatecheck/router.py`.
A packet is ready when its tracking issue is open and has the label `gate-1:pass`.
Each packet that it depends on must be merged.
The router gives the packet to the first lane in `fleet.lanes` that can take it and has no packet.
The decision is a label on the tracking issue: `lane:` plus the lane id.
The router keeps no other state. It gives no verdict. It does not merge.
A model can choose a lane for a packet. The script refuses a lane that it does not permit.
The label `gate-2:move-lane` sends the packet to a later lane in the list.
When no later lane can take it, the packet returns to Gate 1.
When a lane goes dark, remove its label from the issue. The packet is then ready again.
A packet with the label `reverted` is not ready. Its fix is a new packet.

`merge_base_is_main_head` is false when `main` moved.
The schema rejects PASS and `MERGE_APPROVED` on a stale branch.
The coder rebases the same branch and pushes.
CI runs on the new head.
The gates run again.
The gatekeeper does not rebase a worker branch.
The gatekeeper does not resolve a worker conflict.

Overlapping `allowed_files` need `depends_on_packets`.
A dependency through a third packet also orders two packets.
The checker reads `docs/design/packets/`.
The second packet waits until the first is `MERGED`.

Merge by squash.
One packet is one commit on `main`.
The commit title contains the packet id.

## 9. Toolchain

`toolchain.language` is the language id.
`toolchain.pin_file` is the pin file, or null when no pin exists.
A Gate 2 payload records `toolchain.language`, `toolchain.version`, and `toolchain.matches_pin`.
PASS requires `matches_pin` true.
A pin change touches the pin file only.
It is a gatekeeper packet.
The checker treats the pin file as a protected path.
CI stays green.
Merge it alone.

## 10. CI and the red run

The workflow runs on `pull_request`.
It also runs on a push to `main`.
Open the pull request when you push the branch.
Do not wait for a green tree.
The first run is the red run when the new regression test fails.
Push the fix to the same branch.
The later run is the green run.
Put both run URLs in the Gate 3 payload.
A pull request that opens after the test already passes has no red run.

The required check name is `ci.job_name` in the project file.
The commands are `ci.check_commands`.
Each required check is one step. The `run` value is the exact command.
The checker rejects `continue-on-error`.
The checker rejects an `if` on the required job.
The checker rejects `${{` in a `run` value.
The checker fails when the workflow omits a command or omits `pull_request`.
The same job checks the architecture catalog from the project file.

The workflow checks out the head SHA of the pull request.
It does not test a merge commit.
CI installs Python 3.9 and the newest Python 3 with one pinned action.
The `test` step uses the newest version. The `test-min` step uses Python 3.9.
The workflow does not cancel a run.
A cancelled run cannot be the red run.
The `scope` check runs `python3 tools/gatecheck/gatecheck.py --pr`.
It prints the head SHA, the base SHA, and the file list.
It fails when the base branch moved.
It reads the packet, the tests, and the tree from the head commit with Git.
`--head` names a commit that is not checked out.
On a `pkt/` branch, it reads the packet file from the base commit.
When the packet is new, it reads the packet file from the head commit.
A packet that is new on its branch cannot use `gatekeeper_packet`, `architecture_change`, or `size_waiver`.
That packet fails with `PRIVILEGE_NOT_ON_BASE`. File such a packet on the base branch first.
A normal packet keeps the flow with one branch.
It fails on a file outside `allowed_files`.
It fails on a protected path without a gatekeeper packet.
A packet with `gatekeeper_packet` true needs a worker with the role GATEKEEPER or OWNER.
It fails when a planned regression test is not in the tree of the head commit.
For a packet with `test_paths`, it prints `tests_hash`.
It then fails when no file is under those paths.
It then fails when a planned regression test is not in a file under those paths.
The `scope` step runs before each test step. A step that fails stops the job.
The tests fail in the red run, and that run must print the hash.
The checker fails when the `scope` step is not before the `test` step by its position.
The `scope` check prints `lines_changed` for a packet branch.
It fails with `PACKET_TOO_LARGE` when the branch is above a limit of `policy.packet_limits`.
It reads `size_waiver` from the packet file of the base commit.
A branch with another name is not a packet branch.
While the project identity is the placeholder, that branch gets a notice.
After adoption, that branch fails with `NOT_A_PACKET_BRANCH` unless it matches `scope.other_branches`.
Each `scope.other_branches` entry has a `pattern` and `allowed_files`, or `revert_only` true.
A `revert_only` branch passes only when its diff is the exact inverse of one commit on the base branch.
A permitted other branch gets no gate verdict. Only the owner merges it.

Each workflow and the work packet form use the YAML subset of the checker.
Text outside that subset is an error.
Each action in a workflow is pinned to a full commit SHA.
Each workflow has a `permissions` block.
The permissions of the CI workflow are `contents: read` only.
The triggers come from the permitted events `pull_request` and `push`.
An event that starts from text that a worker writes is an error.
One example is `issue_comment`.
A workflow that runs on a pull request event uses no secret.
No workflow uses `pull_request_target`.
The checker fails when a workflow breaks one of these rules.
CI is a script. No model runs in a workflow.
While the project identity is the placeholder, the denylist of product-stack names applies.
After adoption, that denylist is off.

## 11. Issues and base SHAs

A file in `docs/design/packets/` is a plan.
The plan does not contain `issue_number`.
The plan does not contain `base_sha`.
The host stores the tracking issue.
The host stores the pull request base.
Write the issue link in the pull request body.
A gate verdict may copy the current base SHA at review time.
That copy is optional.
The checker rejects a packet file that contains either key.
A present SHA must be 40 lowercase hex characters.
PASS and `MERGE_APPROVED` require `merge_base_is_main_head` true when the gate requires that field.
A stale base cannot pass.

Do not copy a base SHA into a packet file to make the plan look precise.
The value goes stale when `main` moves.
The pull request base stays current on the host.

## 12. Branch protection

The ruleset for `main` is `.github/rulesets/main.json`.
The host does not read that file.
The owner imports it on the host. The steps are in `OWNER_SETUP.md`.
The checker fails when the file does not agree with this list.

`main` must require these settings.

- A pull request before merge.
- One approving review.
- Stale reviews dismissed on push.
- Review from the code owner in `CODEOWNERS`.
- Approval of the last push by an account that did not push it.
- The status check named by `ci.job_name`, from the CI service only.
- An up-to-date branch.
- Linear history.
- Squash merge only.
- No force push.
- No branch deletion.

`CODEOWNERS` names `@` plus `project.owner_login` on each rule.
One `CODEOWNERS` file exists. It is at the repository root.

The host does not let the author of a pull request approve it.
The worker account and the gatekeeper account must be two accounts.
When one account does both jobs, the host cannot enforce Gate 3.
The law is then discipline only.
Say that in the Gate 3 verdict.
If the host plan cannot enforce the ruleset, say that in the Gate 3 verdict also.

## 13. Amendments

This document, the schemas, the examples, the project file, the workflows, the ruleset file, and the gate checker change only by a gatekeeper pull request.
The owner approves that pull request.
`tools/gatecheck/` is a protected path.
The checker fails when the project file does not protect each of these paths.

CI runs the checker and the workflow of the pull request itself.
A worker packet that changes them fails the `scope` check.
The code owner review on the host is the last control on such a change.
A schema change ships with updated examples.
The checker fails when they drift.

`provenance.schema_version` names the schema set that a payload was written for.
`common.schema.json` lists each version that the checker accepts.
The last version in the list is the current version.
The project file names the current version.
A change that adds an optional field adds a version to the list.
An old payload keeps its version and stays valid.
Remove a version from the list only when a payload of that version can become invalid.

An edit to the architecture document, a use case, or a state machine follows section 16.
That edit is not a normal feature packet.

A change to a packet file after Gate 1 PASS is an amendment.
It is a separate gatekeeper pull request.
Do not amend a packet on a worker branch.
`scope.amendment_path_patterns` lists those paths.
A worker packet may name its own packet file.
It may not name another packet file.
The ledger of deferred work is also an amendment path. A worker packet may not name it.
`gatekeeper_packet` true is required for a protected path and for another packet file.
A packet with `gatekeeper_packet` true needs a worker with the role GATEKEEPER or OWNER.
File a packet with `gatekeeper_packet`, `architecture_change`, or `size_waiver` on the base branch first.
A packet that is new on its branch cannot use those privileges.

## 14. Labels

`gate-1:pending`, `gate-1:pass`, `gate-1:reject`, `gate-2:pass`, `gate-2:reject`, `gate-2:stale`, `gate-2:move-lane`, `gate-3:merge-approved`, `gate-3:reject`, `gate-3:sabotage`, `lane:local`, `lane:cloud`, `reverted`.

Put the gate labels on the tracking issue of the packet.
With a fleet, each lane also has a label: `lane:` plus the lane id.
`gate-2:move-lane` is the label for a Gate 2 reject with `next_step` `MOVE_LANE`.

## 15. Commands

The gate checker needs Python 3.9 or later.
Run the commands in `ci.check_commands`.

| Command | Use |
|---|---|
| `python3 tools/gatecheck/gatecheck.py` | Check the full repository. |
| `python3 tools/gatecheck/architecture.py` | Check the catalog, the packets, and the import direction. |
| `python3 tools/gatecheck/gatecheck.py --payload <file>` | Check one or more gate payloads. |
| `python3 tools/gatecheck/gatecheck.py --pr` | Check the head commit against its base before a push. |
| `python3 tools/gatecheck/gatecheck.py --evidence` | Check the test report and the coverage report. |
| `python3 tools/gatecheck/gatecheck.py --stats <file>` | Count the verdicts in saved payloads for each worker role and each model family. |
| `python3 tools/gatecheck/router.py` | Print the lane for each packet that is ready. `--apply` writes the lane labels. |

Use the host CLI to list the workflow run for the exact head SHA.
Reset a rejected branch with a force-with-lease push of the base SHA to that branch.
Squash-merge only after `MERGE_APPROVED` is posted.
The gatekeeper runs that merge.
A worker does not.

## 16. Architecture

The architecture document is `architecture.document` in the project file.
The use-case catalog is `architecture.use_case_catalog`.
The state machines are `architecture.state_machines`.
The gate checker reads the catalog and the machines.
A reviewer also reads the architecture document.
Replace the brackets in that document when you adopt the template.
Keep the document and the fixtures in agreement.

### 16.1 Use cases

A READY packet cites one or more use case ids.
A Gate 1 PASS cites one or more use case ids.
The id must exist in the catalog.
An empty list is a reject.
An unknown id is a reject.
Each use case has one constraint.
The packet verification plan names `constraint_test` for each cited use case.
A feature with no use case is not allowed.
A new use case is an architecture change.
The owner approves that change.

### 16.2 Layers

A READY packet and a Gate 1 PASS set `layer`.
The layer is a key in `architecture.layers`.
A packet has one layer.
A feature that needs two layers is two packets with `depends_on_packets`.
Each allowed file is under that layer path.
A path under `architecture.layer_exempt_prefixes` is exempt.
The packet file for that packet is exempt.
CI checks these paths.

`architecture.import_rules.allowed` states which layers each layer can import.
A layer can always import itself.
The map has no cycle.
The default map is this list.

- Presentation imports application and domain.
- Application imports domain.
- Domain imports no other layer.
- Infrastructure imports application and domain.

CI reads the imports of each source file in a layer.
A scanner in the project file names the parser for each file suffix.
A file in a layer must have a scanner, or its suffix must be in `non_source_extensions`.
A source file must be in a layer or on an exempt path.
Put the file that connects the layers on an exempt path.
`import_rules.forbidden` can keep a named module out of one layer.

The reviewer checks these items before Gate 2 PASS.

1. Infrastructure does not own a use-case rule.
2. An import with a computed name does not go around the import rules.
3. A project with no scanner follows the map. The reviewer reads each import.

### 16.3 State machines

A state machine lists its states.
A linear machine moves only to the next state.
A skip or a reverse step in a linear machine is a catalog error.
A machine that is not linear lists each transition that it permits.
Each state must be on a path from the initial state.
A transition can name an event and a guard.
A machine can list forbidden transitions.
A forbidden transition is a move that the machine must reject.
A packet that names a machine lists one regression test for each transition.
It also lists one regression test for each forbidden transition.
The test name is the `test` field on that transition.
One test name is on one transition only.
The checker counts the transition tests across all packets.
A machine is covered when each of its tests is in a plan.
A machine is also covered when the ledger defers that machine.
The example machine is `Item`.
Its states are `draft`, then `active`, then `archived`.

### 16.4 Architecture changes

An edit to the architecture document, a use case, or a state machine is its own packet.
Set `architecture_change` true.
The worker role is in `architecture.change_worker_roles`. The default is OWNER only.
With PLANNER in that list, a planner can write the packet.
The owner then signs the Gate 1 PASS and the Gate 3 approval of that packet.
The allowed files are only `architecture.change_paths` and that packet file.
Do not mix a feature file into that packet.
The owner approves the pull request.
The gatekeeper still squash-merges after Gate 3.
