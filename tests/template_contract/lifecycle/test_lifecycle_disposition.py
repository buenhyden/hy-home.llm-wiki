#!/usr/bin/env python3
"""Verify ADR supersession stays reciprocal and acyclic."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.lifecycle_support import *  # noqa: F401,F403


class LifecycleDispositionTests(LifecycleContractTestsBase):
    def test_adr_supersession_remains_reciprocal_and_acyclic(self) -> None:
        old = lifecycle_document(
            "docs/02.architecture/decisions/0001-old.md",
            "sdlc:architecture-decision",
            "superseded",
            stable_identity="ADR-0001",
            relationship_values=(("superseded_by", "ADR-0002"),),
        )
        new = lifecycle_document(
            "docs/02.architecture/decisions/0002-new.md",
            "sdlc:architecture-decision",
            "accepted",
            stable_identity="ADR-0002",
            relationship_values=(("supersedes", "ADR-0001"),),
        )

        self.assertEqual([], self.codes((old, new)))
        one_sided = lifecycle_document(
            new.path,
            new.profile_id,
            new.status,
            stable_identity=new.stable_identity,
        )
        self.assertIn(
            "LIFECYCLE_SUPERSESSION_ONE_SIDED",
            self.codes((old, one_sided)),
        )


if __name__ == "__main__":
    unittest.main()
