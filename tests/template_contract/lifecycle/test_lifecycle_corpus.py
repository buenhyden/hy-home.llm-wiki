#!/usr/bin/env python3
"""The lifecycle checkers must see the working tree, not only fixtures."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from datetime import date
from pathlib import Path
import sys
import unittest

from tests.template_contract.support.document_contract_support import *  # noqa: F401,F403

from scripts.lib import document_lifecycle as lifecycle  # noqa: E402

if str(ROOT / "scripts/validation") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts/validation"))

from scripts.validation import documents  # noqa: E402


class LifecycleCorpusReaderTests(unittest.TestCase):
    """A seeded violation proves the canonical lifecycle leaf can detect failure."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = documents.load_registry(
            Path(REGISTRY_PATH), repo_root=Path(ROOT)
        )
        if cls.registry is None or diagnostics:
            raise AssertionError(diagnostics)

    def _read_snapshot(self):
        with documents.selector_invocation():
            return documents.lifecycle_snapshot(Path(ROOT), self.registry)

    def test_a_seeded_violation_is_reported(self) -> None:
        """The negative case. Silence must mean conformance, not blindness."""
        snapshot = self._read_snapshot()
        owner = next(item.owner for item in snapshot if item.profile_id == "sdlc:task")
        seeded = tuple(
            lifecycle.LifecycleDocument(
                path=f"docs/03.specs/0999-seeded/tasks/tsk-000{number}-seeded.md",
                profile_id="sdlc:task",
                status="in-progress",
                owner=owner,
                last_updated=date.today(),
                related_paths=(),
                h2_sections=(),
                stable_identity="SPEC-0999",
            )
            for number in (1, 2)
        )
        diagnostics = lifecycle.validate_lifecycle_snapshot(
            self.registry, snapshot + seeded, as_of=date.today()
        )
        self.assertIn("LIFECYCLE_WIP_LIMIT", [item.code for item in diagnostics])


if __name__ == "__main__":
    unittest.main()
