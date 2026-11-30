#!/usr/bin/env python3
"""Share the registry handles and lifecycle fixtures the lifecycle tests use."""

from __future__ import annotations


from datetime import date
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib import document_contracts as contracts  # noqa: E402
from scripts.lib import document_lifecycle as lifecycle  # noqa: E402

REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"


def lifecycle_document(
    path: str,
    profile_id: str,
    status: str,
    *,
    owner: str = "delivery-lead",
    stable_identity: str | None = None,
    related_paths: tuple[str, ...] = (),
    relationship_values: tuple[tuple[str, str], ...] = (),
    component: str | None = None,
) -> lifecycle.LifecycleDocument:
    return lifecycle.LifecycleDocument(
        path=path,
        profile_id=profile_id,
        status=status,
        owner=owner,
        last_updated=date(2026, 8, 31),
        related_paths=related_paths,
        h2_sections=(),
        stable_identity=stable_identity,
        relationship_values=relationship_values,
        component=component,
    )


class LifecycleContractTestsBase(unittest.TestCase):
    """Share the fixtures every LifecycleContractTests concern uses."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = contracts.load_registry(
            REGISTRY_PATH,
            repo_root=ROOT,
        )
        if cls.registry is None or diagnostics:
            raise AssertionError(diagnostics)
        cls.profiles = {profile.id: profile for profile in cls.registry.profiles}
        cls.controls = {
            control.profile_id: control
            for control in cls.registry.lifecycle_controls.profiles
        }

    def codes(
        self,
        documents: tuple[lifecycle.LifecycleDocument, ...],
    ) -> list[str]:
        return [
            item.code
            for item in lifecycle.validate_lifecycle_snapshot(
                self.registry,
                documents,
                as_of=date(2099, 1, 1),
            )
        ]
