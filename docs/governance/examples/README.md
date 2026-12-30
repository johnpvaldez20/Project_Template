<!--
SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
SPDX-License-Identifier: LicenseRef-UNSET
-->

# Gate payload examples

`valid/` must validate.
`invalid/` must be rejected.
The gate checker runs both sets.
It also checks every file in `docs/design/packets/`.

Invalid files are valid files with one defect.
The file name names the defect.
A schema change that accepts an invalid file has opened a hole.

Example strings may contain `{{repository}}`, `{{github_base}}`, and `{{packet:0003}}`.
A Gate 2 example sets the language to `{{toolchain_language}}`.
The checker expands them from the project file.
The valid Gate 3 merge file sets `checks` to `{{required_checks}}`.
The checker fills that value from `ci.check_commands`.

The examples have their own architecture catalog.
`architecture.json` names the example layers and the example fixtures.
`fixtures/` holds the example use case, the example state machine, and the example ledger of deferred work.
A project replaces the catalog in `docs/design/fixtures/`.
That edit does not change the examples.

Each invalid file must have a row in the table below.
The checker fails when a row is missing.

| Invalid file | The defect |
|---|---|
| `gate1-pass-without-definitions` | PASS with no type definitions |
| `gate1-pass-with-flagged-anti-pattern` | PASS with a flagged anti-pattern |
| `gate1-coder-touches-protected-path` | A coder lists a protected path |
| `gate1-cloud-lane-needs-local-capability` | CLOUD lane requires a local-only capability |
| `gate1-pass-not-atomic` | PASS when `is_atomic` is false |
| `gate1-pass-without-use-case` | PASS with an empty use-case list |
| `gate1-pass-unknown-use-case` | PASS that cites an id missing from the catalog |
| `gate1-pass-file-outside-layer` | PASS whose allowed file is outside the declared layer |
| `gate1-pass-missing-constraint-test` | PASS that omits the use-case constraint test |
| `gate1-verdict-signed-by-a-planner` | A planner signs the verdict |
| `gate1-pass-with-a-scope-decision` | PASS that has `scope_decision`. Only a REJECT proposes a cut |
| `packet-defers-an-item-that-is-not-recorded` | A deferred item is not in the ledger and is not a packet file |
| `packet-hardcodes-issue-number` | A packet file contains `issue_number` |
| `packet-hardcodes-base-sha` | A packet file contains `base_sha` |
| `packet-architecture-change-by-planner` | Architecture packet whose worker is not OWNER |
| `packet-architecture-mixed-with-feature` | Architecture packet that also lists a feature file |
| `packet-missing-transition-test` | Packet omits a state-transition test |
| `packet-path-leaves-the-layer` | An allowed file has a `..` segment |
| `packet-coder-lists-the-checker` | A worker packet lists the gate checker |
| `packet-gatekeeper-packet-with-a-planner-worker` | A packet with `gatekeeper_packet` true has a planner worker |
| `packet-owner-role-with-worker-id` | Role OWNER with an id that is not an owner id |
| `gate2-pass-with-out-of-scope-files` | PASS with a file outside scope |
| `gate2-ollama-model-claims-cloud-runtime` | OLLAMA model with runtime CLOUD |
| `gate2-pass-on-stale-base` | PASS while the base is stale |
| `gate2-pass-with-forbidden-construct` | PASS with a forbidden construct |
| `gate2-dependency-without-justification` | Justification is too short |
| `gate2-abbreviated-base-sha` | Optional base SHA is not 40 hex characters |
| `gate2-verdict-signed-by-a-coder` | A coder signs the verdict |
| `gate2-protected-file-not-declared` | A protected file is modified and the flag is false |
| `gate2-pass-complexity-above-limit` | PASS with complexity above the configured limit |
| `gate3-merge-approved-with-failed-ci` | Approval with CI failure |
| `gate3-merge-approved-without-ci-run` | Approval with CI missing |
| `gate3-abbreviated-sha` | Short SHA |
| `gate3-head-sha-with-a-final-newline` | Head SHA has a final newline |
| `gate3-ci-run-for-different-commit` | CI head differs from the pull request head |
| `gate3-merge-approved-with-ignored-tests` | Ignored tests on approval |
| `gate3-merge-approved-regression-test-not-red` | Red run exit code is 0 |
| `gate3-handoff-outside-github` | Payload URL is outside the repository |
| `gate3-merge-approved-with-network-tests` | Tests are allowed to use the network |
| `gate3-merge-approved-coverage-below-floor-no-waiver` | Coverage is below the configured floor |
| `gate3-unknown-top-level-field` | Unknown field |
| `gate3-merged-by-coder` | A coder is recorded as the merger |
| `gate3-merge-approved-missing-required-check` | A required CI check is absent |
| `gate3-merge-approved-without-test-counts` | Approval that omits a test counter |
| `gate3-approval-signed-by-its-worker` | The author is the worker |
| `gate3-merged-by-the-worker` | The merger is the worker |
| `gate3-red-run-is-the-green-run` | One CI run is the red run and the green run |
| `gate3-run-url-names-another-run` | The run URL does not end with the run id |

