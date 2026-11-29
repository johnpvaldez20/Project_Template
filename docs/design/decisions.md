<!--
SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
SPDX-License-Identifier: LicenseRef-UNSET
-->

# Decisions

Record a closed decision here.
Name the source. Do not write a guess as a fact.

## License

The license is not chosen.
`LicenseRef-UNSET` in `.governance/project.json` is a marker.
It is not a license and it grants no rights.
The owner chooses the SPDX id.
The steps are in `docs/governance/ADOPTING.md`.

## Architecture changes

An edit to tenets, layers, use cases, or state machines is its own packet.
The worker role is OWNER.
The owner approves that pull request.
The gatekeeper squash-merges after Gate 3.

## Open items

Move a closed item from this list into a decision section above.

- [ ] Choose the SPDX license id.
- [ ] Replace the brackets in `ARCHITECTURE.md`.
- [ ] Confirm the layer directories.
- [ ] Confirm the import map in `architecture.import_rules`.
- [ ] Choose the worker account and the gatekeeper account.
- [ ] Decide the optional policies: locked tests, model independence, and packet limits.
- [ ] Decide if the project has a fleet. Record the model family of each gate and of each lane.
- [ ] Do the host steps in `docs/governance/OWNER_SETUP.md`.
