#!/usr/bin/env python3
"""SPEC-0128: a folder README indexes its direct members and lists no descendant."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import re
import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest import mock

from tests.template_contract.support.governance_support import *  # noqa: F401,F403
from tests.template_contract.support.governance_support import ROOT, docs_inventory
from scripts.validation import docs_links

README = "docs/x/README.md"
CODE = "DOC_README_DESCENDANT_LISTING"


class DescendantListingTests(unittest.TestCase):
    def issues(self, body: str) -> str:
        return " ".join(docs_inventory.readme_descendant_listing_issues(README, body))

    def assert_listing(self, body: str) -> None:
        issues = self.issues(body)
        self.assertIn(CODE, issues)
        self.assertIn("docs/x/child", issues)

    def test_related_documents_list_is_a_listing(self) -> None:
        self.assert_listing(
            "## Related Documents\n\n- [A](./child/a.md)\n- [B](./child/b.md)\n"
        )

    def test_table_outside_documents_is_a_listing(self) -> None:
        self.assert_listing(
            "## Scope\n\n| Doc | Why |\n| --- | --- |\n"
            "| [A](./child/a.md) | a |\n| [B](./child/b.md) | b |\n"
        )

    def test_reference_definitions_are_one_block(self) -> None:
        self.assert_listing(
            "See [a] here.\n\nAnd [b] there.\n\n[a]: ./child/a.md\n[b]: ./child/b.md\n"
        )

    def test_html_details_block_is_a_listing(self) -> None:
        self.assert_listing(
            '<details><a href="./child/a.md">a</a> '
            '<a href="./child/b.md">b</a></details>\n'
        )

    def test_code_tree_naming_a_nested_file_is_a_listing(self) -> None:
        self.assert_listing(
            "```text\nx/\n├── child/\n│   └── a.md\n└── README.md\n```\n"
        )

    def test_partial_listing_is_a_listing(self) -> None:
        self.assert_listing(
            "## Documents\n\n| File |\n| --- |\n"
            "| [a](./child/a.md) |\n| [b](./child/b.md) |\n"
        )

    def test_one_file_per_child_is_a_citation(self) -> None:
        self.assertEqual("", self.issues("- [A](./child/a.md)\n- [D](./other/d.md)\n"))

    def test_prose_paragraph_may_cite_files(self) -> None:
        self.assertEqual(
            "",
            self.issues("Read [A](./child/a.md) and then [B](./child/b.md) first.\n"),
        )

    def test_code_tree_naming_readmes_passes(self) -> None:
        self.assertEqual(
            "",
            self.issues(
                "```text\nx/\n├── child/\n│   └── README.md\n└── README.md\n```\n"
            ),
        )

    def test_child_readme_and_folder_are_one_child(self) -> None:
        self.assertEqual(
            "",
            self.issues("- [child](./child/README.md)\n- [child](./child/)\n"),
        )

    def test_every_tracked_readme_is_checked(self) -> None:
        paths = docs_inventory.descendant_check_readme_paths(
            frozenset(
                {
                    "README.md",
                    ".github/README.md",
                    "scripts/README.md",
                    "docs/98.archive/README.md",
                    "docs/98.archive/completed/0001-x/README.md",
                    "docs/README.md",
                }
            )
        )
        self.assertEqual(
            [
                ".github/README.md",
                "README.md",
                "docs/98.archive/README.md",
                "docs/README.md",
                "scripts/README.md",
            ],
            paths,
        )

    def test_readiness_runs_the_descendant_check(self) -> None:
        source = (ROOT / "scripts/validation/readiness.py").read_text(encoding="utf-8")
        self.assertIn("validate_readme_descendant_listings()", source)


class FolderLabelTests(unittest.TestCase):
    def test_label_check_reads_every_tracked_readme(self) -> None:
        checked = {
            path.relative_to(ROOT).as_posix()
            for path in docs_links.markdown_paths_for_path_label_validation()
        }
        tracked = set(
            docs_inventory.descendant_check_readme_paths(
                docs_inventory.tracked_repository_paths()
            )
        )
        self.assertEqual(set(), tracked - checked)


class HubTests(unittest.TestCase):
    def test_docs_hub_requires_the_archive_row(self) -> None:
        required = docs_inventory.expected_tracked_readme_links(
            "docs/README.md",
            frozenset({"docs/README.md", "docs/98.archive/README.md"}),
        )
        self.assertIn("./98.archive/", required)


if __name__ == "__main__":
    unittest.main()


HEADER = "| Path | Purpose |\n| --- | --- |\n"


class EmptyStateTests(unittest.TestCase):
    def test_readme_index_constants(self) -> None:
        from scripts.validation import readme_index

        row = readme_index.EMPTY_DOCUMENTS_ROW
        self.assertEqual(2, len(row.strip().strip("|").split("|")))
        self.assertIn("No direct child documents", row)
        for word in ("branch", "reset", "history", "브랜치", "초기화", "이력"):
            self.assertNotIn(word, row)

    def test_a_custom_empty_row_is_rejected(self) -> None:
        body = "## Documents\n\n" + HEADER + "| _No documents yet_ | why |\n"
        issues = " ".join(
            docs_inventory.readme_inventory_issues(
                "docs/x/README.md", body, frozenset({"docs/x/README.md"})
            )
        )
        self.assertIn("DOC_README_EMPTY_ROW", issues)

    def test_the_empty_row_beside_a_member_is_rejected(self) -> None:
        from scripts.validation import readme_index

        body = (
            "## Documents\n\n"
            + HEADER
            + readme_index.EMPTY_DOCUMENTS_ROW
            + "\n| [a.md](./a.md) | a |\n"
        )
        issues = " ".join(
            docs_inventory.readme_inventory_issues(
                "docs/x/README.md", body, frozenset({"docs/x/README.md", "docs/x/a.md"})
            )
        )
        self.assertIn("DOC_README_EMPTY_ROW", issues)

    def test_the_empty_row_alone_passes(self) -> None:
        from scripts.validation import readme_index

        body = "## Documents\n\n" + HEADER + readme_index.EMPTY_DOCUMENTS_ROW + "\n"
        self.assertEqual(
            [],
            docs_inventory.readme_inventory_issues(
                "docs/x/README.md", body, frozenset({"docs/x/README.md"})
            ),
        )

    def test_repeated_owner_links_do_not_duplicate_direct_children(self) -> None:
        body = (
            "## Documents\n\n| Path | Purpose | Owner |\n| --- | --- | --- |\n"
            "| [a.md](./a.md) | A | [Owner](../../owners/role.md) |\n"
            "| [b.md](./b.md) | B | [Owner](../../owners/role.md) |\n"
        )
        tracked = frozenset({"docs/x/README.md", "docs/x/a.md", "docs/x/b.md"})
        self.assertEqual(
            [],
            docs_inventory.readme_inventory_issues("docs/x/README.md", body, tracked),
        )
        duplicate = body.replace("[b.md](./b.md)", "[a.md](./a.md)")
        self.assertTrue(
            docs_inventory.readme_inventory_issues(
                "docs/x/README.md", duplicate, tracked
            )
        )


class ArchiveIndexTests(unittest.TestCase):
    ARCHIVE = ROOT / "docs/98.archive"

    def test_archive_documents_list_its_class_directories(self) -> None:
        text = (self.ARCHIVE / "README.md").read_text(encoding="utf-8")
        body = text.split("## Documents\n", 1)[1].split("\n## ", 1)[0]
        links = set(re.findall(r"\]\((\./[^)]+)\)", body))
        present = {
            f"./{path.name}/" for path in self.ARCHIVE.iterdir() if path.is_dir()
        }
        self.assertEqual(present, links)

    def test_the_generator_writes_the_archive_index(self) -> None:
        source = (ROOT / "scripts/docs/update-doc-readme-index.sh").read_text(
            encoding="utf-8"
        )
        self.assertNotIn('"docs/98.archive/README.md"', source)


class IdentifierResolutionTests(unittest.TestCase):
    CODE = "DOC_README_UNRESOLVED_IDENTIFIER"

    def issues(self, text: str, known: set[str]) -> str:
        return " ".join(
            docs_inventory.unresolved_identifier_issues(
                "docs/x/README.md", text, frozenset(known)
            )
        )

    def test_an_absent_identifier_is_reported(self) -> None:
        issues = self.issues("SPEC-0080에 따라 채택되었습니다.\n", {"SPEC-0127"})
        self.assertIn(self.CODE, issues)
        self.assertIn("SPEC-0080", issues)

    def test_a_component_identifier_resolves_its_package(self) -> None:
        self.assertEqual(
            "", self.issues("SPEC-0127을 봅니다.\n", {"SPEC-0127-PLAN-0001"})
        )

    def test_a_requirement_clause_resolves_its_requirement(self) -> None:
        self.assertEqual(
            "", self.issues("REQ-0001-FR-0011을 따릅니다.\n", {"REQ-0001"})
        )

    def test_code_is_not_a_citation(self) -> None:
        self.assertEqual(
            "",
            self.issues("```text\nSPEC-0080\n```\n\n예: `ADR-0099`\n", set()),
        )

    def test_known_identifiers_read_frontmatter(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative, identifier in (
                ("docs/03.specs/0001-a/spec.md", "SPEC-0001"),
                ("docs/98.archive/completed/0002-b/plan.md", "SPEC-0002-PLAN-0001"),
            ):
                path = root / relative
                path.parent.mkdir(parents=True)
                path.write_text(
                    f'---\nartifact_id: "{identifier}"\n---\n', encoding="utf-8"
                )
            self.assertEqual(
                frozenset({"SPEC-0001", "SPEC-0002-PLAN-0001"}),
                docs_inventory.known_artifact_identifiers(root),
            )

    def test_a_surface_without_the_body_reports_the_citation(self) -> None:
        import shutil
        import tempfile

        from tests.template_contract.support.workspace_support import copy_workspace

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            shutil.rmtree(root / "docs/98.archive/completed")
            (root / ".agents/README.md").write_text(
                "SPEC-0087에 따라 채택되었습니다.\n", encoding="utf-8"
            )
            issues = " ".join(docs_inventory.validate_readme_identifiers(root))
            self.assertIn(
                ".agents/README.md: DOC_README_UNRESOLVED_IDENTIFIER SPEC-0087", issues
            )

    def test_readiness_and_strict_distribution_run_the_check(self) -> None:
        for relative in (
            "scripts/validation/readiness.py",
            "scripts/validation/workspace_distribution.py",
        ):
            with self.subTest(path=relative):
                self.assertIn(
                    "validate_readme_identifiers(",
                    (ROOT / relative).read_text(encoding="utf-8"),
                )


class ProjectNameParticleTests(unittest.TestCase):
    """Bootstrap replaces the name literally, so no particle may depend on it."""

    PARTICLE = re.compile(
        r"Project-Template`?(?:은|는|이|가|을|를|와|과|으로|로)(?=[\s,.)]|$)", re.M
    )

    def test_no_final_consonant_particle_follows_the_project_name(self) -> None:
        import subprocess

        tracked = subprocess.run(
            ["git", "ls-files", "-z", "--", "*.md"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8")
        found = [
            f"{path}: {match.group(0)}"
            for path in tracked.split("\0")
            if path and not re.match(r"docs/98\.archive/[^/]+/", path)
            for match in self.PARTICLE.finditer(
                (ROOT / path).read_text(encoding="utf-8", errors="ignore")
            )
        ]
        self.assertEqual([], found)


class DistributionDirectoryListTests(unittest.TestCase):
    """The release preview, bootstrap, and the distribution check share one list."""

    def test_the_scripts_read_the_shared_list(self) -> None:
        for relative in (
            "scripts/setup/prepare-release-template.sh",
            "scripts/setup/lib/bootstrap-documents.sh",
        ):
            text = (ROOT / relative).read_text(encoding="utf-8")
            with self.subTest(path=relative):
                self.assertNotIn('"docs/05.operations/runbooks"', text)
                self.assertNotIn('"05.operations/runbooks"', text)
                self.assertNotIn("from workspace_distribution import", text)

    def test_the_shared_list_covers_every_skeleton_readme(self) -> None:
        from scripts.validation import workspace_distribution

        roots = workspace_distribution.distribution_stage_roots()
        for readme in workspace_distribution._DISTRIBUTION_ALLOWED_FILES:
            self.assertTrue(
                any(readme.startswith(f"{root}/") for root in roots), readme
            )

    def test_a_reset_keeps_each_collection_folder(self) -> None:
        """A reset clears inside each collection, so the folder that governed
        documents name, such as the decision collection, stays in place."""
        from scripts.validation import workspace_distribution

        for stage in ("docs/02.architecture", "docs/05.operations"):
            for child in sorted((ROOT / stage).iterdir()):
                if child.is_dir():
                    with self.subTest(collection=child.name):
                        self.assertIn(
                            child.relative_to(ROOT).as_posix(),
                            workspace_distribution.DISTRIBUTION_CONTENT_DIRS,
                        )


class ReviewFindingTests(unittest.TestCase):
    def test_a_header_only_empty_table_is_rejected(self) -> None:
        body = "## Documents\n\n" + HEADER
        issues = " ".join(
            docs_inventory.readme_inventory_issues(
                "docs/x/README.md", body, frozenset({"docs/x/README.md"})
            )
        )
        self.assertIn("DOC_README_EMPTY_ROW", issues)

    def test_grandchild_folders_count_whatever_their_spelling(self) -> None:
        for body in (
            "- [b](./a/b/)\n- [c](./a/c/)\n",
            "- [b](./a/b/README.md)\n- [c](./a/c/README.md)\n",
        ):
            with self.subTest(body=body):
                self.assertIn(
                    "DOC_README_DESCENDANT_LISTING docs/x/a",
                    " ".join(
                        docs_inventory.readme_descendant_listing_issues(README, body)
                    ),
                )

    def test_identifier_check_reads_only_tracked_readmes(self) -> None:
        import shutil
        import subprocess
        import tempfile

        from tests.template_contract.support.workspace_support import copy_workspace

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "-A"], cwd=root, check=True)
            stray = root / ".claude/worktrees/old/README.md"
            stray.parent.mkdir(parents=True)
            stray.write_text("SPEC-9999를 봅니다.\n", encoding="utf-8")
            shutil.rmtree(root / "node_modules", ignore_errors=True)
            self.assertEqual([], docs_inventory.validate_readme_identifiers(root))


class CheckPrecisionTests(unittest.TestCase):
    """SPEC-0129: each check reports what its rule names and nothing else."""

    def issues(self, body: str) -> list[str]:
        return docs_inventory.readme_descendant_listing_issues(README, body)

    def test_fenced_reference_definitions_are_code(self) -> None:
        self.assertEqual([], self.issues("```md\n[1]: ./a/1.md\n[2]: ./a/2.md\n```\n"))

    def test_a_tree_entry_with_children_or_no_dot_is_a_directory(self) -> None:
        self.assertEqual(
            [], self.issues("```text\nx/\n├── a\n│   ├── b\n│   └── c\n```\n")
        )
        self.assertTrue(
            self.issues("```text\nx/\n├── a\n│   └── 1.md\n```\n"),
        )

    def test_a_pipeless_table_is_a_block(self) -> None:
        self.assertTrue(
            self.issues("A | B\n--- | ---\n[1](./a/1.md) | x\n[2](./a/2.md) | y\n")
        )
        self.assertEqual(
            [], self.issues("Read [1](./a/1.md) | or [2](./a/2.md) as prose.\n")
        )

    def test_ascii_and_narrow_trees_are_read(self) -> None:
        for tree in (
            "```text\nx/\n|-- a/\n|   `-- 1.md\n```\n",
            "```text\nx/\n├── a/\n│  └── 1.md\n```\n",
        ):
            with self.subTest(tree=tree):
                self.assertTrue(self.issues(tree))

    def test_an_angle_bracket_target_resolves_cleanly(self) -> None:
        issues = " ".join(self.issues("- [1](<./a/1.md>)\n- [2](<./a/2.md>)\n"))
        self.assertIn("DOC_README_DESCENDANT_LISTING docs/x/a ", issues)
        self.assertNotIn("<", issues)

    def test_the_empty_row_message_names_the_repair(self) -> None:
        body = "## Documents\n\n" + HEADER + "| _No documents yet_ | x |\n"
        issues = " ".join(
            docs_inventory.readme_inventory_issues(
                "docs/x/README.md", body, frozenset({"docs/x/README.md"})
            )
        )
        self.assertIn("update-doc-readme-index.sh x", issues)

    def test_the_index_check_uses_the_shared_member_selection(self) -> None:
        import inspect

        source = inspect.getsource(docs_inventory.expected_tracked_readme_links)
        self.assertIn("direct_members(", source)


def vendored_repository(root: Path) -> None:
    """Build a repository whose `vendor/` tree is marked vendored."""

    (root / "vendor/lib").mkdir(parents=True)
    (root / ".gitattributes").write_text("vendor/** linguist-vendored\n")
    (root / "README.md").write_text("# Project\n")
    (root / "vendor/lib/README.md").write_text("# Library\n")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "."], cwd=root, check=True)


class VendoredReadmeTests(unittest.TestCase):
    def test_descendant_check_skips_a_vendored_readme(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            vendored_repository(root)
            self.assertEqual(
                ["README.md"],
                docs_inventory.descendant_check_readme_paths(
                    frozenset({"README.md", "vendor/lib/README.md"}), root=root
                ),
            )

    def test_identifier_check_skips_a_vendored_readme(self) -> None:
        registry = docs_inventory._registry_or_none(ROOT)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            vendored_repository(root)
            self.assertEqual(
                [root / "README.md"], docs_inventory.readme_role_paths(root, registry)
            )

    def test_a_governed_readme_is_checked_even_when_marked(self) -> None:
        governed = "docs/90.references/audits/0001-x/README.md"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            vendored_repository(root)
            (root / ".gitattributes").write_text("** linguist-vendored\n")
            (root / "docs").mkdir()
            (root / "docs/README.md").write_text("# Docs\n")
            self.assertEqual(
                [governed, "docs/README.md"],
                docs_inventory.descendant_check_readme_paths(
                    frozenset({"docs/README.md", governed, "vendor/lib/README.md"}),
                    root=root,
                ),
            )

    def test_any_assigned_value_but_false_marks_a_readme_vendored(self) -> None:
        for value, vendored in (("1", True), ("yes", True), ("false", False)):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                vendored_repository(root)
                (root / ".gitattributes").write_text(
                    f"vendor/** linguist-vendored={value}\n"
                )
                paths = docs_inventory.descendant_check_readme_paths(
                    frozenset({"README.md", "vendor/lib/README.md"}), root=root
                )
                self.assertEqual(vendored, "vendor/lib/README.md" not in paths, paths)

    def test_the_walk_outside_git_marks_nothing_vendored(self) -> None:
        registry = docs_inventory._registry_or_none(ROOT)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "vendor/lib").mkdir(parents=True)
            (root / ".gitattributes").write_text("vendor/** linguist-vendored\n")
            (root / "vendor/lib/README.md").write_text("# Library\n")
            self.assertIn(
                root / "vendor/lib/README.md",
                docs_inventory.readme_role_paths(root, registry),
            )

    def test_a_failed_attribute_query_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                docs_inventory.descendant_check_readme_paths(
                    frozenset({"vendor/lib/README.md"}), root=Path(directory)
                )
        failing = mock.patch.object(
            docs_inventory,
            "vendored_readmes",
            side_effect=RuntimeError("git check-attr failed: probe"),
        )
        with failing:
            self.assertIn(
                "git check-attr failed: probe",
                "\n".join(docs_inventory.validate_readme_descendant_listings()),
            )
            self.assertIn(
                "git check-attr failed: probe",
                "\n".join(docs_inventory.validate_readme_identifiers()),
            )
