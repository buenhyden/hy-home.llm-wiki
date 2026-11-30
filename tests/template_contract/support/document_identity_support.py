#!/usr/bin/env python3
"""Share the registry handles and identity fixtures the identity tests use."""

from __future__ import annotations


import builtins
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock
import sys

ROOT = Path(__file__).resolve().parents[3]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.validation import documents, spec_evidence, workspace_constants  # noqa: E402
from scripts.lib import (  # noqa: E402
    document_contracts,
    document_identity as document_identity_module,
)

from scripts.lib.document_contracts import (  # noqa: E402
    _validate_document,
    load_registry,
    parse_frontmatter,
)

from scripts.lib.document_identity import resolve_document_identity  # noqa: E402

REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"


class DocumentIdentityTestsBase(unittest.TestCase):
    """Share the fixtures every DocumentIdentityTests concern uses."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        if cls.registry is None or diagnostics:
            raise AssertionError(f"registry failed to load: {diagnostics}")

    def registry_with_requirement_prefix(
        self, prefix: str
    ) -> document_contracts.DocumentRegistry:
        requirement = next(
            profile
            for profile in self.registry.profiles
            if profile.id == "sdlc:requirement"
        )
        changed = replace(
            requirement,
            stable_identity=replace(
                requirement.stable_identity, prefixes={"artifact_id": prefix}
            ),
        )
        return replace(
            self.registry,
            profiles=tuple(
                changed if profile.id == changed.id else profile
                for profile in self.registry.profiles
            ),
        )
