#!/usr/bin/env python3
"""Prove the Frontmatter and document diagnostics still fire for a real break."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import re
from dataclasses import replace
from pathlib import Path
import subprocess
import tempfile
import unittest

from tests.template_contract.support.diagnostic_emission_support import (  # noqa: F401
    DIAGNOSTIC_PLAN_PATH,
    DIAGNOSTIC_TASK_PATH,
    governed_spec_document,
    loaded_registry,
    REGISTRY_PATH,
    ROOT,
    contracts,
    Case,
    DiagnosticEmissionTestCase,
    document,
    run_case,
)

SPEC = governed_spec_document()
# A current Guide: its profile declares ordered, substantive sections.
GUIDE = "docs/05.operations/guides/0001-workspace-onboarding.md"


def drop_closing_delimiter(text: str) -> str:
    """Remove the frontmatter's closing delimiter without touching the body.

    The seed used to name a heading from one package's Spec. Completion now
    relocates a package, so a seed tied to its prose breaks the first time that
    package is retained; this one is tied to the shape every governed document
    has.
    """

    first = text.index("---\n") + 4
    second = text.index("---\n", first)
    return text[:second] + text[second + 4 :]


STAGE_README = "docs/03.specs/README.md"


def edit(relative: str, *replacements: tuple[str, str]):
    """Return a document case that applies one textual break.

    A replacement that matches nothing would make the case a silent no-op, so
    the break asserts it applied. Editing the base document must fail loudly
    here rather than quietly stop exercising the check.
    """

    def build() -> tuple[str, str]:
        text = document(relative)
        for old, new in replacements:
            if old not in text:
                raise AssertionError(f"{relative} no longer contains {old!r}")
            text = text.replace(old, new, 1)
        return relative, text

    return build


def set_key(relative: str, key: str, value: str):
    """Return a case that rewrites one Frontmatter value, whatever it holds now.

    Naming the key rather than its current text keeps the break working when
    the base document's own status or version changes.
    """

    def build() -> tuple[str, str]:
        text = document(relative)
        pattern = re.compile(rf"(?m)^{re.escape(key)}:.*$")
        if pattern.search(text) is None:
            raise AssertionError(f"{relative} declares no {key!r} key")
        return relative, pattern.sub(f"{key}: {value}", text, count=1)

    return build


def drop_key(relative: str, key: str):
    """Return a case that removes one Frontmatter key."""

    def build() -> tuple[str, str]:
        text = document(relative)
        pattern = re.compile(rf"(?m)^{re.escape(key)}:.*\n")
        if pattern.search(text) is None:
            raise AssertionError(f"{relative} declares no {key!r} key")
        return relative, pattern.sub("", text, count=1)

    return build


def spec_profile(payload: dict) -> dict:
    return next(item for item in payload["profiles"] if item["id"] == "sdlc:spec")


def seeded(mutate, *replacements: tuple[str, str]):
    """Return a case that seeds the Registry before breaking the document."""

    def build(payload: dict) -> tuple[str, str]:
        mutate(payload)
        text = document(SPEC)
        for old, new in replacements:
            if old not in text:
                raise AssertionError(
                    f"seed {old!r} no longer occurs in {SPEC}; the case would "
                    "pass on the Registry mutation alone and prove nothing"
                )
            text = text.replace(old, new, 1)
        return SPEC, text

    return build


def _swapped_key_order() -> tuple[str, str]:
    """Swap the first two Frontmatter keys without naming their values."""

    lines = document(SPEC).splitlines(keepends=True)
    lines[1], lines[2] = lines[2], lines[1]
    return SPEC, "".join(lines)


def governed_skill_document() -> str:
    profile = next(
        item for item in loaded_registry().profiles if item.id == "governance:skill"
    )
    paths = sorted(
        {
            path
            for target in profile.targets
            for path in ROOT.glob(target)
            if path.is_file()
        }
    )
    if not paths:
        raise AssertionError("no registered native Skill source was found")
    return paths[0].relative_to(ROOT).as_posix()


SKILL = governed_skill_document()


FROZEN_SPEC = "docs/98.archive/completed/9998-diagnostic/spec.md"


def _commit_frozen_archive_fixture(root: Path) -> Path:
    subprocess.run(
        ["git", "init", "-q", "-b", "main"],
        cwd=root,
        check=True,
        text=True,
        capture_output=True,
    )
    registry = root / "docs/99.templates/registry.json"
    registry.parent.mkdir(parents=True)
    registry.write_text(REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    retained = root / FROZEN_SPEC
    retained.parent.mkdir(parents=True)
    retained.write_text("frozen diagnostic fixture\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "--", "docs/99.templates/registry.json", FROZEN_SPEC],
        cwd=root,
        check=True,
        text=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Diagnostic Contract",
            "-c",
            "user.email=diagnostic@example.invalid",
            "commit",
            "-qm",
            "freeze diagnostic fixture",
        ],
        cwd=root,
        check=True,
        text=True,
        capture_output=True,
    )
    return retained


def frozen_body_mutated_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        retained = _commit_frozen_archive_fixture(root)
        retained.write_text("mutated after freeze\n", encoding="utf-8")
        diagnostics = contracts.validate_frozen_archive_history(
            loaded_registry(), paths=(FROZEN_SPEC,), root=root
        )
    return [item.code for item in diagnostics]


def archive_unit_removed_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        retained = _commit_frozen_archive_fixture(root)
        retained.unlink()
        diagnostics = contracts.validate_frozen_archive_history(
            loaded_registry(), paths=(), root=root
        )
    return [item.code for item in diagnostics]


def archive_assessment_codes(row: str) -> list[str]:
    """Judge one Retention Assessments row against a committed retained package."""

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        _commit_frozen_archive_fixture(root)
        catalog = root / "docs/98.archive/README.md"
        catalog.write_text(
            "# Archive\n\n## Retention Assessments\n\n"
            "| Retained path | Assessment | Availability | "
            "Current owner or replacement | Decision | Reason | Assessed | Hold |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n" + row + "\n",
            encoding="utf-8",
        )
        diagnostics, _admitted = contracts.validate_archive_assessments(
            loaded_registry(), paths=(FROZEN_SPEC,), root=root
        )
    return [item.code for item in diagnostics]


def frozen_history_unavailable_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        diagnostics = contracts.validate_frozen_archive_history(
            loaded_registry(), paths=(FROZEN_SPEC,), root=Path(directory)
        )
    return [item.code for item in diagnostics]


ENVELOPE_SOURCE = "docs/03.specs/9998-diagnostic"
ENVELOPE_RETAINED = "docs/98.archive/completed/9998-diagnostic"


def _git_output(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments],
        cwd=root,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


def _commit_all(root: Path, message: str) -> None:
    _git_output(root, "add", "--all")
    _git_output(
        root,
        "-c",
        "user.name=Diagnostic Contract",
        "-c",
        "user.email=diagnostic@example.invalid",
        "commit",
        "-qm",
        message,
    )


def archive_envelope_codes(break_kind: str) -> list[str]:
    """Dispose one package with the named envelope break and return the codes."""

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        _git_output(root, "init", "-q", "-b", "main")
        spec = root / ENVELOPE_SOURCE / "spec.md"
        spec.parent.mkdir(parents=True)
        spec.write_text("diagnostic package\n", encoding="utf-8")
        if break_kind == "source-task":
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            registry.write_text(
                REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8"
            )
        _commit_all(root, "package")
        tree = _git_output(root, "rev-parse", f"HEAD:{ENVELOPE_SOURCE}")
        if break_kind == "source":
            spec.write_text("finalized diagnostic package\n", encoding="utf-8")
            _commit_all(root, "finalize before the move")
        catalog = root / "docs/98.archive/README.md"
        catalog.parent.mkdir(parents=True)
        catalog.write_text(
            "## Retention Envelopes\n\n"
            "| Retained path | Original path | Source object | Archived | "
            "Disposition | Replacement or current owner |\n"
            "| --- | --- | --- | --- | --- | --- |\n",
            encoding="utf-8",
        )
        if break_kind == "missing":
            _commit_all(root, "envelope section")
        retained = root / ENVELOPE_RETAINED
        retained.parent.mkdir(parents=True, exist_ok=True)
        (root / ENVELOPE_SOURCE).rename(retained)
        if break_kind == "not-identical":
            (retained / "spec.md").write_text(
                "edited during the move\n", encoding="utf-8"
            )
        original = (
            "docs/03.specs/9997-other/"
            if break_kind == "origin"
            else "docs/03.specs/9998-diagnostic/"
        )
        kind = "blob" if break_kind == "kind" else "tree"
        row = (
            f"| `completed/9998-diagnostic/` | `{original}` | Git {kind} `{tree}` | "
            "2026-09-15 | completed | none |\n"
        )
        rows = {
            "missing": "",
            "duplicate": row + row,
            "orphan": row
            + row.replace("`completed/9998-diagnostic/`", "`completed/9997-absent/`"),
        }.get(break_kind, row)
        with catalog.open("a", encoding="utf-8") as handle:
            handle.write(rows)
        diagnostics = contracts.validate_archive_envelopes(
            loaded_registry(), paths=(f"{ENVELOPE_RETAINED}/spec.md",), root=root
        )
    return [item.code for item in diagnostics]


def rejected_native_skill_profile() -> list[str]:
    profile = next(
        item for item in loaded_registry().profiles if item.id == "governance:skill"
    )
    # A forged typed object tests the parser's own boundary after the Registry
    # loader has already rejected this combination through its separate case.
    _, diagnostics = contracts.parse_profile_frontmatter(
        document(SKILL), path=SKILL, profile=replace(profile, id="governance:role")
    )
    return [item.code for item in diagnostics]


FRONTMATTER_CASES = {
    "FM_SKILL_DESCRIPTION": Case("document", set_key(SKILL, "description", '""')),
    "FM_SKILL_NAME": Case("document", set_key(SKILL, "name", '"wrong--name"')),
    "FM_SKILL_STRING": Case("document", set_key(SKILL, "  title", "false")),
    "FM_SKILL_METADATA": Case(
        "document", edit(SKILL, ("  title:", "  unknown.title:"))
    ),
    "FM_SKILL_ENVELOPE": Case(
        "document", edit(SKILL, ("metadata:\n", 'allowed-tools: "Bash"\nmetadata:\n'))
    ),
    "FM_SKILL_PROFILE": Case("codes", rejected_native_skill_profile),
    "FM_MISSING_OPENING_DELIMITER": Case(
        "document", lambda: (SPEC, "# Title\n\n## Purpose\n\nText.\n")
    ),
    "FM_MISSING_CLOSING_DELIMITER": Case(
        "document", lambda: (SPEC, drop_closing_delimiter(document(SPEC)))
    ),
    "FM_FRONTMATTER_NOT_FIRST_LINE": Case(
        "document", lambda: (SPEC, "\n" + document(SPEC))
    ),
    "FM_DUPLICATE_KEY": Case(
        "document", edit(SPEC, ('layer: "specs"\n', 'layer: "specs"\nlayer: "specs"\n'))
    ),
    "FM_EMPTY_KEY": Case("document", edit(SPEC, ('layer: "specs"\n', ': "specs"\n'))),
    "FM_INVALID_KEY": Case(
        "document", edit(SPEC, ('layer: "specs"\n', 'la yer: "specs"\n'))
    ),
    "FM_INVALID_ENTRY": Case("document", edit(SPEC, ('layer: "specs"\n', "layer\n"))),
    "FM_UNSUPPORTED_SEQUENCE": Case(
        "document", edit(SPEC, ('layer: "specs"\n', "layer:\n  - specs\n"))
    ),
    "FM_UNSUPPORTED_NESTED_MAP": Case(
        "document", edit(SPEC, ('layer: "specs"\n', "layer:\n  inner: specs\n"))
    ),
    "FM_UNSUPPORTED_COMMENT": Case(
        "document", edit(SPEC, ('layer: "specs"\n', '# note\nlayer: "specs"\n'))
    ),
    "FM_UNSUPPORTED_ANCHOR": Case(
        "document", edit(SPEC, ('layer: "specs"', "layer: &anchor specs"))
    ),
    "FM_UNSUPPORTED_ALIAS": Case(
        "document", edit(SPEC, ('layer: "specs"', "layer: *alias"))
    ),
    "FM_UNSUPPORTED_TAG": Case(
        "document", edit(SPEC, ('layer: "specs"', "layer: !!str specs"))
    ),
    "FM_UNSUPPORTED_MERGE_KEY": Case(
        "document", edit(SPEC, ('layer: "specs"\n', '<<: *base\nlayer: "specs"\n'))
    ),
    "FM_UNSUPPORTED_BLOCK_SCALAR": Case(
        "document", edit(SPEC, ('layer: "specs"', "layer: |"))
    ),
    "FM_UNSUPPORTED_BOM": Case("document", lambda: (SPEC, "﻿" + document(SPEC))),
    "FM_INVALID_QUOTED_SCALAR": Case("document", set_key(SPEC, "version", '"0.1.0')),
    "FM_INVALID_TYPED_FIELD": Case(
        "document",
        edit(
            DIAGNOSTIC_PLAN_PATH,
            ('parent_ids: ["SPEC-9998"]', 'parent_ids: ["SPEC-9998", "SPEC-9998"]'),
        ),
    ),
    "FM_EMPTY_VALUE": Case("document", edit(SPEC, ('layer: "specs"', "layer: "))),
}

DOCUMENT_CASES = {
    "DOC_INVALID_OFFSET_DATETIME": Case(
        "document",
        lambda: (
            "docs/05.operations/incidents/2026/inc-0001-seeded/incident.md",
            '---\ntitle: "Seeded Incident"\nversion: "1.0.0"\n'
            'type: "operation/incident"\nstatus: "resolved"\n'
            'owner: "QA Inspector"\nupdated: "2026-09-28"\n'
            'layer: "operations"\nartifact_id: "inc-2026-0001"\n'
            'component: "incident"\nresolved_at: "2026-09-28T12:00:00"\n'
            'resolution_evidence: "Recovered service."\n---\n\n# Seeded Incident\n',
        ),
    ),
    "DOC_INVALID_STABLE_TASK_ID": Case(
        "document",
        set_key(
            "docs/98.archive/completed/0137-archive-lifecycle-standardization/tasks/tsk-0001-archive-lifecycle-standardization.md",
            "initial_authorization",
            '"SPEC-0137-TSK-invalid"',
        ),
    ),
    "DOC_FROZEN_BODY_MUTATED": Case("codes", frozen_body_mutated_codes),
    "DOC_FROZEN_HISTORY_UNAVAILABLE": Case("codes", frozen_history_unavailable_codes),
    "DOC_ARCHIVE_UNIT_REMOVED": Case("codes", archive_unit_removed_codes),
    "DOC_ARCHIVE_REMOVAL_BLOCKED": Case(
        "codes",
        lambda: archive_assessment_codes(
            "| `completed/9998-diagnostic/` | withdrawn | purged | none "
            "| ADR-0999 | Fixture | 2026-09-17 | none |\n"
        ),
    ),
    "DOC_ARCHIVE_ASSESSMENT_INVALID": Case(
        "codes",
        lambda: archive_assessment_codes("| `completed/9998-diagnostic/` | usable |\n"),
    ),
    "DOC_ARCHIVE_ENVELOPE_MISSING": Case(
        "codes", lambda: archive_envelope_codes("missing")
    ),
    "DOC_ARCHIVE_ENVELOPE_DUPLICATE": Case(
        "codes", lambda: archive_envelope_codes("duplicate")
    ),
    "DOC_ARCHIVE_ENVELOPE_ORPHAN": Case(
        "codes", lambda: archive_envelope_codes("orphan")
    ),
    "DOC_ARCHIVE_ENVELOPE_ORIGIN": Case(
        "codes", lambda: archive_envelope_codes("origin")
    ),
    "DOC_ARCHIVE_ENVELOPE_KIND": Case("codes", lambda: archive_envelope_codes("kind")),
    "DOC_ARCHIVE_ENVELOPE_SOURCE": Case(
        "codes", lambda: archive_envelope_codes("source")
    ),
    "DOC_ARCHIVE_MOVE_NOT_IDENTICAL": Case(
        "codes", lambda: archive_envelope_codes("not-identical")
    ),
    "DOC_ARCHIVE_SOURCE_TASK_UNAVAILABLE": Case(
        "codes", lambda: archive_envelope_codes("source-task")
    ),
    "DOC_MISSING_KEY": Case("document", drop_key(SPEC, "owner")),
    "DOC_FORBIDDEN_KEY": Case(
        "document",
        edit(SPEC, ('layer: "specs"\n', 'layer: "specs"\nprofile: "spec-package"\n')),
    ),
    "DOC_UNKNOWN_KEY": Case(
        "document",
        edit(SPEC, ('layer: "specs"\n', 'layer: "specs"\nunregistered: "value"\n')),
    ),
    "DOC_INVALID_KEY_ORDER": Case("document", _swapped_key_order),
    "DOC_INVALID_LAYER": Case(
        "document", edit(SPEC, ('layer: "specs"', 'layer: "unregistered"'))
    ),
    "DOC_INVALID_STATUS": Case("document", set_key(SPEC, "status", '"unregistered"')),
    "DOC_INVALID_VERSION": Case("document", set_key(SPEC, "version", '"one"')),
    "DOC_UNQUOTED_VERSION": Case("document", set_key(SPEC, "version", "0.1.0")),
    "DOC_INVALID_DATE": Case("document", set_key(SPEC, "updated", '"2026-13-45"')),
    "DOC_UNQUOTED_DATE": Case("document", set_key(SPEC, "updated", "2026-09-02")),
    "DOC_INVALID_BOOLEAN": Case(
        "document_with_registry",
        seeded(
            lambda payload: spec_profile(payload)["scalar_formats"].update(
                {"owner": "boolean"}
            ),
            ('owner: "Governance Architect"', 'owner: "true"'),
        ),
    ),
    "DOC_TASK_EFFECTIVE_UNAVAILABLE": Case(
        "document",
        drop_key(DIAGNOSTIC_TASK_PATH, "status"),
    ),
    "DOC_SECTION_ORDER": Case(
        "document",
        edit(
            GUIDE,
            ("## Overview\n", "## @@\n"),
            ("## Audience and Goal\n", "## Overview\n"),
            ("## @@\n", "## Audience and Goal\n"),
        ),
    ),
    "DOC_NONSUBSTANTIVE_SECTION": Case(
        "document",
        lambda: (
            GUIDE,
            re.sub(
                r"(## Overview\n).*?(?=\n## Audience and Goal)",
                r"\1\n- [ ]\n",
                document(GUIDE),
                flags=re.S,
            ),
        ),
    ),
    "DOC_MISSING_SECTION": Case(
        "document", edit(SPEC, ("## Verification\n", "## Removed\n"))
    ),
    "DOC_UNKNOWN_SECTION": Case(
        "document", lambda: (SPEC, document(SPEC) + "\n## Unregistered\n\nText.\n")
    ),
    "DOC_DUPLICATE_SECTION": Case(
        "document", lambda: (SPEC, document(SPEC) + "\n## Purpose\n\nRepeated.\n")
    ),
    "DOC_EMPTY_SECTION": Case(
        "document", edit(SPEC, ("## Purpose\n\n", "## Purpose\n\n## Scope\n\n"))
    ),
    "DOC_UNSAFE_PATH": Case("document", lambda: ("../outside.md", document(SPEC))),
    "DOC_IDENTITY_MISMATCH": Case(
        "document", set_key(SPEC, "artifact_id", '"SPEC-9999"')
    ),
    "DOC_PLACEHOLDER": Case(
        "document",
        lambda: (
            SPEC,
            re.sub(r"^# ", "# {{OWNER}} ", document(SPEC), count=1, flags=re.M),
        ),
    ),
    "DOC_AUTHORING_COMMENT": Case(
        "document",
        edit(SPEC, ("## Purpose\n", "## Purpose\n\n<!-- authoring note -->\n")),
    ),
    "DOC_README_DOCUMENTS_TABLE": Case(
        "document",
        edit(STAGE_README, ("| Path | Purpose |\n", "")),
    ),
    "DOC_EMPTY_VALUE": Case(
        "document_with_registry",
        seeded(
            lambda payload: spec_profile(payload)["scalar_formats"].update(
                {"owner": "non-empty"}
            ),
            ('owner: "Governance Architect"', 'owner: "   "'),
        ),
    ),
    "DOC_UNQUOTED_STRING": Case(
        "document_with_registry",
        seeded(
            lambda payload: spec_profile(payload)["scalar_formats"].update(
                {"owner": "quoted-string"}
            ),
            ('owner: "Governance Architect"', "owner: Governance Architect"),
        ),
    ),
    "DOC_NONCANONICAL_SCALAR_QUOTE": Case(
        "document", set_key(SPEC, "owner", "Governance Architect")
    ),
    "DOC_FORBIDDEN_SECTION": Case(
        "document_with_registry",
        seeded(
            lambda payload: spec_profile(payload).update(
                {
                    "forbidden_sections": ["Purpose"],
                    "required_sections": [
                        section
                        for section in spec_profile(payload)["required_sections"]
                        if section != "Purpose"
                    ],
                }
            )
        ),
    ),
}

CASES = {**FRONTMATTER_CASES, **DOCUMENT_CASES}


class DocumentDiagnosticEmissionTests(DiagnosticEmissionTestCase):
    def test_effective_task_status_seed_changes_a_valid_task(self) -> None:
        path = DIAGNOSTIC_TASK_PATH
        baseline = [
            item.code
            for item in contracts.validate_document(
                loaded_registry(), path=path, text=document(path)
            )
        ]
        self.assertNotIn("DOC_TASK_EFFECTIVE_UNAVAILABLE", baseline)
        self.assertIn(
            "DOC_TASK_EFFECTIVE_UNAVAILABLE",
            run_case(DOCUMENT_CASES["DOC_TASK_EFFECTIVE_UNAVAILABLE"]),
        )

    def test_every_registered_case_emits_its_code(self) -> None:
        self.assertTrue(CASES)
        for code, case in sorted(CASES.items()):
            with self.subTest(code=code):
                self.assert_emits(code, case)


if __name__ == "__main__":
    unittest.main()
