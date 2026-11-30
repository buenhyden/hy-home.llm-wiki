#!/usr/bin/env python3
"""Verify Spec Package lifecycle identity, WIP limits, and closure rules."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from dataclasses import fields
import json
import tempfile
import unittest

from tests.template_contract.support.lifecycle_support import *  # noqa: F401,F403


class LifecycleIdentityTests(LifecycleContractTestsBase):
    def test_spec_package_lifecycle_is_exact(self) -> None:
        profile = self.profiles["sdlc:spec"]
        self.assertEqual(
            (
                "draft",
                "in-review",
                "approved",
                "cancelled",
                "superseded",
            ),
            profile.allowed_statuses,
        )
        self.assertEqual(
            {
                "draft": ("in-review", "approved", "cancelled"),
                "in-review": ("approved", "cancelled", "superseded"),
                "approved": ("in-review", "cancelled", "superseded"),
                "cancelled": (),
                "superseded": (),
            },
            profile.transitions,
        )

    def test_lifecycle_controls_only_own_wip_identity_and_limit(self) -> None:
        self.assertEqual(
            {"decision_profiles", "decision_statuses"},
            {
                item.name
                for item in fields(type(self.registry.lifecycle_controls.authority))
            },
        )
        self.assertEqual(
            {"profile_id", "wip_statuses", "identity", "limit"},
            {item.name for item in fields(type(next(iter(self.controls.values()))))},
        )
        self.assertEqual("spec", self.controls["sdlc:spec"].identity)
        self.assertEqual("spec", self.controls["sdlc:plan"].identity)
        self.assertEqual("owner", self.controls["sdlc:task"].identity)

    def test_retired_memory_registry_extension_is_rejected(self) -> None:
        payload = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        payload["memory_controls"] = {}
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".json",
            encoding="utf-8",
        ) as stream:
            json.dump(payload, stream)
            stream.flush()
            registry, diagnostics = contracts.load_registry_structure(Path(stream.name))

        self.assertIsNone(registry)
        self.assertIn("REG_UNKNOWN_FIELD", {item.code for item in diagnostics})

    def test_document_lifecycle_is_a_thin_current_facade(self) -> None:
        source = (ROOT / "scripts/lib/document_lifecycle.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("def validate_", source)
        self.assertTrue((ROOT / "scripts/lib/lifecycle_types.py").is_file())
        self.assertTrue((ROOT / "scripts/lib/lifecycle_snapshot.py").is_file())
        self.assertEqual(
            {
                "LifecycleDocument",
                "validate_incident_package_contracts",
                "validate_lifecycle_snapshot",
            },
            set(lifecycle.__all__),
        )

    def test_one_spec_and_plan_share_identity_without_cross_profile_conflict(
        self,
    ) -> None:
        specification = lifecycle_document(
            "docs/03.specs/0999-example/spec.md",
            "sdlc:spec",
            "approved",
            stable_identity="SPEC-0999",
        )
        plan = lifecycle_document(
            "docs/03.specs/0999-example/plan.md",
            "sdlc:plan",
            "in-progress",
            stable_identity="SPEC-0999",
            related_paths=(specification.path,),
        )

        self.assertEqual([], self.codes((specification, plan)))

    def test_duplicate_current_spec_identity_is_rejected_before_wip_count(self) -> None:
        first = lifecycle_document(
            "docs/03.specs/0999-example/spec.md",
            "sdlc:spec",
            "in-progress",
            stable_identity="SPEC-0999",
        )
        second = lifecycle_document(
            "docs/03.specs/0050-other/spec.md",
            "sdlc:spec",
            "approved",
            stable_identity="SPEC-0999",
        )

        codes = self.codes((first, second))
        self.assertIn("LIFECYCLE_SUPERSESSION_DUPLICATE_ID", codes)
        self.assertIn("LIFECYCLE_PACKAGE_INCOHERENT", codes)

    def test_current_spec_artifact_requires_one_spec_identity(self) -> None:
        plan = lifecycle_document(
            "docs/03.specs/0999-example/plan.md",
            "sdlc:plan",
            "approved",
        )

        self.assertIn("LIFECYCLE_AMBIGUOUS_SCOPE", self.codes((plan,)))

    def test_task_wip_limit_uses_normalized_owner(self) -> None:
        first = lifecycle_document(
            "docs/03.specs/0999-example/tasks/tsk-0998-first.md",
            "sdlc:task",
            "in-progress",
            owner="QA Inspector",
            stable_identity="SPEC-0999",
        )
        second = lifecycle_document(
            "docs/03.specs/0999-example/tasks/tsk-0999-second.md",
            "sdlc:task",
            "in-progress",
            owner="  qa   inspector ",
            stable_identity="SPEC-0999",
        )

        self.assertIn("LIFECYCLE_WIP_LIMIT", self.codes((first, second)))

    def test_architecture_wip_limit_resolves_through_one_requirement_scope(
        self,
    ) -> None:
        requirement = lifecycle_document(
            "docs/01.requirements/0001-scope.md",
            "sdlc:requirement",
            "draft",
            stable_identity="REQ-0001",
        )
        first = lifecycle_document(
            "docs/02.architecture/descriptions/0001-first.md",
            "sdlc:architecture-description",
            "draft",
            related_paths=(requirement.path,),
            stable_identity="AD-0001",
        )
        second = lifecycle_document(
            "docs/02.architecture/descriptions/0002-second.md",
            "sdlc:architecture-description",
            "draft",
            related_paths=(requirement.path,),
            stable_identity="AD-0002",
        )

        self.assertIn(
            "LIFECYCLE_WIP_LIMIT",
            self.codes((requirement, first, second)),
        )

    def test_completed_spec_has_no_age_or_sha_closure_rule(self) -> None:
        completed = lifecycle_document(
            "docs/03.specs/0048-completed/spec.md",
            "sdlc:spec",
            "completed",
            stable_identity="SPEC-0048",
        )
        plan = lifecycle_document(
            "docs/03.specs/0048-completed/plan.md",
            "sdlc:plan",
            "completed",
            stable_identity="SPEC-0048-PLAN-0001",
        )
        task = lifecycle_document(
            "docs/03.specs/0048-completed/tasks/tsk-0001-completed.md",
            "sdlc:task",
            "completed",
            stable_identity="SPEC-0048-TSK-0001",
        )

        self.assertEqual([], self.codes((completed, plan, task)))


if __name__ == "__main__":
    unittest.main()


class TaskWipControlTests(LifecycleContractTestsBase):
    """The Task WIP control counts work in progress, not work planned.

    The control counted `draft` toward a per-owner limit of one, which no Spec
    Package has ever been able to satisfy: every package in Stage 03 authors
    its Tasks together, two to six of them, under one owner. The control was
    therefore violated at the moment each package opened, ten times out of ten,
    and no validation member ever observed it.
    """

    def test_planned_tasks_do_not_count_as_work_in_progress(self) -> None:
        """A package may author its whole Task set without exceeding the limit."""
        drafts = tuple(
            lifecycle_document(
                f"docs/03.specs/0999-example/tasks/tsk-000{number}-planned.md",
                "sdlc:task",
                "draft",
                owner="Governance Architect",
                stable_identity="SPEC-0999",
            )
            for number in range(1, 7)
        )

        self.assertNotIn("LIFECYCLE_WIP_LIMIT", self.codes(drafts))

    def test_two_in_progress_tasks_under_one_owner_still_exceed_the_limit(self) -> None:
        """Narrowing the control must not retire the discipline it enforces."""
        first = lifecycle_document(
            "docs/03.specs/0999-example/tasks/tsk-0001-first.md",
            "sdlc:task",
            "in-progress",
            owner="Governance Architect",
            stable_identity="SPEC-0999",
        )
        second = lifecycle_document(
            "docs/03.specs/0999-example/tasks/tsk-0002-second.md",
            "sdlc:task",
            "in-progress",
            owner="Governance Architect",
            stable_identity="SPEC-0999",
        )

        self.assertIn("LIFECYCLE_WIP_LIMIT", self.codes((first, second)))

    def test_the_task_control_counts_only_work_in_progress(self) -> None:
        control = next(
            item
            for item in self.registry.lifecycle_controls.profiles
            if item.profile_id == "sdlc:task"
        )
        self.assertEqual(("in-progress", "blocked"), control.wip_statuses)
