#!/usr/bin/env python3
"""Prove the transition diagnostics still fire for a real break.

Each code is drawn from a seeded change in a committed fixture repository
rather than asserted from a table, so a check that quietly stops reporting
fails here instead of passing in silence.
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.diagnostic_emission_support import (  # noqa: F401
    Case,
    DiagnosticEmissionTestCase,
)
from tests.template_contract.support.transition_support import (
    reported_codes,
    seed_undeclared_movement,
    seed_undeclared_start,
    seed_unresolvable_path,
)

TRANSITION_CASES = {
    "LIFECYCLE_TRANSITION_UNDECLARED": Case(
        "codes", reported_codes(seed_undeclared_movement)
    ),
    "LIFECYCLE_TRANSITION_UNDECLARED_START": Case(
        "codes", reported_codes(seed_undeclared_start)
    ),
    "LIFECYCLE_TRANSITION_UNRESOLVED": Case(
        "codes", reported_codes(seed_unresolvable_path)
    ),
}

CASES = dict(TRANSITION_CASES)


class TransitionDiagnosticEmissionTests(DiagnosticEmissionTestCase):
    def test_every_registered_case_emits_its_code(self) -> None:
        self.assertTrue(CASES)
        for code, case in sorted(CASES.items()):
            with self.subTest(code=code):
                self.assert_emits(code, case)


if __name__ == "__main__":
    unittest.main()
