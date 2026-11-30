#!/usr/bin/env python3
"""Prove the resolution, ambiguity, and read diagnostics still fire."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import dataclasses
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.template_contract.support.diagnostic_emission_support import (  # noqa: F401
    governed_spec_document,
    ROOT,
    Case,
    DiagnosticEmissionTestCase,
    contracts,
    document,
    loaded_registry,
)

if str(ROOT / "scripts/validation") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts/validation"))

from scripts.validation import documents as documents_owner  # noqa: E402

SPEC = governed_spec_document()
STAGE_README = "docs/03.specs/README.md"
CLAUDE_AGENT = ".claude/agents/system-architect.md"


def with_cloned_profile(identifier: str):
    """Return a Registry whose profile matches one path twice."""

    registry = loaded_registry()
    original = next(item for item in registry.profiles if item.id == identifier)
    clone = dataclasses.replace(original, id=f"{original.id}-clone")
    return dataclasses.replace(registry, profiles=registry.profiles + (clone,))


def readme_break(insert: str):
    def run() -> list[str]:
        text = document(STAGE_README).replace(
            "## Overview\n", f"## Overview\n\n{insert}\n", 1
        )
        return [
            item.code
            for item in contracts.validate_document(
                loaded_registry(), path=STAGE_README, text=text
            )
        ]

    return run


def _ambiguous_document_codes() -> list[str]:
    registry = with_cloned_profile("sdlc:spec")
    return [
        item.code
        for item in contracts.validate_document(
            registry, path=SPEC, text=document(SPEC)
        )
    ]


def _ambiguous_native_path_codes() -> list[str]:
    registry = with_cloned_profile("governance:claude-agent")
    profile = next(
        item for item in registry.profiles if item.id == "governance:claude-agent"
    )
    return [
        item.code
        for item in contracts.validate_document(
            registry, path=CLAUDE_AGENT, text=document(profile.template)
        )
    ]


def _ambiguous_native_template_codes() -> list[str]:
    registry = with_cloned_profile("governance:claude-agent")
    profile = next(
        item for item in registry.profiles if item.id == "governance:claude-agent"
    )
    return [
        item.code
        for item in contracts.validate_template_asset(
            registry, path=profile.template, text=document(profile.template)
        )
    ]


def _ambiguous_native_target_codes() -> list[str]:
    registry = loaded_registry()
    native = next(
        item for item in registry.profiles if item.id == "governance:claude-agent"
    )
    spec = next(item for item in registry.profiles if item.id == "sdlc:spec")
    broken = dataclasses.replace(spec, targets=native.targets)
    seeded = dataclasses.replace(
        registry,
        profiles=tuple(
            broken if item.id == spec.id else item for item in registry.profiles
        ),
    )
    return [item.code for item in contracts.validate_registry(seeded, repo_root=ROOT)]


def resolution(path: str, fields: dict[str, str]):
    def run() -> list[str]:
        _, diagnostics = contracts.resolve_profile(
            loaded_registry(), path=path, fields=fields
        )
        return [item.code for item in diagnostics]

    return run


def _missing_registry_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        absent = Path(directory) / "absent.json"
        return [
            item.code for item in contracts.load_registry(absent, repo_root=ROOT)[1]
        ]


def _registry_read_error_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "registry.json"
        path.write_bytes(b'{"schema_version": "\xff\xfe"}')
        return [item.code for item in contracts.load_registry(path, repo_root=ROOT)[1]]


def _cli_usage_codes() -> list[str]:
    return [documents_owner._usage_diagnostic("unknown argument").code]


def _document_read_error_codes() -> list[str]:
    return [
        documents_owner._read_diagnostic(
            SPEC, loaded_registry(), OSError("permission denied")
        ).code
    ]


def _identity_history_unavailable_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        return [
            item.code
            for item in contracts.validate_issued_identity_history(
                loaded_registry(), (), root=Path(directory)
            )
        ]


def _identity_reuse_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        registry_file = root / "docs/99.templates/registry.json"
        registry_file.parent.mkdir(parents=True)
        registry_file.write_text(
            json.dumps({"identity_controls": {"issued_high_water": {"SPEC": 5}}}),
            encoding="utf-8",
        )
        owner = root / "docs/03.specs/0005-existing/spec.md"
        owner.parent.mkdir(parents=True)
        owner.write_text(
            "---\nartifact_id: SPEC-0005\n---\n\n# Existing\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Contract Test",
                "-c",
                "user.email=contract@example.invalid",
                "commit",
                "-qm",
                "seed identity control",
            ],
            cwd=root,
            check=True,
        )
        registry = loaded_registry()
        registry = dataclasses.replace(
            registry,
            identity_controls=dataclasses.replace(
                registry.identity_controls,
                issued_high_water={"SPEC": 5},
            ),
        )
        candidate, diagnostics = contracts.parse_frontmatter(
            "---\nartifact_id: SPEC-0002\n---\n\n# Candidate\n",
            path="docs/03.specs/0002-candidate/spec.md",
        )
        if candidate is None or diagnostics:
            raise AssertionError(diagnostics)
        return [
            item.code
            for item in contracts.validate_issued_identity_history(
                registry, (candidate,), root=root
            )
        ]


CASES = {
    "README_POLICY_PROSE": Case(
        "codes", readme_break("This README defines the lifecycle rules.")
    ),
    "DOC_AMBIGUOUS_PROFILE_PATH": Case("codes", _ambiguous_document_codes),
    "DOC_NATIVE_AMBIGUOUS_PATH": Case("codes", _ambiguous_native_path_codes),
    "DOC_NATIVE_AMBIGUOUS_TEMPLATE": Case("codes", _ambiguous_native_template_codes),
    "REG_AMBIGUOUS_NATIVE_TARGET": Case("codes", _ambiguous_native_target_codes),
    "REG_MISSING_PROFILE_IDENTITY": Case("codes", resolution(STAGE_README, {})),
    "REG_UNKNOWN_PROFILE": Case(
        "codes", resolution(STAGE_README, {"type": "unregistered/profile"})
    ),
    "REG_PROFILE_PATH_MISMATCH": Case(
        "codes",
        resolution("docs/elsewhere/README.md", {"type": "common/readme"}),
    ),
    "REG_AMBIGUOUS_PROFILE": Case(
        "codes",
        lambda: [
            item.code
            for item in contracts.resolve_profile(
                with_cloned_profile("sdlc:readme-docs-stage"),
                path=STAGE_README,
                fields={"type": "common/readme"},
            )[1]
        ],
    ),
    "REG_MISSING_REGISTRY": Case("codes", _missing_registry_codes),
    "REG_READ_ERROR": Case("codes", _registry_read_error_codes),
    "CLI_USAGE_ERROR": Case("codes", _cli_usage_codes),
    "DOC_READ_ERROR": Case("codes", _document_read_error_codes),
    "DOC_IDENTITY_HISTORY_UNAVAILABLE": Case(
        "codes", _identity_history_unavailable_codes
    ),
    "DOC_IDENTITY_REUSED": Case("codes", _identity_reuse_codes),
}


class ResolutionDiagnosticEmissionTests(DiagnosticEmissionTestCase):
    def test_every_registered_case_emits_its_code(self) -> None:
        self.assertTrue(CASES)
        for code, case in sorted(CASES.items()):
            with self.subTest(code=code):
                self.assert_emits(code, case)


if __name__ == "__main__":
    unittest.main()
