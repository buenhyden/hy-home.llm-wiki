#!/usr/bin/env python3
"""Own the `lifecycle-transitions` validation member.

`scripts/lib/lifecycle_transitions.py` holds the comparison; this file is the
thin CLI that loads the Registry, runs it against the working tree, and
reports the result the way every other validation member does.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from document_contracts import load_registry  # noqa: E402
from lifecycle_transitions import (  # noqa: E402
    changed_transition_diagnostics,
    has_comparable_history,
)
from release_projection import prove_release_projection  # noqa: E402
from spec_plan_authority import selector_invocation  # noqa: E402

SCRIPT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REGISTRY = "docs/99.templates/registry.json"


def validate_transitions(root: Path | None = None) -> int:
    """Reject a status movement no profile declares, scoped to changed paths."""

    resolved_root = (
        root
        if root is not None
        else Path(os.environ.get("PROJECT_TEMPLATE_ROOT", SCRIPT_ROOT)).resolve()
    )
    registry, diagnostics = load_registry(
        resolved_root / DEFAULT_REGISTRY, repo_root=resolved_root
    )
    print("=== Lifecycle Transition Validation ===")
    if registry is None:
        for item in diagnostics:
            print(f"  ERROR: {item.code}: {item.path}")
        return 1
    source_oid = os.environ.get("PROJECT_TEMPLATE_RELEASE_SOURCE")
    if source_oid is not None:
        proof = prove_release_projection(resolved_root, source_oid)
        if proof.valid:
            print(
                "lifecycle-transitions: proven release projection "
                f"source={proof.source_oid} main={proof.main_oid} "
                f"entries={proof.index_entries}"
            )
            return 0
        print(f"  ERROR: {proof.code}: {proof.message}")
        return 1
    if not has_comparable_history(resolved_root):
        print("lifecycle-transitions: not-applicable (no previous commit to compare)")
        return 0
    findings = changed_transition_diagnostics(registry, resolved_root)
    for item in findings:
        print(f"  ERROR: {item.code}: {item.path}: {item.message}")
    print(f"diagnostics={len(findings)}")
    return 1 if findings else 0


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments:
        print("usage: transitions.py", file=sys.stderr)
        return 2
    with selector_invocation():
        return validate_transitions()


if __name__ == "__main__":
    raise SystemExit(main())
