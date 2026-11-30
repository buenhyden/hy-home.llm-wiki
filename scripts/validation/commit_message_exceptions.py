#!/usr/bin/env python3
"""Narrow Commitizen's automated-prefix bypass to generated Git message shapes."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from commit_contract import (  # noqa: E402
    classify_generated,
    load_contract,
    parse_conventional,
)


def native_message_text(message: str) -> str:
    """Match Commitizen 4.15.1's commit-file comment and scissor filtering."""

    lines: list[str] = []
    for line in message.split("\n"):
        if "# ------------------------ >8 ------------------------" in line:
            break
        if not line.startswith("#"):
            lines.append(line)
    return "\n".join(lines)


def check_message(message: str) -> bool:
    """Inspect only messages that Commitizen accepts through prefix exceptions."""

    contract = load_contract()
    candidate = native_message_text(message).strip()
    first_line = candidate.splitlines()[0] if candidate else ""
    matching_prefixes = tuple(
        prefix for prefix in contract.allowed_prefixes if first_line.startswith(prefix)
    )
    if not matching_prefixes:
        return True
    if parse_conventional(candidate, contract) is not None:
        return True
    generated = classify_generated(candidate, contract)
    return (generated == "merge" and "Merge" in matching_prefixes) or (
        generated == "revert" and "Revert" in matching_prefixes
    )


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("expected exactly one commit message file", file=sys.stderr)
        return 2
    try:
        message = Path(argv[1]).read_text(encoding="utf-8")
        if check_message(message):
            return 0
    except (OSError, UnicodeError, ValueError) as error:
        print(f"commit message exception check unavailable: {error}", file=sys.stderr)
        return 2
    print("commit message does not match a generated Git exception", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