Valid Gate 2 and Gate 3 files omit `issue_number` and `base_sha`.
Those fields stay optional on a verdict.
They are forbidden in a packet file.

## Example sets

A set is a directory on this page level that has the file `project-values.json`.
That file holds project values. The checker lays them over the project file for that set only.
An object in that file replaces only the keys that it names.
The values of your project file do not change a set.

`valid/` in a set holds the chain of one packet: the packet file and the verdict of each gate.
The checker checks each payload alone.
It compares each verdict with the packet file of the set.
It compares the verdicts with each other as one timeline, as `--payload` does.

`invalid/` in a set holds payloads with one defect.
An invalid payload takes the place of the valid payload of the same gate.
When a set has many verdicts of one gate, the invalid payload takes the place of the valid payload with the same `handoff_artifact.url`.
The chain must then have an error.
Thus a set can show a rule that needs two payloads.

### Set `chain`

The set `chain` is the full chain of one packet.
The packet locks its tests. Its project values set `policy.locked_tests` true.
Each agent declares a model family. The project values set `policy.model_independence` true.
One family signs the gates. One family writes the plan and the tests. One family writes the code.
The coder runs on the owner machine with an engine in `hosts.local_engines`.
The packet defers one item of the example ledger.
The project values set `policy.packet_limits`. The plan is in those limits.

| Invalid file | The defect |
|---|---|
| `gate1-pass-scope-differs-from-the-packet` | The Gate 1 PASS lists a file that the packet file does not list |
| `gate1-pass-without-the-tests-block` | PASS that names `test_paths` and has no `tests` block |
| `gate1-judge-has-the-family-of-the-planner` | The author of the Gate 1 verdict has the model family of the planner |
| `gate1-test-author-has-the-family-of-the-coder` | The test author has the model family of the coder |
| `gate1-judge-is-the-test-author` | The author of the Gate 1 verdict wrote the tests |
| `gate2-coder-is-the-planner` | The coder of Gate 2 is the planner of Gate 1, and Gate 1 did not permit it |
| `gate2-coder-without-a-model-family` | The coder declares no model family while `policy.model_independence` is true |
| `gate2-local-engine-claims-cloud-runtime` | An engine in `hosts.local_engines` with runtime CLOUD |
| `gate2-judge-has-the-family-of-the-coder` | The author of the Gate 2 verdict has the model family of the coder |
| `gate2-coder-is-the-test-author` | The coder of Gate 2 wrote the locked tests |
| `gate3-judge-has-the-family-of-the-coder` | The author of the Gate 3 verdict has the model family of the coder |
| `gate3-green-run-has-another-tests-hash` | The tests hash of the green run is not the hash of the red run |
| `gate3-tests-hash-differs-from-gate1` | Gate 3 approves a tests hash that Gate 1 did not record |
| `gate3-approval-without-the-tests-hash` | Approval of a packet with locked tests and no tests hash |
| `gate3-red-run-is-not-the-gate1-red-run` | The red run of Gate 3 is on another commit than the red run of Gate 1 |
| `packet-test-path-outside-allowed-files` | A test path is not in `allowed_files` |
| `packet-above-the-file-limit` | `allowed_files` has more product entries than `policy.packet_limits.max_files` |
| `packet-directory-entry-outside-test-paths` | `allowed_files` names a directory outside `test_paths` while `max_files` is set |
| `packet-ready-without-test-paths` | READY packet with no `test_paths` while `policy.locked_tests` is true |
| `gate3-head-differs-from-gate2` | Gate 3 judges a head SHA that Gate 2 did not judge |
| `gate3-qa-worker-is-the-coder` | The QA worker of Gate 3 is the coder of Gate 2 |

