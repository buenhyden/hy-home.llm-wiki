#!/usr/bin/env python3
"""Stage 05 incident-component and retired-release contract coverage."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
import json
from pathlib import Path, PurePosixPath
import re
import tempfile
import unittest

import sys

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib import document_lifecycle  # noqa: E402
from scripts.lib.document_contracts import (  # noqa: E402
    load_registry,
    load_registry_structure,
    resolve_profile,
    validate_document,
)
from scripts.lib.document_identity import resolve_document_identity  # noqa: E402


REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"
INCIDENT_DIRECTORY = "docs/05.operations/incidents/2026/inc-0001-outage"


def incident_fields(component: str, *, status: str) -> dict[str, str]:
    return {
        "type": f"operation/{component}",
        "artifact_id": "inc-2026-0001" + ("-PM" if component == "postmortem" else ""),
        "component": component,
        "status": status,
    }


def lifecycle_component(
    component: str,
    *,
    package: str = INCIDENT_DIRECTORY,
    profile: str | None = None,
    identity: str = "inc-2026-0001",
    status: str | None = None,
) -> document_lifecycle.LifecycleDocument:
    default_status = "resolved" if component == "incident" else "published"
    closure = (
        ("resolved_at", "2026-08-23T12:30:00+09:00"),
        ("resolution_evidence", "Service health checks passed."),
    )
    # Only a resolved Incident, or one reopened after resolving, carries closure.
    conditional_values = (
        closure
        if component == "incident" and (status or default_status) == "resolved"
        else ()
    )
    body = (
        "## Postmortem Summary\n\nThe service recovered after the routing fault was isolated.\n\n"
        "## Root Cause and Contributing Factors\n\nA stale route sent traffic to an unavailable node.\n\n"
        "## Learning and Corrective Actions\n\n"
        "| Action | Owner | Due | Tracking ID | Verification |\n"
        "| --- | --- | --- | --- | --- |\n"
        "| Audit route changes | ops-manager | 2026-09-01 | [OPS-42](https://example.com/issues/42) | Review a sampled change |\n"
        if component == "postmortem"
        else ""
    )
    return document_lifecycle.LifecycleDocument(
        path=f"{package}/{component}.md",
        profile_id=f"operation:{profile or component}",
        status=status or default_status,
        owner="ops-manager",
        last_updated=date(2026, 8, 23),
        related_paths=(),
        h2_sections=(),
        stable_identity=identity,
        component=component,
        conditional_values=conditional_values,
        body=body,
    )


def postmortem_text(*, status: str) -> str:
    return f"""---
title: "Postmortem"
version: "0.1.0"
type: "operation/postmortem"
status: "{status}"
owner: "ops-manager"
updated: "2026-08-23"
layer: "operations"
artifact_id: "inc-2026-0001-PM"
component: "postmortem"
---

# Postmortem

## Postmortem Summary

Summary.

## Root Cause and Contributing Factors

Root cause.

## Learning and Corrective Actions

Actions.

## Related Documents

