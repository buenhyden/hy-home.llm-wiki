#!/usr/bin/env python3
"""Prove the lifecycle diagnostics still fire for a real break."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest
import subprocess
import tempfile
from datetime import date
from pathlib import Path

from scripts.lib import document_contracts

from tests.template_contract.support.diagnostic_emission_support import (  # noqa: F401
    ROOT,
    Case,
    DiagnosticEmissionTestCase,
    lifecycle,
    loaded_registry,
)

INCIDENT_ROOT = "docs/05.operations/incidents/2026/inc-0001-outage/"


def lifecycle_document(path: str, profile_id: str, status: str, **fields):
    return lifecycle.LifecycleDocument(
        path=path,
        profile_id=profile_id,
        status=status,
        owner=fields.get("owner", "delivery-lead"),
        last_updated=date(2026, 8, 31),
        related_paths=fields.get("related_paths", ()),
        h2_sections=(),
        stable_identity=fields.get("stable_identity"),
        relationship_values=fields.get("relationship_values", ()),
        component=fields.get("component"),
        conditional_values=fields.get("conditional_values", ()),
        body=fields.get("body", ""),
    )


def snapshot(documents, *, root=None):
    def run() -> list[str]:
        return [
            item.code
            for item in lifecycle.validate_lifecycle_snapshot(
                loaded_registry(), tuple(documents), as_of=date(2026, 9, 2), root=root
            )
        ]

    return run


def adr(number: str, status: str, **fields):
    return lifecycle_document(
        f"docs/02.architecture/decisions/{number}-seeded.md",
        "sdlc:architecture-decision",
        status,
        stable_identity=f"ADR-{number}",
        **fields,
    )


def incident(
    component: str,
    *,
    path: str | None = None,
    identity: str = "inc-2026-0001",
    **fields,
):
    return lifecycle_document(
        path or f"{INCIDENT_ROOT}{component}.md",
        f"operation:{component}",
        "resolved" if component == "incident" else "published",
        stable_identity=identity,
        component=component,
        **fields,
    )


def package_member(name: str, profile_id: str, status: str, identity: str):
    return lifecycle_document(
        f"docs/03.specs/9998-diagnostic/{name}",
        profile_id,
        status,
        stable_identity=identity,
    )


def issued_task_missing_codes() -> list[str]:
    """Commit one issued Task, then omit it from the current package snapshot."""

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        package = _seed_package(root)
        task = package / "tasks/tsk-0001-seeded.md"
        task.write_text(_task_header("0001"), encoding="utf-8")
        subprocess.run(["git", "add", "--all"], cwd=root, check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "-c",
                "core.hooksPath=/dev/null",
                "commit",
                "-qm",
                "issue Task",
            ],
            cwd=root,
            check=True,
        )
        task.unlink()
        (package / "tasks/tsk-0002-current.md").write_text(
            _task_header("0002"), encoding="utf-8"
        )
        return snapshot(
            [package_member("spec.md", "sdlc:spec", "in-progress", "SPEC-9998")],
            root=root,
        )()


def task_history_unavailable_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        _seed_package(root)
        return snapshot(
            [package_member("spec.md", "sdlc:spec", "in-progress", "SPEC-9998")],
            root=root,
        )()


def _task_header(number: str) -> str:
    return (
        '---\ntype: "sdlc/task"\n'
        f'artifact_id: "SPEC-9998-TSK-{number}"\n'
        'parent_ids: ["SPEC-9998-PLAN-0001"]\n---\n'
    )


def _seed_package(root: Path) -> Path:
    package = root / "docs/03.specs/9998-diagnostic"
    (package / "tasks").mkdir(parents=True)
    (package / "spec.md").write_text(
        '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-9998"\n---\n',
        encoding="utf-8",
    )
    (package / "plan.md").write_text(
        '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-9998-PLAN-0001"\n'
        'parent_ids: ["SPEC-9998"]\n---\n',
        encoding="utf-8",
    )
    (package / "tasks/tsk-0001-seeded.md").write_text(
        _task_header("0001"), encoding="utf-8"
    )
    return package


def issued_task_invalid_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        package = _seed_package(root)
        (package / "tasks/tsk-0001-seeded.md").write_text(
            _task_header("0002"), encoding="utf-8"
        )
        return snapshot(
            [package_member("spec.md", "sdlc:spec", "in-progress", "SPEC-9998")],
            root=root,
        )()


def cancellation_unresolved_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        package = _seed_package(root)
        task = package / "tasks/tsk-0001-seeded.md"
        text = (
            _task_header("0001").replace("---\n", '---\nstatus: "cancelled"\n', 1)
            + "\n## Acceptance Criteria\n\n- AC-01: Preserve the outcome.\n"
        )
        parsed, diagnostics = document_contracts.parse_frontmatter(
            text, path=task.relative_to(root).as_posix()
        )
        assert parsed is not None and not diagnostics
        assert parsed.fields["status"].value == "cancelled"
        task.write_text(text, encoding="utf-8")
        return snapshot(
            [
                lifecycle_document(
                    task.relative_to(root).as_posix(),
                    "sdlc:task",
                    "cancelled",
                    stable_identity="SPEC-9998-TSK-0001",
                )
            ],
            root=root,
        )()


def package_index_mismatch_codes() -> list[str]:
    with tempfile.TemporaryDirectory() as directory:
        return snapshot(
            [package_member("spec.md", "sdlc:spec", "in-progress", "SPEC-9998")],
            root=Path(directory),
        )()


LIFECYCLE_CASES = {
    "LIFECYCLE_CONDITIONAL_EVIDENCE_MISSING": Case(
        "codes",
        snapshot(
            [
                incident(
                    "incident",
                    conditional_values=(("resolved_at", "2026-09-02T12:00:00+09:00"),),
                )
            ]
        ),
    ),
    "LIFECYCLE_ISSUED_TASK_MISSING": Case("codes", issued_task_missing_codes),
    "LIFECYCLE_ISSUED_TASK_INVALID": Case("codes", issued_task_invalid_codes),
    "LIFECYCLE_PACKAGE_INCOHERENT": Case(
        "codes",
        snapshot([package_member("spec.md", "sdlc:spec", "completed", "SPEC-9998")]),
    ),
    "LIFECYCLE_PACKAGE_INDEX_MISMATCH": Case("codes", package_index_mismatch_codes),
    "LIFECYCLE_POSTMORTEM_ACTION_MISSING": Case(
        "codes",
        snapshot(
            [
                incident("incident"),
                incident(
                    "postmortem",
                    body=(
                        "## Postmortem Summary\n\nService recovered.\n\n"
                        "## Root Cause and Contributing Factors\n\n"
                        "A stale route blocked traffic.\n\n"
                        "## Learning and Corrective Actions\n\n"
                        "| Action | Owner | Due | Tracking ID | Verification |\n"
                        "| --- | --- | --- | --- | --- |\n"
                        # A tracking cell that is neither a link nor a Task ID.
                        "| Fix route | ops-manager | 2026-09-30 | OPS-42 | "
                        "Check route |\n"
                    ),
                ),
            ]
        ),
    ),
    "LIFECYCLE_POSTMORTEM_ANALYSIS_MISSING": Case(
        "codes",
        snapshot(
            [
                incident(
                    "postmortem",
                    body=(
                        "## Postmortem Summary\n\nTODO\n\n"
                        "## Root Cause and Contributing Factors\n\n"
                        "A stale route blocked traffic.\n\n"
                        "## Learning and Corrective Actions\n\n"
                        "| Action | Owner | Due | Tracking ID | Verification |\n"
                        "| --- | --- | --- | --- | --- |\n"
                        "| Fix route | ops-manager | 2026-09-30 | [OPS-42]"
                        "(https://example.invalid/42) | "
                        "Check route |\n"
                    ),
                )
            ]
        ),
    ),
    "LIFECYCLE_RESOLUTION_TIME_INVALID": Case(
        "codes",
        snapshot(
            [
                incident(
                    "incident",
                    conditional_values=(
                        ("resolved_at", "2026-02-30T12:00:00+09:00"),
                        ("resolution_evidence", "Service recovered."),
                    ),
                )
            ]
        ),
    ),
    "LIFECYCLE_SUPERSESSION_NO_CURRENT_OWNER": Case(
        "codes",
        snapshot(
            [
                adr(
                    "0001",
                    "superseded",
                    relationship_values=(("superseded_by", "ADR-0002"),),
                ),
                adr(
                    "0002", "retired", relationship_values=(("supersedes", "ADR-0001"),)
                ),
            ]
        ),
    ),
    "LIFECYCLE_TASK_CANCELLATION_UNRESOLVED": Case(
        "codes",
        cancellation_unresolved_codes,
    ),
    "LIFECYCLE_TASK_HISTORY_UNAVAILABLE": Case("codes", task_history_unavailable_codes),
    "LIFECYCLE_WIP_LIMIT": Case(
        "codes",
        snapshot(
            [
                lifecycle_document(
                    "docs/03.specs/0099-seeded/spec.md",
                    "sdlc:spec",
                    "in-progress",
                    stable_identity="SPEC-0099",
                ),
                lifecycle_document(
                    "docs/03.specs/0099-seeded/plan.md",
                    "sdlc:plan",
                    "in-progress",
                    stable_identity="SPEC-0099-PLAN-0001",
                ),
                lifecycle_document(
                    "docs/03.specs/0099-seeded/tasks/tsk-0001-seeded.md",
                    "sdlc:task",
                    "in-progress",
                    stable_identity="SPEC-0099-TSK-0001",
                    owner="same-owner",
                ),
                lifecycle_document(
                    "docs/03.specs/0099-seeded/tasks/tsk-0002-seeded.md",
                    "sdlc:task",
                    "in-progress",
                    stable_identity="SPEC-0099-TSK-0002",
                    owner="same-owner",
                ),
            ]
        ),
    ),
    "LIFECYCLE_AMBIGUOUS_SCOPE": Case(
        "codes",
        snapshot(
            [
                lifecycle_document(
                    "docs/02.architecture/descriptions/0099-seeded.md",
                    "sdlc:architecture-description",
                    "draft",
                )
            ]
        ),
    ),
    "LIFECYCLE_SUPERSESSION_SELF_REFERENCE": Case(
        "codes",
        snapshot(
            [
                adr(
                    "0001",
                    "superseded",
                    relationship_values=(("superseded_by", "ADR-0001"),),
                )
            ]
        ),
    ),
    "LIFECYCLE_SUPERSESSION_TARGET_MISSING": Case(
        "codes",
        snapshot(
            [
                adr(
                    "0001",
                    "superseded",
                    relationship_values=(("superseded_by", "ADR-9999"),),
                )
            ]
        ),
    ),
    "LIFECYCLE_SUPERSESSION_MISSING_REPLACEMENT": Case(
        "codes", snapshot([adr("0001", "superseded")])
    ),
    "LIFECYCLE_SUPERSESSION_ONE_SIDED": Case(
        "codes",
        snapshot(
            [
                adr(
                    "0001",
                    "superseded",
                    relationship_values=(("superseded_by", "ADR-0002"),),
                ),
                adr("0002", "accepted"),
            ]
        ),
    ),
    "LIFECYCLE_SUPERSESSION_CYCLE": Case(
        "codes",
        snapshot(
            [
                adr(
                    "0001",
                    "superseded",
                    relationship_values=(("superseded_by", "ADR-0002"),),
                ),
                adr(
                    "0002",
                    "superseded",
                    relationship_values=(("superseded_by", "ADR-0001"),),
                ),
            ]
        ),
    ),
    "LIFECYCLE_SUPERSESSION_DUPLICATE_ID": Case(
        "codes",
        snapshot(
            [
                adr("0001", "accepted"),
                lifecycle_document(
                    "docs/02.architecture/decisions/0002-seeded.md",
                    "sdlc:architecture-decision",
                    "accepted",
                    stable_identity="ADR-0001",
                ),
            ]
        ),
    ),
    "LIFECYCLE_SUPERSESSION_INVALID_REPLACEMENT_STATUS": Case(
        "codes",
        snapshot(
            [
                adr(
                    "0001",
                    "accepted",
                    relationship_values=(("superseded_by", "ADR-0002"),),
                ),
                adr(
                    "0002",
                    "accepted",
                    relationship_values=(("supersedes", "ADR-0001"),),
                ),
            ]
        ),
    ),
    # A Postmortem without its Incident is incomplete; an Incident alone is valid.
    "LIFECYCLE_INCIDENT_PACKAGE_INCOMPLETE": Case(
        "codes", snapshot([incident("postmortem")])
    ),
    # A published Postmortem beside an Incident with no closure evidence.
    "LIFECYCLE_INCIDENT_POSTMORTEM_PREMATURE": Case(
        "codes", snapshot([incident("incident"), incident("postmortem")])
    ),
    "LIFECYCLE_INCIDENT_COMPONENT_DUPLICATE": Case(
        "codes",
        snapshot(
            [
                incident("incident"),
                incident("incident", path=f"{INCIDENT_ROOT}incident-copy.md"),
            ]
        ),
    ),
    "LIFECYCLE_INCIDENT_COMPONENT_MISMATCH": Case(
        "codes",
        snapshot(
            [
                incident("incident"),
                lifecycle_document(
                    f"{INCIDENT_ROOT}postmortem.md",
                    "operation:postmortem",
                    "published",
                    stable_identity="inc-2026-0001",
                    component="incident",
                ),
            ]
        ),
    ),
    "LIFECYCLE_INCIDENT_PACKAGE_PATH_MISMATCH": Case(
        "codes",
        snapshot(
            [
                lifecycle_document(
                    "docs/05.operations/incidents/2026/inc-0002-other/incident.md",
                    "operation:incident",
                    "resolved",
                    stable_identity="inc-2026-0001",
                    component="incident",
                )
            ]
        ),
    ),
    "LIFECYCLE_INCIDENT_PACKAGE_SPLIT": Case(
        "codes",
        snapshot(
            [
                incident("incident"),
                lifecycle_document(
                    "docs/05.operations/incidents/2026/inc-0001-second/incident.md",
                    "operation:incident",
                    "resolved",
                    stable_identity="inc-2026-0001",
                    component="incident",
                ),
            ]
        ),
    ),
}

CASES = dict(LIFECYCLE_CASES)


class LifecycleDiagnosticEmissionTests(DiagnosticEmissionTestCase):
    def test_every_registered_case_emits_its_code(self) -> None:
        self.assertTrue(CASES)
        for code, case in sorted(CASES.items()):
            with self.subTest(code=code):
                self.assert_emits(code, case)


if __name__ == "__main__":
    unittest.main()