### Set `fleet-minimum`

The set `fleet-minimum` is the chain of one packet in a fleet of four model families.
Its project values have the `fleet` block. A fifth, local model is the router.
The values set `policy.gate2_round_limit` to 2.

| Job | Model family |
|---|---|
| Gate 1 | `vendor-a/model-a` |
| Gate 2 | `vendor-b/model-b` |
| Gate 3 | `vendor-c/model-c` |
| Plan | `vendor-f/model-f` |
| Red tests and QA | `vendor-g/model-g` |
| Code, lane `cloud-lane-01` | `vendor-d/model-d` |
| Router | `vendor-e/model-e` |

```mermaid
flowchart TD
    Request[Owner request] --> PlanStep["Plan: model f writes the packet"]
    PlanStep --> TestStep["Red tests: model g writes them"]
    TestStep --> Gate1["Gate 1: model a judges the plan and the tests"]
    Gate1 -->|"REJECT with a cut"| PlanStep
    Gate1 -->|"PASS, hash recorded"| RouterStep["Router: script and local model e"]
    RouterStep --> CloudCoder["Cloud coder: model d writes the product code"]
    CloudCoder --> Gate2["Gate 2: model b judges the diff"]
    Gate2 -->|reject| CloudCoder
    Gate2 -->|PASS| Gate3["Gate 3: model c checks the hash and the CI run"]
    Gate3 -->|reject| CloudCoder
    Gate3 -->|MERGE_APPROVED| MainBranch[main]
```

| Invalid file | The defect |
|---|---|
| `gate1-author-does-not-have-the-gate1-seat` | The author of the Gate 1 verdict does not have the family of Gate 1 |
| `gate1-planner-does-not-have-the-planner-family` | The planner of Gate 1 does not have `fleet.planner` |
| `gate2-coder-has-the-family-of-a-gate` | The coder has the model family of Gate 3 |
| `gate2-coder-is-on-a-host-that-is-not-a-lane` | The coder has the family of a lane and another host |
| `gate2-reject-at-the-round-limit-without-a-next-step` | Reject in round 2 with no `next_step` while `policy.gate2_round_limit` is 2 |
| `gate2-reject-at-the-round-limit-stays-in-its-lane` | Reject in round 2 that orders `SAME_LANE` |
| `gate2-review-round-is-not-the-first-round` | The first Gate 2 review records `review_round` 2 |
| `gate3-author-is-a-human-gatekeeper` | A human with the role GATEKEEPER signs in place of Gate 3. Only the owner can do that |
| `gate3-qa-worker-does-not-have-the-qa-family` | The QA worker of Gate 3 does not have `fleet.qa` |

### Set `fleet-ideal`

The set `fleet-ideal` is the chain of one packet in a fleet with four coder lanes.
The gates have the same model families as in `fleet-minimum`. Only the lanes and the router change.
The packet needs the capability `DISPLAY`. Only the lane `local-lane-01` provides it.
The local coders use an engine in `hosts.local_engines`.

| Job | Model family |
|---|---|
| Gate 1 | `vendor-a/model-a` |
| Plan and Gate 2 | `vendor-b/model-b` |
| Red tests and Gate 3 | `vendor-c/model-c` |
| Code, lane `local-lane-01`, provides `DISPLAY` | `vendor-e/model-e` |
| Code, lane `local-lane-02` | `vendor-f/model-f` |
| Code, lane `local-lane-03` | `vendor-g/model-g` |
| Code, lane `cloud-lane-01` | `vendor-d/model-d` |
| Router, in the cloud | `vendor-h/model-h` |

