#!/usr/bin/env python3
"""Prove the template asset and native-format diagnostics still fire."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.diagnostic_emission_support import (  # noqa: F401
    governed_spec_document,
    Case,
    DiagnosticEmissionTestCase,
    document,
    loaded_registry,
)

SPEC = governed_spec_document()
SPEC_TEMPLATE = "docs/99.templates/templates/specs/spec.template.md"


def template(*replacements: tuple[str, str], path: str = SPEC_TEMPLATE):
    def build() -> tuple[str, str]:
        text = document(SPEC_TEMPLATE)
        for old, new in replacements:
            text = text.replace(old, new, 1)
        return path, text

    return build


def spec_profile(payload: dict) -> dict:
    return next(item for item in payload["profiles"] if item["id"] == "sdlc:spec")


def native_profile(identifier: str):
    registry = loaded_registry()
    return next(item for item in registry.profiles if item.id == identifier)


def _native_target(profile) -> str:
    return (
        profile.targets[0]
        .replace("[0-9][0-9][0-9][0-9]", "0099")
        .replace("*", "seeded")
    )


def native(identifier: str, build):
    def apply() -> tuple[str, str]:
        profile = native_profile(identifier)
        return _native_target(profile), build(profile)

    return apply


CASES = {
    "DOC_UNREGISTERED_TEMPLATE": Case(
        "template",
        template(path="docs/99.templates/templates/specs/unregistered.template.md"),
    ),
    "DOC_TEMPLATE_KEY_SET": Case("template", template(('layer: "specs"\n', ""))),
    "DOC_TEMPLATE_LAYER_SET": Case(
        "template", template(('layer: "specs"', 'layer: "governance"'))
    ),
    "DOC_TEMPLATE_TYPE_SET": Case(
        "template", template(('type: "sdlc/spec"', 'type: "sdlc/plan"'))
    ),
    "DOC_TEMPLATE_STATUS": Case(
        "template", template(('status: "draft"', 'status: "unregistered"'))
    ),
    "DOC_TEMPLATE_SCALAR_FORMAT": Case(
        "template", template(('version: "0.1.0"', "version: 0.1.0"))
    ),
    "DOC_TEMPLATE_SHARED_VALUE": Case(
        "template", template(('version: "0.1.0"', 'version: "9.9.9"'))
    ),
    "DOC_TEMPLATE_SCALAR_QUOTE": Case(
        "template", template(('owner: "{{OWNER}}"', "owner: '{{OWNER}}'"))
    ),
    "DOC_TEMPLATE_MISSING_SECTION": Case(
        "template", template(("## Verification\n", "## Removed\n"))
    ),
    "DOC_TEMPLATE_UNADMITTED_SECTION": Case(
        "template",
        template(("## Verification\n", "## Verification\n\n## Unadmitted\n")),
    ),
    "DOC_TEMPLATE_VISIBLE_INSTRUCTION": Case(
        "template",
        template(("## Purpose\n", "## Purpose\n\nDescribe the observable behavior.\n")),
    ),
    "DOC_TEMPLATE_AS_OUTPUT": Case(
        "document", lambda: (SPEC_TEMPLATE, document(SPEC_TEMPLATE))
    ),
    "DOC_NATIVE_EMPTY": Case(
        "document", native("governance:claude-agent", lambda profile: "   \n")
    ),
    "DOC_NATIVE_HEADER": Case(
        "document",
        native("governance:claude-agent", lambda profile: "unrelated content\n"),
    ),
    "DOC_NATIVE_FORBIDDEN_KEY": Case(
        "document",
        native(
            "governance:claude-agent",
            lambda profile: document(profile.template).replace(
                "---\n", '---\nlayer: "governance"\n', 1
            ),
        ),
    ),
    "DOC_MISSING_SUPERSEDED_BY": Case(
        "document",
        lambda: (
            "docs/02.architecture/decisions/0005-registry-profile-authority.md",
            document(
                "docs/02.architecture/decisions/0005-registry-profile-authority.md"
            ).replace('status: "accepted"', 'status: "superseded"', 1),
        ),
    ),
    "DOC_INVALID_STABLE_ARTIFACT_ID": Case(
        "document_with_registry",
        lambda payload: (
            spec_profile(payload)["scalar_formats"].update(
                {"owner": "stable-artifact-id"}
            ),
            (SPEC, document(SPEC)),
        )[1],
    ),
}


class TemplateDiagnosticEmissionTests(DiagnosticEmissionTestCase):
    def test_every_registered_case_emits_its_code(self) -> None:
        self.assertTrue(CASES)
        for code, case in sorted(CASES.items()):
            with self.subTest(code=code):
                self.assert_emits(code, case)


if __name__ == "__main__":
    unittest.main()
