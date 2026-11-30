#!/usr/bin/env python3
"""The scalar-format branches and the registered format set name one thing."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import ast
import unittest

from tests.template_contract.support.document_contract_support import *  # noqa: F401,F403

from scripts.lib.document_contract_types import SCALAR_FORMATS  # noqa: E402

DISPATCH_SOURCE = ROOT / "scripts/lib/document_validation.py"  # noqa: F405
BINDING = "scalar_formats"


def _dispatch_variable(loop: ast.For) -> str | None:
    """Return the format name a loop over `profile.scalar_formats` binds.

    The anchor is the iterated binding, never the loop variable's name. A scan
    keyed on the identifier `scalar_format` also matches an unrelated `kind`
    comparison in the CommonMark block reader, and reports that collision as a
    defect; a scan keyed on the binding cannot.
    """

    if not any(
        isinstance(node, ast.Attribute) and node.attr == BINDING
        for node in ast.walk(loop.iter)
    ):
        return None
    target = loop.target
    if not isinstance(target, ast.Tuple) or len(target.elts) != 2:
        return None
    second = target.elts[1]
    return second.id if isinstance(second, ast.Name) else None


def _dispatch_literals() -> tuple[int, set[str]]:
    """Return how many dispatches were found and the formats they compare."""

    tree = ast.parse(DISPATCH_SOURCE.read_text(encoding="utf-8"))
    dispatches = 0
    literals: set[str] = set()
    for loop in ast.walk(tree):
        if not isinstance(loop, ast.For):
            continue
        variable = _dispatch_variable(loop)
        if variable is None:
            continue
        dispatches += 1
        for node in ast.walk(loop):
            if not isinstance(node, ast.Compare):
                continue
            if not isinstance(node.left, ast.Name) or node.left.id != variable:
                continue
            literals.update(
                comparator.value
                for comparator in node.comparators
                if isinstance(comparator, ast.Constant)
                and isinstance(comparator.value, str)
            )
    return dispatches, literals


class ScalarFormatBranchTests(unittest.TestCase):
    """SPEC-0068: a branch no registry reaches and a format nothing enforces
    are the same defect facing opposite directions.

    `validate_document` dispatched on `"stage"`, which `SCALAR_FORMATS` does not
    contain and every validating loader refuses. Nothing reported it, because
    the branch carried an emission case that built the profile dataclass
    directly and skipped `validate_registry`, proving the branch fires for an
    input no loader produces.
    """

    def setUp(self) -> None:
        self.dispatches, self.literals = _dispatch_literals()

    def test_the_dispatch_is_located_exactly_once(self) -> None:
        """A guard that finds nothing agrees with everything.

        Without this, renaming or removing the loop leaves an empty literal set
        that would still have to be compared, and the comparison below would
        report the registered formats as unenforced rather than reporting that
        the guard itself stopped working.
        """

        self.assertEqual(1, self.dispatches)

    def test_every_branch_names_a_registered_format(self) -> None:
        unregistered = sorted(self.literals - SCALAR_FORMATS)
        self.assertEqual(
            [],
            unregistered,
            "no loaded registry can carry these formats, so the branch is dead",
        )

    def test_every_registered_format_has_a_branch(self) -> None:
        unenforced = sorted(SCALAR_FORMATS - self.literals)
        self.assertEqual(
            [],
            unenforced,
            "a profile may declare these formats and nothing would check them",
        )


if __name__ == "__main__":
    unittest.main()