None.
"""


class OperationsContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        if cls.registry is None or diagnostics:
            raise AssertionError(diagnostics)

    def test_protected_branch_recovery_uses_revert_commits_and_reviewed_prs(
        self,
    ) -> None:
        runbooks = ROOT / "docs/05.operations/runbooks"
        rollback = (runbooks / "0003-rollback-procedure.md").read_text(encoding="utf-8")
        release = (runbooks / "0002-release-procedure.md").read_text(encoding="utf-8")

        self.assertIn("git revert <sha>", rollback)
        self.assertIn("git push origin <review-branch>", rollback)
        self.assertIn("open a reviewed PR", rollback)
        self.assertNotIn("git push origin <branch>", rollback)
        self.assertNotIn("Offending commit is no longer present", rollback)
        self.assertIn("reviewed fix PR targeting `main`", release)

    def test_rollback_runbook_explains_revert_history_and_merge_mainline(
        self,
    ) -> None:
        rollback = (
            ROOT / "docs/05.operations/runbooks/0003-rollback-procedure.md"
        ).read_text(encoding="utf-8")

        # The runbook's prose is Korean-first, so the contract is held by the
        # commands and by the terms each explanation must use, not by wording.
        self.assertIn("git revert -m 1 <merge_commit_sha>", rollback)
        prose = re.sub(r"```.*?```", "", rollback, flags=re.S)
        paragraphs = re.split(r"\n\s*\n", prose)
        merge = [p for p in paragraphs if "`-m 1`" in p]
        self.assertTrue(merge, "the merge revert must be explained outside the code")
        self.assertTrue(any("mainline" in p and "branch pointer" in p for p in merge))
        revert = [p for p in paragraphs if p.startswith("`git revert`")]
        self.assertTrue(revert, "the revert history must be explained outside the code")
        self.assertTrue(any("inverse/revert" in p for p in revert))

    def test_incident_components_share_one_package(self) -> None:
        """Components belong to one package even when one qualifies its own key.

        A Postmortem qualifies its owner key with `-PM`, so the two components
        no longer carry the same literal value. What they still share is the
        package, which the lifecycle snapshot resolves by normalising that one
        qualifier.
        """
        identities = []
        for component, status in (("incident", "open"), ("postmortem", "draft")):
            path = f"{INCIDENT_DIRECTORY}/{component}.md"
            profile, diagnostics = resolve_profile(
                self.registry,
                path=path,
                fields=incident_fields(component, status=status),
            )
            self.assertEqual([], diagnostics)
            self.assertIsNotNone(profile)
            identity, identity_diagnostics = resolve_document_identity(
                self.registry,
                path=path,
                fields=incident_fields(component, status=status),
            )
            self.assertEqual((), identity_diagnostics)
            self.assertIsNotNone(identity)
            identities.append(identity)

        self.assertEqual(
            {"inc-2026-0001"},
            {identity.owner_value.removesuffix("-PM") for identity in identities},
        )
        self.assertEqual(
            {"inc-2026-0001", "inc-2026-0001-PM"},
            {identity.owner_value for identity in identities},
        )
        self.assertEqual(
            {"incident", "postmortem"}, {identity.component for identity in identities}
        )

    def test_open_incident_package_needs_only_the_incident(self) -> None:
        """The runbook opens `incident.md` first; the postmortem follows later."""
        for status in ("open", "investigating", "mitigated"):
            with self.subTest(status=status):
                diagnostics = document_lifecycle.validate_lifecycle_snapshot(
                    self.registry,
                    (lifecycle_component("incident", status=status),),
                    as_of=date(2026, 8, 23),
                )
                self.assertEqual([], [item.code for item in diagnostics])

    def test_resolved_incident_can_close_without_a_postmortem(self) -> None:
        diagnostics = document_lifecycle.validate_lifecycle_snapshot(
            self.registry,
            (lifecycle_component("incident", status="resolved"),),
            as_of=date(2026, 8, 23),
        )
        self.assertEqual([], [item.code for item in diagnostics])

    def test_resolved_incident_requires_real_offset_time_and_closure_evidence(
        self,
    ) -> None:
        valid = lifecycle_component("incident", status="resolved")
        for stamp, expected in (
            ("2026-08-23T12:30:00+09:00", set()),
            ("2026-08-23T12:30:00", {"LIFECYCLE_RESOLUTION_TIME_INVALID"}),
            ("2026-02-30T12:30:00+09:00", {"LIFECYCLE_RESOLUTION_TIME_INVALID"}),
        ):
            with self.subTest(stamp=stamp):
                changed = replace(
                    valid,
                    conditional_values=(
                        ("resolved_at", stamp),
                        ("resolution_evidence", "Service health checks passed."),
                    ),
                )
                codes = {
                    item.code
                    for item in document_lifecycle.validate_lifecycle_snapshot(
                        self.registry, (changed,), as_of=date(2026, 8, 23)
                    )
                }
                self.assertEqual(expected, codes)
        missing = replace(
            valid, conditional_values=(("resolved_at", "2026-08-23T12:30:00+09:00"),)
        )
        codes = {
            item.code
            for item in document_lifecycle.validate_lifecycle_snapshot(
                self.registry, (missing,), as_of=date(2026, 8, 23)
            )
        }
        self.assertIn("LIFECYCLE_CONDITIONAL_EVIDENCE_MISSING", codes)

    def test_published_postmortem_requires_analysis_and_owned_corrective_action(
        self,
    ) -> None:
        incident = lifecycle_component("incident", status="resolved")
        published = lifecycle_component("postmortem", status="published")
        self.assertEqual(
            [],
            document_lifecycle.validate_lifecycle_snapshot(
                self.registry, (incident, published), as_of=date(2026, 8, 23)
            ),
        )
        invalid = replace(
            published,
            body=(
                "## Postmortem Summary\n\nTODO\n\n"
                "## Root Cause and Contributing Factors\n\n{{CAUSE}}\n\n"
                "## Learning and Corrective Actions\n\n"
                "| Action | Owner | Due | Tracking ID | Verification |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| Fix routing | ops-manager | 2026-02-30 | OPS-42 | Review |\n"
            ),
        )
        codes = [
            item.code
            for item in document_lifecycle.validate_lifecycle_snapshot(
                self.registry, (incident, invalid), as_of=date(2026, 8, 23)
            )
        ]
        self.assertEqual(2, codes.count("LIFECYCLE_POSTMORTEM_ANALYSIS_MISSING"))
        self.assertIn("LIFECYCLE_POSTMORTEM_ACTION_MISSING", codes)

        mixed = replace(
            published,
            body=published.body
            + "| Unowned follow-up |  | 2026-09-02 | [OPS-43](https://example.com/issues/43) | Review |\n",
        )
        mixed_codes = [
            item.code
            for item in document_lifecycle.validate_lifecycle_snapshot(
                self.registry, (incident, mixed), as_of=date(2026, 8, 23)
            )
        ]
        self.assertIn("LIFECYCLE_POSTMORTEM_ACTION_MISSING", mixed_codes)

    def test_published_action_accepts_a_review_trigger_without_a_deadline(self) -> None:
        incident = lifecycle_component("incident", status="resolved")
        published = lifecycle_component("postmortem", status="published")
        event = replace(
            published,
            body=published.body.replace("| Due |", "| Review trigger |").replace(
                "2026-09-01", "After the next routing configuration review"
            ),
        )
        condition = replace(
            event,
            body=event.body.replace(
                "After the next routing configuration review",
                "When route health checks show a stale path",
            ),
        )
        for trigger, candidate in (
            ("event", event),
            ("condition", condition),
        ):
            with self.subTest(trigger=trigger):
                self.assertEqual(
                    [],
                    document_lifecycle.validate_lifecycle_snapshot(
                        self.registry, (incident, candidate), as_of=date(2026, 8, 23)
                    ),
                )
        for trigger in ("", "TODO", "{{REVIEW_TRIGGER}}"):
            with self.subTest(trigger=trigger):
                invalid = replace(
                    event,
                    body=event.body.replace(
                        "After the next routing configuration review", trigger
                    ),
                )
                codes = {
                    item.code
                    for item in document_lifecycle.validate_lifecycle_snapshot(
                        self.registry, (incident, invalid), as_of=date(2026, 8, 23)
                    )
                }
                self.assertIn("LIFECYCLE_POSTMORTEM_ACTION_MISSING", codes)

    def test_voluntary_action_date_is_recorded_without_a_clock_gate(self) -> None:
        incident = lifecycle_component("incident", status="resolved")
        published = lifecycle_component("postmortem", status="published")
        for declared_date in ("2026-08-01", "2026-09-01"):
            with self.subTest(declared_date=declared_date):
                dated = replace(
                    published,
                    body=published.body.replace(
                        "| Due |", "| Review trigger |"
                    ).replace("2026-09-01", declared_date),
                )
                self.assertEqual(
                    [],
                    document_lifecycle.validate_lifecycle_snapshot(
                        self.registry, (incident, dated), as_of=date(2026, 8, 23)
                    ),
                )

    def test_postmortem_never_stands_without_its_incident(self) -> None:
        for status in ("draft", "published"):
            with self.subTest(status=status):
                diagnostics = document_lifecycle.validate_lifecycle_snapshot(
                    self.registry,
                    (lifecycle_component("postmortem", status=status),),
                    as_of=date(2026, 8, 23),
                )
                self.assertEqual(
                    ["LIFECYCLE_INCIDENT_PACKAGE_INCOMPLETE"],
                    [item.code for item in diagnostics],
                )

    def test_published_postmortem_requires_resolved_incident(self) -> None:
        published = lifecycle_component("postmortem", status="published")
        for status in ("open", "investigating", "mitigated"):
            with self.subTest(status=status):
                diagnostics = document_lifecycle.validate_lifecycle_snapshot(
                    self.registry,
                    (lifecycle_component("incident", status=status), published),
                    as_of=date(2026, 8, 23),
                )
                self.assertIn(
                    "LIFECYCLE_INCIDENT_POSTMORTEM_PREMATURE",
                    [item.code for item in diagnostics],
                )

    def test_reopened_incident_keeps_its_published_postmortem(self) -> None:
        reopened = replace(
            lifecycle_component("incident", status="investigating"),
            conditional_values=lifecycle_component("incident").conditional_values,
        )
        diagnostics = document_lifecycle.validate_lifecycle_snapshot(
            self.registry,
            (reopened, lifecycle_component("postmortem", status="published")),
            as_of=date(2026, 8, 23),
        )
        self.assertNotIn(
            "LIFECYCLE_INCIDENT_POSTMORTEM_PREMATURE",
            [item.code for item in diagnostics],
        )
        placeholder = replace(reopened, conditional_values=(("resolved_at", "TBD"),))
        self.assertIn(
            "LIFECYCLE_INCIDENT_POSTMORTEM_PREMATURE",
            [
                item.code
                for item in document_lifecycle.validate_lifecycle_snapshot(
                    self.registry,
                    (placeholder, lifecycle_component("postmortem")),
                    as_of=date(2026, 8, 23),
                )
            ],
        )
        resolved = document_lifecycle.validate_lifecycle_snapshot(
            self.registry,
            (lifecycle_component("incident"), lifecycle_component("postmortem")),
            as_of=date(2026, 8, 23),
        )
        self.assertEqual([], [item.code for item in resolved])

    def test_incident_package_rejects_legacy_uppercase_identity(self) -> None:
        diagnostics = document_lifecycle.validate_lifecycle_snapshot(
            self.registry,
            (
                lifecycle_component("incident", identity="INC-0001"),
                lifecycle_component("postmortem", identity="INC-0001"),
            ),
            as_of=date(2026, 8, 23),
        )
        self.assertIn(
            "LIFECYCLE_INCIDENT_PACKAGE_PATH_MISMATCH",
            [item.code for item in diagnostics],
        )

    def test_operations_profiles_admit_only_generated_sections(self) -> None:
        """Every section an operations profile admits is one its form generates."""
        for profile in self.registry.profiles:
            if profile.document_type != "operation" or profile.readme.get(
                "documents_table"
            ):
                continue
            with self.subTest(profile=profile.id):
                self.assertEqual((), profile.optional_sections)
                form = (ROOT / profile.template).read_text(encoding="utf-8")
                self.assertEqual(
                    list(profile.required_sections),
                    re.findall(r"^## (.+)$", form, re.MULTILINE),
                )

    def test_command_scan_covers_every_operations_target(self) -> None:
        """Each Stage 05 target directory falls under the active command scan."""
        from scripts.validation import workspace_inventory

        targets = {
            PurePosixPath(re.split(r"[\[*]", target, maxsplit=1)[0] + "_").parent
            for profile in self.registry.profiles
            if profile.document_type == "operation"
            for target in profile.targets
            if target.startswith("docs/05.operations/")
        }
        scanned = [
            PurePosixPath(path.relative_to(ROOT).as_posix())
            for path in workspace_inventory.DOC_PATHS
        ]
        for target in sorted(targets):
            with self.subTest(target=str(target)):
                self.assertTrue(
                    any(target == root or root in target.parents for root in scanned)
                )

    def test_incident_package_rejects_split_parents(self) -> None:
        diagnostics = document_lifecycle.validate_lifecycle_snapshot(
            self.registry,
            (
                lifecycle_component("incident"),
                lifecycle_component(
                    "postmortem",
                    package="docs/05.operations/incidents/2026/inc-0001-other-slug",
                ),
            ),
            as_of=date(2026, 8, 23),
        )

        self.assertIn(
            "LIFECYCLE_INCIDENT_PACKAGE_SPLIT", [item.code for item in diagnostics]
        )

    def test_incident_package_rejects_duplicate_components(self) -> None:
        incident = lifecycle_component("incident")
        diagnostics = document_lifecycle.validate_lifecycle_snapshot(
            self.registry,
            (incident, incident, lifecycle_component("postmortem")),
            as_of=date(2026, 8, 23),
        )

        self.assertIn(
            "LIFECYCLE_INCIDENT_COMPONENT_DUPLICATE",
            [item.code for item in diagnostics],
        )

    def test_incident_package_rejects_component_profile_mismatch(self) -> None:
        diagnostics = document_lifecycle.validate_lifecycle_snapshot(
            self.registry,
            (
                lifecycle_component("postmortem", profile="incident"),
                lifecycle_component("postmortem"),
            ),
            as_of=date(2026, 8, 23),
        )

        self.assertIn(
            "LIFECYCLE_INCIDENT_COMPONENT_MISMATCH", [item.code for item in diagnostics]
        )

    def test_incident_package_rejects_directory_number_identity_mismatch(self) -> None:
        diagnostics = document_lifecycle.validate_lifecycle_snapshot(
            self.registry,
            (
                lifecycle_component("incident", identity="inc-2026-0002"),
                lifecycle_component("postmortem", identity="inc-2026-0002"),
            ),
            as_of=date(2026, 8, 23),
        )

        self.assertIn(
            "LIFECYCLE_INCIDENT_PACKAGE_PATH_MISMATCH",
            [item.code for item in diagnostics],
        )

    def test_incident_package_admits_registry_selected_component_targets(self) -> None:
        target_changes = {
            "operation:incident": (
                "docs/05.operations/incidents/[0-9][0-9][0-9][0-9]/"
                "inc-[0-9][0-9][0-9][0-9]-*/records/"
                "[0-9][0-9][0-9][0-9]/incident-record.md"
            ),
            "operation:postmortem": (
                "docs/05.operations/incidents/[0-9][0-9][0-9][0-9]/"
                "inc-[0-9][0-9][0-9][0-9]-*/reviews/"
                "[0-9][0-9][0-9][0-9]/postmortem-review.md"
            ),
        }
        changed_profiles = tuple(
            replace(profile, targets=(target_changes[profile.id],))
            if profile.id in target_changes
            else profile
            for profile in self.registry.profiles
        )
        changed_registry = replace(self.registry, profiles=changed_profiles)
        root = "docs/05.operations/incidents/2026"
        cases = (
            (
                "year equals incident ID",
                self.registry,
                f"{root}/inc-2026-outage/incident.md",
                f"{root}/inc-2026-outage/postmortem.md",
                set(),
            ),
            (
                "year cannot replace package number",
                self.registry,
                f"{root}/inc-0001-outage/incident.md",
                f"{root}/inc-0001-outage/postmortem.md",
                {"LIFECYCLE_INCIDENT_PACKAGE_PATH_MISMATCH"},
            ),
            (
                "different packages cannot share the year parent",
                self.registry,
                f"{root}/inc-0001-outage/incident.md",
                f"{root}/inc-0002-outage/postmortem.md",
                {
                    "LIFECYCLE_INCIDENT_PACKAGE_PATH_MISMATCH",
                    "LIFECYCLE_INCIDENT_PACKAGE_SPLIT",
                },
            ),
            (
                "nested numeric folders do not replace the package",
                changed_registry,
                f"{root}/inc-2026-outage/records/2042/incident-record.md",
                f"{root}/inc-2026-outage/reviews/2043/postmortem-review.md",
                set(),
            ),
        )
        for name, registry, incident_path, postmortem_path, expected_codes in cases:
            with self.subTest(case=name):
                paths = {"incident": incident_path, "postmortem": postmortem_path}
                for component, status in (
                    ("incident", "open"),
                    ("postmortem", "draft"),
                ):
                    fields = incident_fields(component, status=status)
                    resolved, diagnostics = resolve_profile(
                        registry,
                        path=paths[component],
                        fields=fields,
                    )
                    self.assertEqual([], diagnostics)
                    self.assertEqual(
                        f"operation:{component}",
                        resolved.id if resolved else None,
                    )

                documents = tuple(
                    replace(
                        lifecycle_component(component, identity="inc-2026-2026"),
                        path=path,
                    )
                    for component, path in paths.items()
                )
                diagnostics = document_lifecycle.validate_incident_package_contracts(
                    registry,
                    documents,
                )
                self.assertEqual(expected_codes, {item.code for item in diagnostics})

    def test_published_postmortem_conforms_without_legacy_disposition_keys(
        self,
    ) -> None:
        path = f"{INCIDENT_DIRECTORY}/postmortem.md"
        diagnostics = validate_document(
            self.registry,
            path=path,
            text=postmortem_text(status="published"),
        )

        self.assertEqual([], diagnostics)

    def test_postmortem_lifecycle_is_exact(self) -> None:
        profile = next(
            item for item in self.registry.profiles if item.id == "operation:postmortem"
        )
        self.assertEqual(
            ("draft", "in-review", "published"),
            profile.allowed_statuses,
        )
        self.assertEqual(
            {
                "draft": ("in-review",),
                "in-review": ("published",),
                "published": (),
            },
            profile.transitions,
        )
        self.assertEqual({}, profile.required_keys_by_status)
        self.assertEqual((), profile.optional_keys)

    def test_disposition_metadata_never_changes_incident_identity(self) -> None:
        path = f"{INCIDENT_DIRECTORY}/postmortem.md"
        baseline, baseline_diagnostics = resolve_document_identity(
            self.registry,
            path=path,
            fields=incident_fields("postmortem", status="published"),
        )
        mutated, mutated_diagnostics = resolve_document_identity(
            self.registry,
            path=path,
            fields={
                **incident_fields("postmortem", status="published"),
                "decision": "Postmortem not required",
                "rationale": "Evidence is already complete",
            },
        )

        self.assertEqual((), baseline_diagnostics)
        self.assertEqual((), mutated_diagnostics)
        self.assertEqual(baseline, mutated)

    def test_registry_rejects_disposition_metadata_as_stable_identity(self) -> None:
        schema = json.loads(
            (
                ROOT / "docs/99.templates/contracts/document-frontmatter.schema.json"
            ).read_text(encoding="utf-8")
        )
        identity_keys = schema["$defs"]["stable_identity_key"]["enum"]
        frontmatter_keys = schema["$defs"]["frontmatter_key"]["enum"]
        self.assertNotIn("decision", identity_keys)
        self.assertNotIn("rationale", identity_keys)
        self.assertIn("decision", frontmatter_keys)
        self.assertIn("rationale", frontmatter_keys)

        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        profile = next(
            item for item in data["profiles"] if item["id"] == "operation:postmortem"
        )
        profile["stable_identity"]["keys"] = ["decision", "component"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            registry, diagnostics = load_registry_structure(path)

        self.assertIsNone(registry)
        self.assertTrue(diagnostics)

    def test_postmortem_rejects_status_conditional_key_mutations(
        self,
    ) -> None:
        profile = next(
            item for item in self.registry.profiles if item.id == "operation:postmortem"
        )
        self.assertEqual({}, profile.required_keys_by_status)

        mutations = {
            "unknown-status": lambda item: item.update(
                required_keys_by_status={"resolved": ["decision"]}
            ),
            "non-optional-key": lambda item: item.update(
                required_keys_by_status={"published": ["artifact_id"]}
            ),
            "out-of-order": lambda item: item.update(
                required_keys_by_status={"published": ["rationale", "decision"]}
            ),
            "invalid-shape": lambda item: item.update(
                required_keys_by_status={"published": "decision"}
            ),
        }
        for name, mutate in mutations.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
                postmortem = next(
                    item
                    for item in data["profiles"]
                    if item["id"] == "operation:postmortem"
                )
                mutate(postmortem)
                path = Path(directory) / "registry.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                registry, diagnostics = load_registry_structure(path)

                self.assertIsNone(registry)
                self.assertTrue(diagnostics)

    def test_release_document_contract_has_no_current_resolution(self) -> None:
        profile, diagnostics = resolve_profile(
            self.registry,
            path="docs/05.operations/releases/0001-retired.md",
            fields={"type": "operations/release"},
        )
        self.assertIsNone(profile)
        self.assertEqual(["REG_UNKNOWN_PROFILE"], [item.code for item in diagnostics])


if __name__ == "__main__":
    unittest.main()
