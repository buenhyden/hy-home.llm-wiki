#!/usr/bin/env python3
"""Print the command a validation profile member runs, or say it has none.

This script is owned by the `ci-quality-check` Skill and used by nothing
else, which is why it lives beside that Skill rather than in the repository's
shared script tree. The Skill asks its caller to reproduce a failure with the narrowest
command the failing job runs. That command is not something a caller knows; it
lives in the profile registry, and reading it by hand means importing a module
and indexing a table. Every invocation of that Skill did the same six lines,
which is the shape the Skill guide names as belonging in a script rather than
in the procedure.

A member with `argv` prints a command to run directly. A member backed by an
adapter has no standalone command, and saying so is the point: the honest
narrow run is then the smallest profile containing it, not a narrow result the
caller never actually obtained.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
VALIDATION = ROOT / "scripts/validation"
if str(VALIDATION) not in sys.path:
    sys.path.insert(0, str(VALIDATION))

import profiles  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(
            "Usage: profile-member-command.py <member>\n"
            "       profile-member-command.py --list",
            file=sys.stderr,
        )
        return 2

    if argv[0] in {"--list", "-l"}:
        for name in sorted(profiles.LEAVES):
            print(name)
        return 0

    member = argv[0]
    leaf = profiles.LEAVES.get(member)
    if leaf is None:
        print(f"unknown member: {member}", file=sys.stderr)
        print(
            "run with --list to see the members the profile registry declares",
            file=sys.stderr,
        )
        return 1

    if leaf.argv:
        print(" ".join(leaf.argv))
        return 0

    print(f"adapter: {leaf.adapter}")
    print(
        "this member has no standalone command; the smallest honest run is the "
        "smallest profile containing it",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
