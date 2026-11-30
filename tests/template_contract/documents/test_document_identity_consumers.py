#!/usr/bin/env python3
"""Verify every identity consumer reports the same diagnostics."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.document_identity_support import *  # noqa: F401,F403


class IdentityConsumerParityTests(DocumentIdentityTestsBase):
    def test_malformed_requirement_candidates_reach_every_consumer(self) -> None:
        path = "docs/01.requirements/0001-agentic-sdlc-template-governance.md"
        text = (ROOT / path).read_text(encoding="utf-8")
        for prefix in ("REQ", "ALT"):
            registry = self.registry_with_requirement_prefix(prefix)
            prefixed_text = text.replace("REQ-0001", f"{prefix}-0001")
            parsed, parse_diagnostics = parse_frontmatter(prefixed_text, path=path)
            self.assertEqual([], parse_diagnostics)
            assert parsed is not None
            identity, diagnostics = resolve_document_identity(
                registry, path=path, fields=parsed.fields
            )
            self.assertEqual((), diagnostics)
            assert identity is not None
            self.assertEqual(
                (),
                document_identity_module.check_requirement_identity(
                    identity,
                    parsed.body + "\nFR, NFR, and IF denote requirement kinds.\n",
                ),
            )
            for invalid_id in (f"{prefix}-0001-FR", f"{prefix}-1.2-FR-0001"):
                candidate_text = prefixed_text.replace(
                    f"{prefix}-0001-FR-0001", invalid_id, 1
                )
                candidate_body = parsed.body.replace(
                    f"{prefix}-0001-FR-0001", invalid_id, 1
                )
                with self.subTest(invalid_id=invalid_id, consumer="body"):
                    diagnostics = document_identity_module.check_requirement_identity(
                        identity, candidate_body
                    )
                    self.assertEqual(
                        ["DOC_IDENTITY_MISMATCH"], [item.code for item in diagnostics]
                    )
                    self.assertIn(repr(invalid_id), diagnostics[0].message)
                with self.subTest(invalid_id=invalid_id, consumer="document"):
                    diagnostics = document_contracts.validate_document(
                        registry, path=path, text=candidate_text
                    )
                    self.assertIn(
                        "DOC_IDENTITY_MISMATCH", [item.code for item in diagnostics]
                    )

    def test_fallback_skips_module_without_file_before_resolving(self) -> None:
        original_import = builtins.__import__

        def import_without_document_contracts(
            name: str,
            globals: object = None,
            locals: object = None,
            fromlist: object = (),
            level: int = 0,
        ) -> object:
            if name == "document_contracts":
                raise ModuleNotFoundError(name)
            return original_import(name, globals, locals, fromlist, level)

        modules = {
            "module_without_file": SimpleNamespace(__file__=None),
            "document_contracts_candidate": SimpleNamespace(
                __file__=str(ROOT / "scripts/lib/document_contracts.py"),
                resolve_profile=document_contracts.resolve_profile,
            ),
        }
        with (
            mock.patch(
                "builtins.__import__", side_effect=import_without_document_contracts
            ),
            mock.patch.object(
                document_identity_module.sys,
                "modules",
                modules,
            ),
        ):
            identity, diagnostics = resolve_document_identity(
                self.registry,
                path="docs/01.requirements/0001-agentic-sdlc-template-governance.md",
                fields={},
            )

        self.assertIsNone(identity)
        self.assertEqual("DOC_IDENTITY_MISMATCH", diagnostics[0].code)


if __name__ == "__main__":
    unittest.main()
