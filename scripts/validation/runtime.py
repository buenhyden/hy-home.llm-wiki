#!/usr/bin/env python3
"""Own the runtime members and compose the checks their modules provide."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime_boundaries  # noqa: E402
import runtime_contracts  # noqa: E402
import root_router_contracts  # noqa: E402
import skill_quality  # noqa: E402

COMMANDS = {
    "contracts": runtime_contracts.validate_runtime_contracts,
    "harness-contract": runtime_boundaries.validate_harness_contract,
    "skill-quality": skill_quality.validate_skill_quality,
    "doc-governance": root_router_contracts.validate_doc_governance,
}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(
            "Usage: runtime.py {contracts|harness-contract|skill-quality|"
            "doc-governance}",
            file=sys.stderr,
        )
        return 2
    command = args[0]
    handler = COMMANDS.get(command)
    if handler is None:
        print(f"Unknown runtime validation command: {command}", file=sys.stderr)
        return 2
    return handler()


if __name__ == "__main__":
    raise SystemExit(main())
