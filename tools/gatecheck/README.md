<!--
SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
SPDX-License-Identifier: LicenseRef-UNSET
-->

# Gate checker

This tool needs Python 3.9 or later.
It uses the standard library only.
It does not install a third-party package.
A product language is not required to run the gates.
It uses Git to list the files and to read a pull request.

The project file is `.governance/project.json`.
Change that file to adopt the template.
Read `docs/governance/ADOPTING.md`.

## Run

```text
python3 tools/gatecheck/gatecheck.py
python3 -m unittest discover -s tools/gatecheck -v
python3 tools/gatecheck/gatecheck.py --spdx-only
python3 tools/gatecheck/gatecheck.py --pr
```

Exit code 0 means the report has no failures.
The CI job name is `ci.job_name` in the project file.
CI runs the unit tests on Python 3.9 and on the newest Python 3.

| Command | Use |
|---|---|
| `gatecheck.py` | Check the full repository. |
| `architecture.py` | Check the catalog, the packets, and the import direction only. |
| `gatecheck.py --payload FILE` | Check one or more gate payloads in files. |
| `gatecheck.py --pr` | Check the commits between the base branch and the head commit. |
| `gatecheck.py --evidence` | Check the test report and the coverage report in `ci.evidence`. |
| `gatecheck.py --spdx-only` | Check the SPDX headers only. |
| `gatecheck.py --stats FILE` | Count the verdicts in saved payload files. |
| `router.py` | Print the lane for each packet that is ready. For a project with a fleet. |

A report line starts with `ok`, `info`, or `FAIL`.
An `info` line is a measured fact. Copy it into a verdict.

## Check a payload

Save the payload in a file. The file holds one JSON object.
The file can also hold comment text with `json gate-payload` blocks.
The name `-` reads standard input.

```text
python3 tools/gatecheck/gatecheck.py --payload gate1.json gate2.json gate3.json
```

The checker applies the schema and the project rules.
It compares each payload with the packet file in `docs/design/packets/`.
It compares the payloads of one packet with each other as one timeline.
A real payload contains no `{{` token.

## Count the verdicts

Save the comments of an issue or of a pull request in a file with the host CLI.
The file can hold the verdicts of many packets.

```text
python3 tools/gatecheck/gatecheck.py --stats issue-12.txt pull-14.txt
```

The command prints the count of each verdict at each gate.
It prints one line for each gate, worker role, and model family.
That line gives the count of verdicts and the count that did not pass.
It prints the count of reverts that a Gate 3 verdict ordered.
Use the numbers to decide which model family does which job.
The command does not check a payload. `--payload` does that.

## Give packets to lanes

A project with a `fleet` block has coder lanes. The router gives each ready packet to a lane.

```text
python3 tools/gatecheck/router.py
python3 tools/gatecheck/router.py --issues issues.json
python3 tools/gatecheck/router.py --choose PKT-0007=cloud-lane-01 --apply
```

The router reads the READY packet files and the issues of the host.
Without `--issues`, it calls the host CLI. With `--issues`, it reads a file with this output:

```text
gh issue list --state all --limit 1000 --json number,title,state,labels
```

A packet is ready when its issue is open and has the label `gate-1:pass`.
Each packet in `depends_on_packets` must have a closed issue with the label `gate-3:merge-approved`.
The line `assign` names the first lane in `fleet.lanes` that can take the packet and has no packet.
The line `wait` gives the reason that a packet does not start.
The line `stop` is a failure: no lane can take the packet.
`--choose` takes another lane for one packet. The script refuses a lane that it does not permit.
`--apply` writes the label `lane:<lane id>` on the issue.
The label `gate-2:move-lane` sends a packet to a later lane in the list.

The router keeps no state. Each decision is a label on an issue.
The router gives no verdict and does not merge.

## Check a pull request

```text
git fetch origin main
python3 tools/gatecheck/gatecheck.py --pr
```

