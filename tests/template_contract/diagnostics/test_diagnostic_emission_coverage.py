#!/usr/bin/env python3
"""Require every emitted diagnostic to carry a seeded break or a stated reason."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest
import tempfile

from tests.template_contract.support.diagnostic_emission_support import (
    discover_emitted_codes,
)

from tests.template_contract.diagnostics import (
    test_diagnostic_emission_documents as documents,
)
from tests.template_contract.diagnostics import (
    test_diagnostic_emission_lifecycle as lifecycle,
)
from tests.template_contract.diagnostics import (
    test_diagnostic_emission_registry as registry,
)
from tests.template_contract.diagnostics import (
    test_diagnostic_emission_resolution as resolution,
)
from tests.template_contract.diagnostics import (
    test_diagnostic_emission_routers as routers,
)
from tests.template_contract.diagnostics import (
    test_diagnostic_emission_templates as templates,
)
from tests.template_contract.diagnostics import (
    test_diagnostic_emission_transitions as transitions,
)

CASE_MODULES = (
    documents,
    lifecycle,
    registry,
    resolution,
    routers,
    templates,
    transitions,
)

# A code that no input can reach belongs here with the reason it cannot be
# triggered, so an unreachable claim is stated rather than silent. The mapping
# is compared against discovery too, so a stale reason fails.
UNREACHABLE: dict[str, str] = {}


def registered_cases() -> dict[str, object]:
    cases: dict[str, object] = {}
    for module in CASE_MODULES:
        for code, case in module.CASES.items():
            cases.setdefault(code, case)
    return cases


class DiagnosticEmissionCoverageTests(unittest.TestCase):
    """SPEC-0064: a check that stops firing must fail, not pass quietly."""

    def setUp(self) -> None:
        self.discovered = discover_emitted_codes()
        self.cases = registered_cases()

    def test_discovery_reports_the_validator_codes(self) -> None:
        self.assertGreater(len(self.discovered), 100)
        for code in ("DOC_MISSING_KEY", "FM_DUPLICATE_KEY", "ROUTER_MISSING"):
            with self.subTest(code=code):
                self.assertIn(code, self.discovered)

    def test_discovery_follows_conditional_local_code(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = _Path(directory) / "scripts/lib/seeded.py"
            source.parent.mkdir(parents=True)
            source.write_text(
                'def check(flag):\n    code = "SEED_LEFT" if flag else "SEED_RIGHT"\n'
                '    return Diagnostic(code, path="seed")\n',
                encoding="utf-8",
            )
            self.assertEqual(
                {"SEED_LEFT", "SEED_RIGHT"},
                discover_emitted_codes(_Path(directory)).keys(),
            )

    def test_every_emitted_code_has_a_case_or_a_stated_reason(self) -> None:
        uncovered = sorted(
            code
            for code in self.discovered
            if code not in self.cases and code not in UNREACHABLE
        )
        self.assertEqual([], uncovered)

    def test_no_stated_reason_names_a_code_discovery_does_not_report(self) -> None:
        stale = sorted(code for code in UNREACHABLE if code not in self.discovered)
        self.assertEqual([], stale)

    def test_no_registered_case_names_a_code_discovery_does_not_report(self) -> None:
        stale = sorted(code for code in self.cases if code not in self.discovered)
        self.assertEqual([], stale)

    def test_a_new_code_without_a_case_is_reported(self) -> None:
        """The completeness claim is proven, not assumed."""

        seeded = dict(self.discovered)
        seeded["DOC_SEEDED_UNCOVERED_CODE"] = "seeded_module.py"
        uncovered = sorted(
            code
            for code in seeded
            if code not in self.cases and code not in UNREACHABLE
        )
        self.assertEqual(["DOC_SEEDED_UNCOVERED_CODE"], uncovered)


if __name__ == "__main__":
    unittest.main()
