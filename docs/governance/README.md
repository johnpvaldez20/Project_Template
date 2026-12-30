<!--
SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
SPDX-License-Identifier: LicenseRef-UNSET
-->

# Governance package

| File | What it is |
|---|---|
| `GOVERNANCE_LINUS.md` | The contract. Laws, roles, three gates, lanes, CI, architecture, and amendments. |
| `ADOPTING.md` | How to copy this template into another repository. |
| `OWNER_SETUP.md` | Host settings that only the owner can change. |
| `schemas/common.schema.json` | Shared definitions. |
| `schemas/packet.schema.json` | Work packet plan. No issue number. No base SHA. |
| `schemas/gate1-planning-handoff.schema.json` | Gate 1 verdict. |
| `schemas/gate2-coding-handoff.schema.json` | Gate 2 verdict. |
| `schemas/gate3-qa-merge-handoff.schema.json` | Gate 3 verdict. |
| `schemas/project.schema.json` | The project file `.governance/project.json`. |
| `schemas/use-cases.schema.json` | The use-case catalog. |
| `schemas/state-machines.schema.json` | The state-machine catalog. |
| `schemas/deferred.schema.json` | The ledger of deferred work. |
| `examples/valid/` | Payloads that must validate. |
| `examples/invalid/` | Payloads that must be rejected. |
| `examples/chain/` | An example set. It holds its own project values and the full chain of one packet. |
| `examples/fleet-minimum/` | An example set. The chain of one packet in a fleet of four model families. |
| `examples/fleet-ideal/` | An example set. The chain of one packet in a fleet with three local lanes and one cloud lane. |
| `examples/architecture-planner/` | An example set. One architecture packet that a planner writes. The owner signs Gate 1 and Gate 3. |
| `examples/rounds/` | An example set. The timeline of one packet with a reject, a new Gate 1 PASS, and a later Gate 2 PASS. |
| `examples/fleet-roles/` | An example set. Planner, QA, one gatekeeper family, and local coder lanes. |
| `examples/architecture.json` | The architecture block that the examples use. |
| `examples/fixtures/` | The catalog that the examples use. |

Schemas use JSON Schema 2020-12.
Project values live in `.governance/project.json`.
`python3 tools/gatecheck/gatecheck.py` checks schemas, examples, packets, headers, paths, workflows, imports, and the architecture catalog.
A gate verdict has a gatekeeper or owner author. The author is not the worker.

Schema version is 2.1.1.
A payload of version 2.0.0 or 2.1.0 stays valid.
This is the generic template.
It is not a continuation of a product-specific schema.
