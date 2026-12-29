#!/usr/bin/env python3
# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""The one path rule and the packet directory.

A normal repository path has no empty segment, no `.` segment, and no `..`
segment. A trailing slash is allowed. Each checker module reads these names
from this file.
"""

from __future__ import annotations

PACKETS_DIR = "docs/design/packets"


def path_is_normal(path: str) -> bool:
    """False for an empty segment, a . segment, and a .. segment."""
    parts = path.split("/")
    if len(parts) > 1 and parts[-1] == "":
        parts = parts[:-1]
    return all(part not in ("", ".", "..") for part in parts)
