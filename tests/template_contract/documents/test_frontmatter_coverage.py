#!/usr/bin/env python3
"""Frontmatter that claims a document contract must resolve to one profile."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import json
from dataclasses import replace
from contextlib import redirect_stdout
from io import StringIO
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests.template_contract.support.document_contract_support import *  # noqa: F401,F403
from tests.template_contract.support.legacy_registry import generation_four_registry

from scripts.validation import documents  # noqa: E402


DESCRIPTIVE_KEYS = frozenset(
    {"name", "description", "title", "version", "owner", "status", "updated"}
)


class FrontmatterCoverageTests(unittest.TestCase):
    """Metadata with no contract governing it is a drift surface with no detector.

    SPEC-0066 found four retired-vocabulary keys surviving in exactly such a
    file: every migration sweep passed over `scripts/README.md` because it
    resolves to no profile, so nothing was responsible for its `type: content`.

    Guarding that boundary needs a definition of governed frontmatter sharp
    enough for a test to apply, and the Registry supplies one.
    `canonical_key_order` names every key a governed document may carry, and it
    splits cleanly. `title`, `version`, `owner`, `status`, and `updated` are
    ordinary descriptive metadata that any file has reason to carry. The rest
    — `type`, `layer`, `artifact_id`, `spec_id`, and the relationship keys —
    exist only because a document answers to a profile. Carrying one is a
    claim on the contract.

    The invariant is one-directional. A file that claims must resolve; a file
    that resolves need not claim, which is how the provider-native runtime
    forms remain governed by path while carrying only their own keys. No file
    is excluded by name, so no exception list can rot.
    """

    @classmethod
    def setUpClass(cls) -> None:
        registry_data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        cls.contract_keys = tuple(
            key
            for key in registry_data["canonical_key_order"]
            if key not in DESCRIPTIVE_KEYS
        )
        cls.registry, diagnostics = documents.load_registry(
            REGISTRY_PATH, repo_root=ROOT
        )
        if cls.registry is None or diagnostics:
            raise AssertionError(diagnostics)
        cls.resolved = set(documents._discover_governed_paths(ROOT, cls.registry)) | {
            profile.template
            for profile in cls.registry.profiles
            if getattr(profile, "template", None)
        }

    @classmethod
    def _claims(cls, head: str) -> list[str]:
        return [
            key
            for key in cls.contract_keys
            if re.search(rf"^(?:  )?{key}:", head, re.M) is not None
        ]

    def _tracked_frontmatter(self):
        listing = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            capture_output=True,
            text=True,
            check=True,
            cwd=ROOT,
        )
        for relative in sorted(set(listing.stdout.split("\0"))):
            if not relative:
                continue
            try:
                text = (ROOT / relative).read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
            if not text.startswith("---") or "\n---" not in text:
                continue
            yield relative, text.split("---", 2)[1]

    def test_the_contract_key_set_is_derived_not_listed(self) -> None:
        """The definition must come from the Registry, not from this file."""
        self.assertIn("type", self.contract_keys)
        self.assertIn("artifact_id", self.contract_keys)
        self.assertNotIn("title", self.contract_keys)
        self.assertNotIn("owner", self.contract_keys)

    def test_native_skill_metadata_claims_the_governed_type(self) -> None:
        self.assertIn(
            "type",
            self._claims('name: "audit"\nmetadata:\n  type: "governance/skill"'),
        )
        self.assertEqual(
            [], self._claims('name: "design"\ndescription: "Design entry."')
        )

    def test_bounded_typed_relationships_and_cancellation(self) -> None:
        from scripts.lib.frontmatter_parsing import parse_frontmatter

        source = (
            '---\nparent_ids: ["SPEC-0148-PLAN-0001"]\n'
            'cancellation: {"reason":"scope reduced","authorization_ref":"ADR-0029",'
            '"criteria_disposition":"ITEM-0001 AC-1 assigned to SPEC-0148-TSK-0002"}\n---\n'
        )
        parsed, errors = parse_frontmatter(source, path="task.md")
        self.assertIsNotNone(parsed, errors)
        for invalid in (
            source.replace(
                '"SPEC-0148-PLAN-0001"', '"SPEC-0148-PLAN-0001", "SPEC-0148-PLAN-0001"'
            ),
            source.replace('"authorization_ref":"ADR-0029",', ""),
            source.replace('"criteria_disposition"', '"unregistered"'),
        ):
            with self.subTest(invalid=invalid):
                self.assertIsNone(parse_frontmatter(invalid, path="task.md")[0])

    def test_registered_boolean_is_unquoted_and_typed(self) -> None:
        from scripts.lib.document_validation import validate_document
        from tests.template_contract.support.diagnostic_emission_support import (
            DIAGNOSTIC_SPEC_PATH,
            document,
        )

        relative = "docs/03.specs/9998-boolean/spec.md"
        source = document(DIAGNOSTIC_SPEC_PATH)
        self.assertRegex(source, r'(?m)^title: "[^"]+"$')
        profile = next(
            item for item in self.registry.profiles if item.id == "sdlc:spec"
        )
        modified = replace(
            profile, scalar_formats={**profile.scalar_formats, "title": "boolean"}
        )
        registry = replace(
            self.registry,
            profiles=tuple(
                modified if item.id == profile.id else item
                for item in self.registry.profiles
            ),
        )
        bare = re.sub(r'(?m)^title: "[^"]+"$', "title: true", source, count=1)
        quoted = bare.replace("title: true", 'title: "true"', 1)

        def codes(text: str) -> set[str]:
            return {
                finding.code
                for finding in validate_document(registry, path=relative, text=text)
            }

        self.assertNotIn("DOC_NONCANONICAL_SCALAR_QUOTE", codes(bare))
        self.assertNotIn("DOC_INVALID_BOOLEAN", codes(bare))
        self.assertIn("DOC_INVALID_BOOLEAN", codes(quoted))

    def test_sync_status_rewrites_only_canonical_header_status(self) -> None:
        from scripts.lib.task_status_sync import _header_status_update

        source = '---\nstatus: "approved"\n---\n\n```yaml\nstatus: "approved"\n```\n'
        updated = _header_status_update(source, "approved", "in-progress")
        self.assertEqual(
            source.replace('status: "approved"', 'status: "in-progress"', 1), updated
        )
        self.assertIsNone(
            _header_status_update(
                source.replace('status: "approved"\n---', 'status: "draft"\n---', 1),
                "approved",
                "in-progress",
            )
        )

    def test_sync_scope_uses_one_live_authorization_row(self) -> None:
        from scripts.lib import task_status_sync as sync

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            package = root / "docs/03.specs/0999-fixture"
            task = package / "tasks/tsk-0001-work.md"
            task.parent.mkdir(parents=True)
            spec, plan = package / "spec.md", package / "plan.md"
            for path, kind, identity, parent in (
                (spec, "spec", "SPEC-0999", ""),
                (plan, "plan", "SPEC-0999-PLAN-0001", 'parent_ids: ["SPEC-0999"]\n'),
            ):
                path.write_text(
                    f'---\ntype: "sdlc/{kind}"\nartifact_id: "{identity}"\n'
                    f'{parent}status: "approved"\n---\n'
                )
            registry_path = root / "docs/99.templates/registry.json"
            registry_path.parent.mkdir(parents=True)
            registry_path.write_text(
                generation_four_registry(_Path(__file__).resolve().parents[3]),
                encoding="utf-8",
            )
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.test",
                    "commit",
                    "-qm",
                    "generation four parents",
                ],
                cwd=root,
                check=True,
            )
            header = (
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0999-TSK-0001"\n'
                'parent_ids: ["SPEC-0999-PLAN-0001"]\nstatus: "in-progress"\n---\n'
            )
            proof = (
                "\n## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                "| --- | --- | --- |\n| AC-1 | Fixture work. | pending |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n"
                "| --- | --- |\n| AC-1 | Fixture check |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n| Fixture check | fixture | NOT_RUN | pending |\n"
            )
            row = (
                "| Status synchronization | Only "
                + spec.relative_to(root).as_posix()
                + " and "
                + plan.relative_to(root).as_posix()
                + " status fields | Current operator scope |\n"
            )
            table = "| Input | Required state | Source |\n| --- | --- | --- |\n"
            cases = (
                ("live", "## Authorization and Inputs\n" + table + row, 0),
                (
                    "fenced",
                    "## Authorization and Inputs\n```markdown\n"
                    + table
                    + row
                    + "```\n",
                    1,
                ),
                ("duplicate", "## Authorization and Inputs\n" + table + row + row, 1),
                ("other-section", "## Related Documents\n" + table + row, 1),
                (
                    "extra-output",
                    "## Authorization and Inputs\n"
                    + table
                    + row.replace(
                        " status fields",
                        " and docs/03.specs/0999-fixture/other.md status fields",
                    ),
                    1,
                ),
            )
            original = (spec.read_bytes(), plan.read_bytes())
            for name, body, expected in cases:
                with self.subTest(name=name):
                    task.write_text(header + body + proof)
                    with (
                        mock.patch.dict(
                            "os.environ", {"PROJECT_TEMPLATE_ROOT": str(root)}
                        ),
                        mock.patch.object(
                            sync, "load_registry", return_value=(self.registry, [])
                        ),
                        mock.patch.object(
                            sync, "parent_summary", return_value=("in-progress", ())
                        ),
                        redirect_stdout(StringIO()),
                    ):
                        result = sync.run_sync_status(
                            ["--task", task.relative_to(root).as_posix()],
                            script_root=root,
                            registry_path="docs/99.templates/registry.json",
                        )
                    self.assertEqual(expected, result)
                    self.assertEqual(original, (spec.read_bytes(), plan.read_bytes()))

    def test_sync_context_uses_direct_parent_identity(self) -> None:
        from scripts.lib.task_status_sync import _context

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            relative = "docs/03.specs/0999-fixture/tasks/tsk-0001-work.md"
            spec = root / "docs/03.specs/0999-fixture/spec.md"
            plan = spec.with_name("plan.md")
            task = root / relative
            task.parent.mkdir(parents=True)
            parent_spec = spec
            parent_plan = plan
            parent_spec.write_text(
                '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0999"\nstatus: "approved"\n---\n'
            )
            parent_plan.write_text(
                '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0999-PLAN-0001"\nparent_ids: ["SPEC-0999"]\nstatus: "approved"\n---\n'
            )
            task.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0999-TSK-0001"\nparent_ids: ["SPEC-0999-PLAN-0001"]\n---\n'
            )
            self.assertIsNotNone(_context(root, relative, self.registry))
            task.write_text(
                task.read_text().replace("SPEC-0999-PLAN-0001", "SPEC-0999-PLAN-0002")
            )
            self.assertIsNone(_context(root, relative, self.registry))
            task.unlink()
            task.symlink_to(parent_plan)
            self.assertIsNone(_context(root, relative, self.registry))

    def test_generation_four_retained_task_requires_valid_terminal_shape(
        self,
    ) -> None:
        from scripts.lib.document_validation import validate_document
        from scripts.lib.registry_parsing import _parse_registry_text

        historical, diagnostics = _parse_registry_text(
            generation_four_registry(ROOT),
            source_path="docs/99.templates/registry.json",
            historical=True,
        )
        self.assertIsNotNone(historical, diagnostics)

        retained = "docs/98.archive/completed/0999-fixture/tasks/tsk-0001-fixture.md"
        completed = """---