The base is `origin/$GITHUB_BASE_REF`, then `origin/main`. `--base` sets another ref.
The branch is `$GITHUB_HEAD_REF`, then the current branch. `--branch` sets another name.
The head is `HEAD`. `--head` sets another commit. A job can check a commit that is not checked out.
The check reads the packet, the tests, and the tree from that head commit with Git.
It does not read the work tree.
The check prints the head SHA, the base SHA, and each modified file.
It fails when the base branch moved.
On a `pkt/<id>-<slug>` branch, it reads the packet file from the base commit.
When the packet is new, it reads the packet file from the head commit.
A packet that is new on its branch cannot use `gatekeeper_packet`, `architecture_change`, or `size_waiver`.
That packet fails with `PRIVILEGE_NOT_ON_BASE`. File such a packet on the base branch first.
A normal packet keeps the flow with one branch.
It fails on a file outside `allowed_files`.
It fails on a protected path without a gatekeeper packet.
A packet with `gatekeeper_packet` true needs a worker with the role GATEKEEPER or OWNER.
It fails when a planned regression test is not in the tree of the head commit.
For a packet with `test_paths`, it prints `tests_hash`: one hash of the locked tests on the head commit.
It then fails when no file is under those paths.
It prints `lines_changed`: the lines that the branch adds and removes outside `test_paths`.
It fails when the branch is above a limit of `policy.packet_limits` and the packet has no `size_waiver`.
It fails with `BINARY_FILE` when a binary file is not named exactly in `allowed_files`.
While the identity is the placeholder, a branch that is not a packet branch gets a notice.
After adoption, that branch fails with `NOT_A_PACKET_BRANCH` unless it matches `scope.other_branches`.
A `revert_only` branch passes only when its diff is the exact inverse of one commit on the base branch.

## What it checks

1. Each schema file is a JSON document with `$schema` and `$id`.
2. The project file matches `project.schema.json` and the rules in `projectfile.py`.
3. Valid examples and packet files match the schema for their `gate` value.
   A schema pattern uses ASCII classes. `$` matches only the end of the text.
4. Invalid examples fail the schema or a project rule. Each one has a row in the examples page.
   An example set has its own project values. The payloads of its chain agree with each other.
   A set can hold many verdicts of one gate. An invalid payload then replaces the valid payload with the same URL.
5. Packet ids match file names and the configured prefix.
6. Dependencies exist and do not cycle.
7. Scopes overlap only when one packet depends on the other.
8. A packet file has no `issue_number` and no `base_sha`.
9. A verdict has a gatekeeper or owner author. The author is not the worker.
10. CI evidence for Gate 3 matches the head SHA and the configured checks. Each test counter is present.
11. SPDX headers match the project file where the format allows a header.
12. Top-level names, `CODEOWNERS`, the workflows, and the ruleset file match the project file.
    Each workflow and the work packet form use the YAML subset in `yamlsubset.py`.
    Text outside that subset is an error.
    Each required check is one step. Its `run` value is the exact command.
    The checker rejects `continue-on-error`, an `if` on the required job, and `${{` in a `run` value.
    The `scope` step comes before the `test` step by its position.
13. Each action is pinned to a full commit SHA. Each workflow has a `permissions` block.
    The permissions of the CI workflow are `contents: read` only.
    The triggers come from the permitted events `pull_request` and `push`.
    An event that starts from text that a worker writes is an error.
    A workflow that runs on a pull request event uses no secret.
    The denylist of product-stack names applies only while the project identity is the placeholder.
14. A READY packet and a Gate 1 PASS cite known use cases.
15. Allowed files sit under the declared layer, except exempt paths.
16. Each cited constraint, each transition, and each forbidden transition names a regression test.
    The checker counts the transition tests across all packets.
17. An architecture edit is its own packet. The worker role is in `architecture.change_worker_roles`.
    The default is OWNER only. With PLANNER in the list, the owner signs Gate 1 and Gate 3 of that packet.