```mermaid
flowchart TD
    Request[Owner request] --> PlanStep["Plan: model b writes the packet"]
    PlanStep --> TestStep["Red tests: model c writes them"]
    TestStep --> Gate1["Gate 1: model a judges the plan and the tests"]
    Gate1 -->|"REJECT with a cut"| PlanStep
    Gate1 -->|"PASS, hash recorded"| RouterStep["Router: script and cloud model h"]
    subgraph lanes [Coder lanes]
        LocalA["local-lane-01: model e"]
        LocalB["local-lane-02: model f"]
        LocalC["local-lane-03: model g"]
        CloudCoder["cloud-lane-01: model d"]
    end
    RouterStep --> LocalA
    RouterStep --> LocalB
    RouterStep --> LocalC
    RouterStep --> CloudCoder
    LocalA --> Gate2["Gate 2: model b judges the diff"]
    LocalB --> Gate2
    LocalC --> Gate2
    CloudCoder --> Gate2
    Gate2 -->|"reject, or move to a later lane"| RouterStep
    Gate2 -->|"round limit: plan again"| PlanStep
    Gate2 -->|PASS| Gate3["Gate 3: model c checks the hash and the CI run"]
    Gate3 -->|reject| RouterStep
    Gate3 -->|MERGE_APPROVED| MainBranch[main]
```

| Invalid file | The defect |
|---|---|
| `gate2-local-lane-does-not-provide-the-capability` | The coder is on `local-lane-02`. That lane does not provide `DISPLAY` |
| `gate2-cloud-lane-takes-a-local-packet` | The coder is on the cloud lane. The packet lane has runtime `LOCAL` |

### Set `rounds`

The set `rounds` is the timeline of one packet.
Gate 2 rejects the first review and orders `RETURN_TO_GATE1`.
A new Gate 1 PASS comes next. Gate 2 then passes in round 2.
Gate 3 agrees with that last Gate 2 PASS.

| Invalid file | The defect |
|---|---|
| `gate2-pass-does-not-follow-the-reject-round` | The Gate 2 PASS after a reject records `review_round` 1 |
| `gate2-pass-cites-the-first-gate1-after-return` | After `RETURN_TO_GATE1`, Gate 2 cites the first Gate 1 verdict |
| `gate3-cites-the-reject-not-the-last-pass` | Gate 3 cites the Gate 2 reject, not the last Gate 2 PASS |

### Set `fleet-roles`

The set `fleet-roles` is one packet in this topology: a planner, a QA worker, one gatekeeper family, and local coder lanes.

| Job | Model family |
|---|---|
| Gate 1, Gate 2, and Gate 3 | `vendor-a/model-a` |
| Plan | `vendor-b/model-b` |
| Red tests and QA | `vendor-c/model-c` |
| Code, lane `local-lane-01`, provides `DISPLAY` | `vendor-d/model-d` |
| Code, lane `local-lane-02` | `vendor-e/model-e` |
| Router | `vendor-f/model-f` |

The project values set `fleet.one_gatekeeper_family` true.
The packet needs the capability `DISPLAY`. Only `local-lane-01` provides it.

| Invalid file | The defect |
|---|---|
| `gate1-planner-has-the-gatekeeper-family` | The planner has the model family of the gates |
| `gate2-coder-has-the-gatekeeper-family` | The coder has the model family of the gates |

### Set `architecture-planner`

The set `architecture-planner` is one architecture packet that a planner writes.
The project values set `architecture.change_worker_roles` to `OWNER` and `PLANNER`.
The owner signs the Gate 1 PASS and the Gate 3 approval.

| Invalid file | The defect |
|---|---|
| `gate1-architecture-pass-not-signed-by-the-owner` | A gatekeeper signs the Gate 1 PASS of an architecture packet that a planner wrote |