type: "sdlc/task"
artifact_id: "SPEC-0999-TSK-0001"
parent_ids: ["SPEC-0999-PLAN-0001"]
status: "completed"
---
## Acceptance Criteria
| ID | Criterion | Acceptance |
| --- | --- | --- |
| AC-1 | Fixture acceptance. | accepted |
## Acceptance Evidence
| Acceptance | Checks |
| --- | --- |
| AC-1 | Fixture check |
## Verification Evidence
| Check | Command or review | Result | Evidence |
| --- | --- | --- | --- |
| Fixture check | test | PASS | exit 0 |
"""
        codes = lambda text: {
            item.code
            for item in validate_document(historical, path=retained, text=text)
        }
        self.assertNotIn("DOC_TASK_EFFECTIVE_UNAVAILABLE", codes(completed))
        self.assertIn(
            "DOC_TASK_EFFECTIVE_UNAVAILABLE",
            codes(completed.replace('status: "completed"', 'status: "in-progress"')),
        )
        # The shape-only reader cannot decide a historical check's applicability;
        # exact-source archive tests enforce unresolved-check rejection.
        self.assertNotIn(
            "DOC_TASK_EFFECTIVE_UNAVAILABLE",
            codes(completed.replace("| PASS |", "| NOT_RUN |")),
        )
        self.assertIn(
            "DOC_TASK_EFFECTIVE_UNAVAILABLE",
            codes(completed.replace("| Acceptance | Checks |", "| Missing | Checks |")),
        )
        cancelled = completed.replace(
            'status: "completed"', 'status: "cancelled"'
        ).replace(
            "Fixture acceptance. | accepted", "Fixture acceptance. | not-required"
        )
        self.assertIn("DOC_TASK_EFFECTIVE_UNAVAILABLE", codes(cancelled))
        cancelled = cancelled.replace(
            'status: "cancelled"',
            'status: "cancelled"\ncancellation: {"reason":"approved withdrawal","authorization_ref":"docs/03.specs/0999-fixture/spec.md","criteria_disposition":"AC-1 scope change"}',
        )
        self.assertNotIn("DOC_TASK_EFFECTIVE_UNAVAILABLE", codes(cancelled))

    def test_common_readme_type_resolves_by_registered_path(self) -> None:
        from scripts.lib.registry_loading import resolve_profile

        root_profile, root_errors = resolve_profile(
            self.registry, path="README.md", fields={"type": "common/readme"}
        )
        docs_profile, docs_errors = resolve_profile(
            self.registry, path="docs/README.md", fields={"type": "common/readme"}
        )
        self.assertFalse(root_errors or docs_errors)
        self.assertEqual("common:readme-root", root_profile.id)
        self.assertEqual("common:readme-docs-hub", docs_profile.id)
        wrong, errors = resolve_profile(
            self.registry,
            path="docs/03.specs/9998-diagnostic/spec.md",
            fields={"type": "common/readme"},
        )
        self.assertIsNone(wrong)
        self.assertTrue(
            any(error.code == "REG_PROFILE_PATH_MISMATCH" for error in errors)
        )

    def test_every_contract_claim_resolves_to_one_profile(self) -> None:
        unresolved = sorted(
            f"{relative} claims {claimed}"
            for relative, head in self._tracked_frontmatter()
            if (claimed := self._claims(head)) and relative not in self.resolved
        )
        self.assertEqual(
            [],
            unresolved,
            "frontmatter claims a document contract that resolves to no "
            "registered profile: " + ", ".join(unresolved),
        )

    def test_some_file_claims_and_resolves(self) -> None:
        """A definition that matches nothing would pass the check above."""
        claiming = [
            relative
            for relative, head in self._tracked_frontmatter()
            if self._claims(head)
        ]
        self.assertTrue(claiming, "no tracked file claims a document contract")


if __name__ == "__main__":
    unittest.main()
