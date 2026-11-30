#!/usr/bin/env python3
"""Verify that every governed path resolves one stable document identity."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.document_identity_support import *  # noqa: F401,F403
from tests.template_contract.support.document_identity_support import _validate_document  # noqa: F401


class DocumentIdentityTests(DocumentIdentityTestsBase):
    def test_identity_consumer_reports_the_mismatch(self) -> None:
        malformed_requirement = {
            "path": "docs/01.requirements/0001-agentic-sdlc-template-governance.md",
            "fields": {
                "type": "sdlc/requirement",
            },
        }
        result = spec_evidence.check_identity(self.registry, malformed_requirement)

        self.assertEqual("DOC_IDENTITY_MISMATCH", result[0].code)
        self.assertEqual("sdlc:requirement", result[0].profile)

    def test_resolved_identity_uses_current_registry_values(self) -> None:
        identity, diagnostics = resolve_document_identity(
            self.registry,
            path="docs/01.requirements/0001-agentic-sdlc-template-governance.md",
            fields={
                "type": "sdlc/requirement",
                "artifact_id": "REQ-0001",
            },
        )

        self.assertEqual((), diagnostics)
        self.assertIsNotNone(identity)
        assert identity is not None
        self.assertEqual("sdlc:requirement", identity.profile_id)
        self.assertEqual("artifact_id", identity.stable_key)
        self.assertEqual("REQ-0001", identity.stable_value)
        self.assertEqual("REQ-0001", identity.owner_value)
        self.assertIsNone(identity.component)
        self.assertEqual("authority", identity.lifecycle_class)

    def test_resolver_uses_profile_owned_identity_for_task_components(self) -> None:
        identity, diagnostics = resolve_document_identity(
            self.registry,
            path="docs/03.specs/0999-identity/tasks/tsk-0999-component.md",
            fields={
                "type": "sdlc/task",
                "artifact_id": "SPEC-0999-TSK-0999",
                "parent_ids": ["SPEC-0999-PLAN-0001"],
            },
        )

        self.assertEqual((), diagnostics)
        self.assertIsNotNone(identity)
        assert identity is not None
        self.assertEqual("sdlc:task", identity.profile_id)
        self.assertEqual("artifact_id", identity.stable_key)
        self.assertEqual("SPEC-0999-TSK-0999", identity.stable_value)
        self.assertEqual("SPEC-0999-TSK-0999", identity.owner_value)
        self.assertIsNone(identity.component)
        self.assertEqual("execution", identity.lifecycle_class)

    def test_incident_package_identity_exposes_owner_and_component_values(self) -> None:
        identity, diagnostics = resolve_document_identity(
            self.registry,
            path="docs/05.operations/incidents/2026/inc-0001-owner-contract/incident.md",
            fields={
                "type": "operation/incident",
                "artifact_id": "inc-2026-0001",
                "component": "incident",
            },
        )

        self.assertEqual((), diagnostics)
        self.assertIsNotNone(identity)
        assert identity is not None
        self.assertEqual("operation:incident", identity.profile_id)
        self.assertEqual("artifact_id", identity.stable_key)
        self.assertEqual("inc-2026-0001", identity.stable_value)
        self.assertEqual("inc-2026-0001", identity.owner_value)
        self.assertEqual("incident", identity.component)

    def test_registry_identity_kinds_require_every_non_empty_stable_key(self) -> None:
        cases = (
            (
                "artifact",
                "docs/05.operations/guides/0001-workspace-onboarding.md",
                {
                    "type": "operation/guide",
                    "artifact_id": "GDE-0001",
                },
                ("artifact_id",),
            ),
            (
                "package",
                "docs/01.requirements/0001-agentic-sdlc-template-governance.md",
                {
                    "type": "sdlc/requirement",
                    "artifact_id": "REQ-0001",
                },
                ("artifact_id",),
            ),
            (
                "package-component",
                "docs/05.operations/incidents/2026/inc-0001-owner-contract/postmortem.md",
                {
                    "type": "operation/postmortem",
                    "artifact_id": "inc-2026-0001-PM",
                    "component": "postmortem",
                },
                ("artifact_id", "component"),
            ),
            (
                "component",
                "docs/03.specs/0999-identity/tasks/tsk-0999-component.md",
                {
                    "type": "sdlc/task",
                    "artifact_id": "SPEC-0999-TSK-0999",
                    "parent_ids": ["SPEC-0999-PLAN-0001"],
                },
                ("artifact_id",),
            ),
        )
        for kind, path, complete_fields, stable_keys in cases:
            for missing_key in stable_keys:
                for invalid_value in (None, "", "   "):
                    with self.subTest(
                        kind=kind,
                        missing_key=missing_key,
                        invalid_value=invalid_value,
                    ):
                        fields = dict(complete_fields)
                        if invalid_value is None:
                            fields.pop(missing_key)
                        else:
                            fields[missing_key] = invalid_value

                        identity, diagnostics = resolve_document_identity(
                            self.registry,
                            path=path,
                            fields=fields,
                        )

                        self.assertIsNone(identity)
                        self.assertEqual(1, len(diagnostics))
                        self.assertEqual("DOC_IDENTITY_MISMATCH", diagnostics[0].code)
                        self.assertEqual("error", diagnostics[0].severity)
                        self.assertEqual(path, diagnostics[0].path)
                        profile_id = complete_fields["type"].replace("/", ":")
                        self.assertEqual(profile_id, diagnostics[0].profile)
                        self.assertEqual(
                            f"Stable identity for profile '{profile_id}' requires "
                            f"non-empty fields: {missing_key}.",
                            diagnostics[0].message,
                        )

    def test_identity_resolution_does_not_require_non_identity_optional_fields(
        self,
    ) -> None:
        identity, diagnostics = resolve_document_identity(
            self.registry,
            path="docs/05.operations/incidents/2026/inc-0001-owner-contract/postmortem.md",
            fields={
                "type": "operation/postmortem",
                "artifact_id": "inc-2026-0001-PM",
                "component": "postmortem",
            },
        )

        self.assertEqual((), diagnostics)
        self.assertIsNotNone(identity)
        assert identity is not None
        self.assertEqual("inc-2026-0001-PM", identity.owner_value)
        self.assertEqual("postmortem", identity.component)

    def test_invalid_stable_values_fail_resolution_and_every_identity_consumer(
        self,
    ) -> None:
        cases = (
            (
                "docs/01.requirements/0001-governance.md",
                {"type": "sdlc/requirement"},
                {"artifact_id": "REQ-9999"},
            ),
            (
                "docs/01.requirements/0001-governance.md",
                {"type": "sdlc/requirement"},
                {"artifact_id": "NOT-AN-ID"},
            ),
            (
                "docs/01.requirements/0001-governance.md",
                {"type": "sdlc/requirement"},
                {"artifact_id": "REQ-001"},
            ),
            (
                "docs/01.requirements/0001-governance.md",
                {"type": "sdlc/requirement"},
                {"artifact_id": "GDE-0001"},
            ),
            (
                "docs/05.operations/guides/0002-onboarding.md",
                {"type": "operation/guide"},
                {"artifact_id": "GDE-0003"},
            ),
            (
                "docs/03.specs/0999-governance/tasks/tsk-0999-resolver.md",
                {"type": "sdlc/task"},
                {"artifact_id": "SPEC-0999-TSK-0998", "spec_id": "SPEC-0999"},
            ),
            (
                "docs/03.specs/0999-governance/tasks/tsk-0999-resolver.md",
                {"type": "sdlc/task"},
                {"artifact_id": "SPEC-0998-TSK-0999", "spec_id": "SPEC-0998"},
            ),
            (
                "docs/03.specs/0999-governance/tasks/tsk-0999-resolver.md",
                {"type": "sdlc/task"},
                {"artifact_id": "REQ-0999-TSK-0999", "spec_id": "REQ-0999"},
            ),
            (
                "docs/90.references/audits/0001-governance/report.md",
                {"type": "reference/audit"},
                {"audit_id": "AUD-0002"},
            ),
            (
                "docs/05.operations/incidents/2026/inc-0001-outage/incident.md",
                {"type": "operation/incident"},
                {"incident_id": "INC-0002", "component": "incident"},
            ),
            (
                "docs/05.operations/incidents/2026/inc-0001-outage/postmortem.md",
                {"type": "operation/postmortem"},
                {"incident_id": "inc-2026-0001", "component": "incident"},
            ),
        )
        for path, profile_fields, stable_fields in cases:
            with self.subTest(path=path, stable_fields=stable_fields):
                fields = {**profile_fields, **stable_fields}
                identity, diagnostics = resolve_document_identity(
                    self.registry, path=path, fields=fields
                )
                self.assertIsNone(identity)
                self.assertTrue(diagnostics)
                self.assertEqual("DOC_IDENTITY_MISMATCH", diagnostics[0].code)
                self.assertEqual(
                    [asdict(item) for item in diagnostics],
                    [
                        asdict(item)
                        for item in spec_evidence.check_identity(
                            self.registry, {"path": path, "fields": fields}
                        )
                    ],
                )

    def test_identity_prefixes_follow_the_selected_registry_profile(self) -> None:
        registry = self.registry_with_requirement_prefix("ALT")
        for value, valid in (("ALT-0001", True), ("REQ-0001", False)):
            with self.subTest(value=value):
                identity, diagnostics = resolve_document_identity(
                    registry,
                    path="docs/01.requirements/0001-governance.md",
                    fields={
                        "type": "sdlc/requirement",
                        "artifact_id": value,
                    },
                )
                if valid:
                    self.assertEqual((), diagnostics)
                    self.assertIsNotNone(identity)
                else:
                    self.assertIsNone(identity)
                    self.assertEqual("DOC_IDENTITY_MISMATCH", diagnostics[0].code)

    def test_requirement_prefix_is_shared_by_body_and_document_validation(
        self,
    ) -> None:
        registry = self.registry_with_requirement_prefix("ALT")
        path = "docs/01.requirements/0001-agentic-sdlc-template-governance.md"
        text = (ROOT / path).read_text(encoding="utf-8").replace("REQ-0001", "ALT-0001")
        parsed, _ = parse_frontmatter(text, path=path)
        assert parsed is not None
        identity, diagnostics = resolve_document_identity(
            registry, path=path, fields=parsed.fields
        )
        self.assertEqual((), diagnostics)
        assert identity is not None
        with self.subTest(consumer="body"):
            self.assertEqual(
                (),
                document_identity_module.check_requirement_identity(
                    identity, parsed.body
                ),
            )
            for invalid_id in (
                "REQ-0001-FR-0001",
                "ALT-0002-FR-0001",
                "ALT-0001-FR-001",
            ):
                with self.subTest(invalid_id=invalid_id):
                    self.assertTrue(
                        document_identity_module.check_requirement_identity(
                            identity,
                            parsed.body.replace("ALT-0001-FR-0001", invalid_id, 1),
                        )
                    )
        with self.subTest(consumer="document"):
            self.assertEqual(
                [], document_contracts.validate_document(registry, path=path, text=text)
            )

    def test_document_validation_rejects_inconsistent_requirement_identity(
        self,
    ) -> None:
        path = "docs/01.requirements/0001-agentic-sdlc-template-governance.md"
        text = (ROOT / path).read_text(encoding="utf-8")
        self.assertEqual(
            [],
            document_contracts.validate_document(self.registry, path=path, text=text),
        )

        cases = (
            (
                path,
                text.replace('artifact_id: "REQ-0001"', 'artifact_id: "REQ-9999"', 1),
            ),
            (
                path,
                text.replace('artifact_id: "REQ-0001"', 'artifact_id: "NOT-AN-ID"', 1),
            ),
            (
                path,
                text.replace('artifact_id: "REQ-0001"', 'artifact_id: "GDE-0001"', 1),
            ),
            (
                path.replace("/0001-", "/0002-", 1),
                text.replace('artifact_id: "REQ-0001"', 'artifact_id: "REQ-0002"', 1),
            ),
            (path, text.replace("REQ-0001-FR-0001", "REQ-0002-FR-0001", 1)),
            (path, text.replace("REQ-0001-NFR-0001", "REQ-0002-NFR-0001", 1)),
            (path, text.replace("REQ-0001-IF-0001", "REQ-0002-IF-0001", 1)),
            (path, text.replace("REQ-0001-FR-0001", "FR-0001", 1)),
            (path, text.replace("REQ-0001-FR-0001", "REQ-0001-FR-001", 1)),
            (path, text.replace("REQ-0001-FR-0001", "REQ-0001-FR-", 1)),
            (path, text.replace("REQ-0001-FR-0001", "REQ-FR-0001", 1)),
            (path, text.replace("REQ-0001-FR-0001", "REQ--FR-0001", 1)),
        )
        for index, (candidate_path, candidate_text) in enumerate(cases):
            with self.subTest(case=index, consumer="document"):
                diagnostics = document_contracts.validate_document(
                    self.registry, path=candidate_path, text=candidate_text
                )
                self.assertIn(
                    "DOC_IDENTITY_MISMATCH", [item.code for item in diagnostics]
                )

    def test_existing_task_audit_and_research_identity_semantics_are_preserved(
        self,
    ) -> None:
        cases = (
            (
                "docs/03.specs/0999-identity/tasks/tsk-0999-component.md",
                {
                    "type": "sdlc/task",
                    "artifact_id": "SPEC-0999-TSK-0999",
                    "parent_ids": ["SPEC-0999-PLAN-0001"],
                },
                "SPEC-0999-TSK-0999",
                "SPEC-0999-TSK-0999",
                None,
            ),
            (
                "docs/90.references/audits/0001-owner-contract/m0001-a.md",
                {
                    "type": "reference/audit",
                    "artifact_id": "AUD-0001-m0001",
                },
                "AUD-0001-m0001",
                "AUD-0001-m0001",
                None,
            ),
            (
                "docs/90.references/research/0001-owner-contract/m0001-a.md",
                {
                    "type": "reference/research",
                    "artifact_id": "RES-0001-m0001",
                },
                "RES-0001-m0001",
                "RES-0001-m0001",
                None,
            ),
        )
        for path, fields, stable_value, owner_value, component in cases:
            with self.subTest(path=path):
                identity, diagnostics = resolve_document_identity(
                    self.registry, path=path, fields=fields
                )
                self.assertEqual((), diagnostics)
                self.assertIsNotNone(identity)
                assert identity is not None
                self.assertEqual(stable_value, identity.stable_value)
                self.assertEqual(owner_value, identity.owner_value)
                self.assertEqual(component, identity.component)

    def test_validate_document_consumes_provided_identity_without_reresolving(
        self,
    ) -> None:
        path = "docs/01.requirements/0001-agentic-sdlc-template-governance.md"
        text = (ROOT / path).read_text(encoding="utf-8")
        parsed, parse_diagnostics = parse_frontmatter(text, path=path)
        self.assertIsNotNone(parsed)
        self.assertEqual([], parse_diagnostics)
        assert parsed is not None
        identity, identity_diagnostics = resolve_document_identity(
            self.registry,
            path=path,
            fields=parsed.fields,
        )
        self.assertIsNotNone(identity)
        self.assertEqual((), identity_diagnostics)
        assert identity is not None

        with mock.patch(
            "scripts.lib.document_validation._resolve_document_identity",
            side_effect=AssertionError("validate_document resolved identity twice"),
        ):
            diagnostics = _validate_document(
                self.registry,
                path=path,
                text=text,
                identity=identity,
            )

        self.assertEqual([], diagnostics)

    def test_provided_identity_does_not_skip_requirement_body_validation(self) -> None:
        path = "docs/01.requirements/0001-agentic-sdlc-template-governance.md"
        text = (ROOT / path).read_text(encoding="utf-8")
        parsed, parse_diagnostics = parse_frontmatter(text, path=path)
        self.assertEqual([], parse_diagnostics)
        assert parsed is not None
        identity, identity_diagnostics = resolve_document_identity(
            self.registry, path=path, fields=parsed.fields
        )
        self.assertEqual((), identity_diagnostics)
        assert identity is not None
        with mock.patch(
            "scripts.lib.document_validation._resolve_document_identity",
            side_effect=AssertionError("validate_document resolved identity twice"),
        ):
            diagnostics = _validate_document(
                self.registry,
                path=path,
                text=text.replace("REQ-0001-FR-0001", "REQ-0002-FR-0001", 1),
                identity=identity,
            )
        self.assertIn("DOC_IDENTITY_MISMATCH", [item.code for item in diagnostics])


if __name__ == "__main__":
    unittest.main()