18. Each source file in a layer follows `architecture.import_rules`.
19. The tree has no forbidden construct from the project file.
20. The tree has no environment file and no text with the shape of a secret.
21. The coder is not the planner, unless the Gate 1 verdict permits it.
22. A packet with `test_paths` has locked tests. Each test path is in `allowed_files`.
23. A Gate 3 approval has the tests hash of the red run, and the hash that Gate 1 recorded.
24. The test author is not the coder. The test author is not the author of the Gate 1 verdict.
25. With `policy.model_independence`, no model family judges its own work.
26. An engine in `hosts.local_engines` has runtime `LOCAL`.
27. The ledger of deferred work matches its schema. An item is not also a packet file.
    An item can cite a state machine. That machine is then covered.
28. Each deferred item of a packet is in the ledger, or it is a packet file.
29. A final plan and a packet branch are in the limits of `policy.packet_limits`, or the packet has a `size_waiver`.
    Gate 1 counts the `allowed_files` entries outside `test_paths`.
    With `max_files` set, a directory entry outside `test_paths` is an error.
30. With a fleet, the three gates have three model families. No coder lane has the family of a gate.
    Only `fleet.one_gatekeeper_family` true permits one family on the three gates.
    `fleet.planner` and `fleet.qa` each differ from the other, from each gate family, and from each lane family.
    The planner of Gate 1 has the planner family. The test author and the QA worker have the QA family.
31. With a fleet, the author of a verdict has the family of its gate, or the author is the owner.
32. With a fleet, the coder agrees with one lane, and that lane can take the packet.
33. With `policy.gate2_round_limit`, a Gate 2 reject at the limit moves the packet or returns it to Gate 1.
    The checker reads many verdicts of each gate as one timeline.
    Each `REJECT_AND_REVERT` adds one to `review_round`. A stale base is not a round.
    Gate 3 agrees with the last Gate 2 PASS on its head SHA.
    After `RETURN_TO_GATE1`, a new Gate 1 PASS comes before the next Gate 2 verdict.
34. A packet with `gatekeeper_packet` true has a worker with the role GATEKEEPER or OWNER.
35. After adoption, a branch that is not a packet branch matches `scope.other_branches`, or it fails.
36. A binary file is in `allowed_files` by its exact name, or the `scope` check fails with `BINARY_FILE`.

## Modules

| File | Contents |
|---|---|
| `gatecheck.py` | Command line. Examples, packets, and the report. |
| `architecture.py` | Catalog rules, layer rules, and import rules. |
| `importscan.py` | Parsers that read the imports of one source file. |
| `payloadrules.py` | Rules on a packet or a gate payload that a schema cannot state. |
| `handoff.py` | Payloads in files. Comparison with the packet and with each other. |
| `deferred.py` | The ledger of deferred work. |
| `stats.py` | The count of verdicts in saved payloads. |
| `router.py` | The lane for each packet that is ready. |
| `evidence.py` | The pull request check and the report check. |
| `projectfile.py` | Rules on the project file that a schema cannot state. |
| `treecheck.py` | Headers, owners, workflows, ruleset, constructs, and secrets. |
| `yamlsubset.py` | The YAML subset of the workflows and the issue form. |
| `repofiles.py` | The list of repository files. A file that Git ignores is not content. |
| `schema_validate.py` | The JSON Schema subset that the schemas use. |
| `complexity.py` | The cyclomatic complexity of each function. |
| `paths.py` | The one path rule and the packet directory. |
| `repo_fixture.py` | Test support. It builds a template repository for each test. |

## Tests

The tests do not read the project of this repository.
They build a template repository from `testdata/template_repo.json`, the schemas, and the examples.
A project that adopts the template does not edit that snapshot.

In the template repository, a test fails when the snapshot differs from the files.
Write the snapshot again:

```text
python3 tools/gatecheck/repo_fixture.py
```

## Limits

The `python` parser finds each static import and each dynamic import with a literal name.
It does not find an import with a computed name.
The `regex` parser finds only the imports that its patterns describe.
The reviewer checks the rest. The list is in `GOVERNANCE_LINUS.md` section 16.

The checker reads a payload. It cannot prove which model wrote the work.
It compares the model family that each agent declares.

The checker reads a payload. It cannot see which host account posted the payload.
The gatekeeper checks the account. The host rules are in `docs/governance/OWNER_SETUP.md`.
