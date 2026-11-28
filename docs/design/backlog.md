<!--
SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
SPDX-License-Identifier: LicenseRef-UNSET
-->

# Backlog

Filed packets are in `packets/`.
A READY packet can take a Gate 1 review.
Add a row when you file a packet.
Do not file a feature that has no use case.

| Packet | Status | Use cases | Layer | Depends on | Delivers |
|---|---|---|---|---|---|
| PKT-0001 | READY | UC-01 | domain | none | Item record, save constraint, and the two state transitions |

PKT-0001 is the example. Replace it when the project has a real first packet.
Keep the fixture and the packet in agreement until you replace both.

## Deferred work

Work that a plan left out is in `deferred.json`.
Each item has a packet id, a title, a reason, and the criteria that unblock it.
A packet lists those ids in `deferred_items`.
Write the full packet file when the criteria are met. Then remove the item.
Do not write a full packet for work that is many packets away.

## Amendment rule

A change to a filed packet is a gatekeeper pull request.
See `docs/governance/GOVERNANCE_LINUS.md` section 13.
A change to the architecture page or the fixtures is an owner packet.
See section 16.
A worker branch does not edit another packet file.
A worker branch does not edit `deferred.json`.
