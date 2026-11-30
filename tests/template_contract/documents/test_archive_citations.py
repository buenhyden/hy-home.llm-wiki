#!/usr/bin/env python3
"""Ordered Archive citation decisions across ordinary and incident sources."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/lib"))

import archive_citations  # noqa: E402
import document_contracts  # noqa: E402
import markdown_links  # noqa: E402


class ArchiveCitationDecisionTests(unittest.TestCase):
    CATALOG = "docs/98.archive/README.md"
    PAYLOAD = "docs/98.archive/completed/0999-evidence/spec.md"
    INCIDENT = "docs/05.operations/incidents/0999/inc-0999-example/incident.md"
    ORDINARY = "docs/03.specs/0998-consumer/spec.md"
    TOMBSTONE = "docs/98.archive/tombstones/0999-example.md"

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = document_contracts.load_registry_structure(
            ROOT / "docs/99.templates/registry.json"
        )
        if diagnostics or cls.registry is None:
            raise AssertionError(diagnostics)

    @staticmethod
    def catalog(root: Path, *rows: str) -> None:
        path = root / "docs/98.archive/README.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "# Archive\n\n## Retention Assessments\n\n"
            "| Retained path | Assessment | Availability | Current owner or replacement | Decision | Reason | Assessed | Hold |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n" + "".join(rows),
            encoding="utf-8",
        )

    @staticmethod
    def row(assessment: str, availability: str = "retained") -> str:
        return (
            "| `completed/0999-evidence/` | "
            f"{assessment} | {availability} | SPEC-0998 | SPEC-0997-TSK-0001 | "
            "Assessment reason | 2026-09-28 | none |\n"
        )

    def decide(
        self,
        root: Path,
        *,
        source: str,
        target: str,
        context: str = "## Historical evidence\n\n[record](target)\n",
    ) -> archive_citations.CitationResult:
        return archive_citations.assess_archive_citation(
            root=root,
            registry=self.registry,
            source=source,
            target=target,
            source_text=context,
            destination="target",
        )

    def test_incident_exception_cannot_revive_withdrawn_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.catalog(root, self.row("withdrawn"))
            result = self.decide(root, source=self.INCIDENT, target=self.PAYLOAD)

        self.assertFalse(result.allowed)
        self.assertIn("withdrawn", result.reason)

    def test_incident_exception_cannot_revive_history_only_payload(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.catalog(root, self.row("usable", "git-history-only"))
            result = self.decide(root, source=self.INCIDENT, target=self.PAYLOAD)

        self.assertFalse(result.allowed)
        self.assertIn("git-history-only", result.reason)

    def test_incident_evidence_requires_a_valid_assessment_decision(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.catalog(root, self.row("usable").replace("SPEC-0997-TSK-0001", ""))
            result = self.decide(root, source=self.INCIDENT, target=self.PAYLOAD)

        self.assertFalse(result.allowed)

    def test_incident_evidence_rejects_purged_availability(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.catalog(root, self.row("usable", "purged"))
            result = self.decide(root, source=self.INCIDENT, target=self.PAYLOAD)

        self.assertFalse(result.allowed)

    def test_route_record_is_never_direct_incident_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.catalog(root)
            result = self.decide(root, source=self.INCIDENT, target=self.TOMBSTONE)

        self.assertFalse(result.allowed)
        self.assertIn("route", result.reason)

    def test_incident_context_must_be_visible_prose(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for hidden in (
                "<!-- historical -->",
                "```text\nhistorical\n```",
                "`historical`",
            ):
                with self.subTest(hidden=hidden):
                    result = self.decide(
                        root,
                        source=self.INCIDENT,
                        target=self.PAYLOAD,
                        context=f"## Evidence\n\n{hidden}\n\n[record](target)\n",
                    )
                    self.assertFalse(result.allowed)
            result = self.decide(
                root,
                source=self.INCIDENT,
                target=self.PAYLOAD,
                context="## Evidence\n\nHistorical observation. [record](target)\n",
            )
            self.assertTrue(result.allowed)

    def test_heading_anchor_keeps_inline_code_but_ignores_fences(self) -> None:
        self.assertTrue(archive_citations._anchor_present("# `API`\n", "api"))
        self.assertTrue(
            archive_citations._anchor_present("# Use `API` now\n", "use-api-now")
        )
        self.assertFalse(
            archive_citations._anchor_present("```md\n# `API`\n```\n", "api")
        )
        self.assertFalse(archive_citations._anchor_present("<!-- # API -->\n", "api"))

    def test_root_index_remains_a_discovery_target(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self.decide(
                Path(directory),
                source=self.ORDINARY,
                target=self.CATALOG,
                context="[Archive index](target)\n",
            )

        self.assertTrue(result.allowed)

    def test_encoded_html_and_wiki_links_reach_the_same_citation_boundary(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.catalog(root, self.row("invalidated"))
            forms = (
                "[evidence](../../98.archive/completed/0999-evidence/spec%2Emd)",
                '<a href="../../98.archive/completed/0999-evidence/spec.md">evidence</a>',
                "[[../../98.archive/completed/0999-evidence/spec.md|evidence]]",
            )
            for form in forms:
                with self.subTest(form=form):
                    paths = markdown_links.local_markdown_link_paths(form)
                    self.assertEqual(1, len(paths))
                    target = "docs/" + paths[0].removeprefix("../../")
                    self.assertEqual(self.PAYLOAD, target)
                    self.assertFalse(
                        self.decide(root, source=self.INCIDENT, target=target).allowed
                    )

    def test_frozen_code_example_is_not_a_current_citation(self) -> None:
        text = (
            "```markdown\n"
            "[old](../../98.archive/completed/0999-evidence/spec.md)\n"
            "```\n"
        )
        self.assertEqual([], markdown_links.local_markdown_link_paths(text))

    def test_unrelated_current_link_cannot_satisfy_declared_owner(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.catalog(root, self.row("usable"))
            owner = root / self.ORDINARY
            owner.parent.mkdir(parents=True)
            owner.write_text(
                '---\nartifact_id: "SPEC-0998"\n---\n# Owner\n', encoding="utf-8"
            )
            unrelated = root / "docs/01.requirements/0999-unrelated.md"
            unrelated.parent.mkdir(parents=True)
            unrelated.write_text(
                '---\nartifact_id: "REQ-0999"\n---\n# Unrelated\n',
                encoding="utf-8",
            )
            context = (
                "## Historical evidence\n\n"
                "[archive](../../98.archive/completed/0999-evidence/spec.md) "
                "[unrelated](../../01.requirements/0999-unrelated.md)\n"
            )
            result = self.decide(
                root, source=self.ORDINARY, target=self.PAYLOAD, context=context
            )

        self.assertFalse(result.allowed)
        self.assertIn("current owner", result.reason)


if __name__ == "__main__":
    unittest.main()
