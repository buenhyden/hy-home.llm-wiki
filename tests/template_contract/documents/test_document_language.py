#!/usr/bin/env python3
"""Document and form language follow each registered profile declaration."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import re
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from tests.template_contract.support.governance_support import *  # noqa: F401,F403
from tests.template_contract.support.governance_support import ROOT
from scripts.validation import docs_prose
from scripts.lib import document_contracts

HANGUL = re.compile("[가-힣]")


def load():  # noqa: ANN201
    registry, diagnostics = document_contracts.load_registry(
        ROOT / "docs/99.templates/registry.json", repo_root=ROOT
    )
    assert registry is not None and not diagnostics
    return registry


def visible_lines(text: str) -> list[str]:
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)
    text = docs_prose.UNCHECKED_KOREAN_FIRST_SECTIONS.sub("", text)
    lines = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        residue = re.sub(r"\{\{[A-Z0-9_]+\}\}|[\s|:*`.,;()\-—\[\]0-9]", "", line)
        if residue:
            lines.append(line)
    return lines


class ProfileLanguageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profiles = {profile.id: profile for profile in load().profiles}

    def test_profile_language(self) -> None:
        self.assertEqual(
            "ko-first", docs_prose.profile_language(self.profiles["operation:runbook"])
        )
        self.assertEqual(
            "owner-defined", docs_prose.profile_language(self.profiles["sdlc:spec"])
        )
        self.assertEqual(
            "ko-preferred",
            docs_prose.profile_language(self.profiles["governance:rule"]),
        )
        for profile in self.profiles.values():
            if profile.readme.get("index"):
                with self.subTest(profile=profile.id):
                    self.assertEqual("ko-first", docs_prose.profile_language(profile))

    def test_every_form_projects_its_language(self) -> None:
        languages, errors = docs_prose.template_languages(load())
        self.assertEqual([], errors)
        for template, language in sorted(languages.items()):
            if not template.endswith(".md"):
                continue
            lines = visible_lines((ROOT / template).read_text(encoding="utf-8"))
            with self.subTest(template=template, language=language):
                if language == "ko-first":
                    self.assertEqual(
                        [], [line for line in lines if not HANGUL.search(line)]
                    )

    def test_visible_lines_keep_prose_table_cells_outside_index_ledgers(self) -> None:
        text = (
            "## Documents\n\n| Path | Purpose |\n| --- | --- |\n"
            "| [x](./x.md) | English index title |\n\n"
            "## Measurements\n\n| Metric | Explanation |\n| --- | --- |\n"
            "| one | An explanatory English sentence in a data cell |\n"
        )
        self.assertEqual(
            [
                "| Metric | Explanation |",
                "| one | An explanatory English sentence in a data cell |",
            ],
            visible_lines(text),
        )

    def test_shared_form_has_one_language(self) -> None:
        registry = load()
        runbook = self.profiles["operation:runbook"]
        spec = replace(self.profiles["sdlc:spec"], template=runbook.template)
        mixed = replace(registry, profiles=(runbook, spec))
        _languages, errors = docs_prose.template_languages(mixed)
        self.assertEqual(1, len(errors))
        self.assertIn(runbook.template, errors[0])

    def test_retained_profile_without_new_language_field_uses_legacy_scope(
        self,
    ) -> None:
        for profile_id, expected in (
            ("common:changelog", "native"),
            ("operation:runbook", "ko-first"),
            ("sdlc:spec", "owner-defined"),
        ):
            with self.subTest(profile=profile_id):
                retained = replace(self.profiles[profile_id], prose_language=None)
                self.assertEqual(expected, docs_prose.profile_language(retained))


class KoreanFirstProseTests(unittest.TestCase):
    PATH = "docs/05.operations/README.md"

    def issues(self, text: str) -> list[str]:
        return docs_prose.korean_first_prose_issues(self.PATH, text)

    def test_english_paragraph_is_reported(self) -> None:
        issues = self.issues(
            "This directory stores metadata for the minimal governance template.\n"
        )
        self.assertEqual(1, len(issues))
        self.assertIn("DOC_KOREAN_FIRST_PROSE", issues[0])

    def test_english_list_item_is_reported(self) -> None:
        self.assertEqual(
            1,
            len(self.issues("- Run the release preparation command before tagging.\n")),
        )

    def test_english_table_cell_is_reported(self) -> None:
        self.assertEqual(
            1,
            len(
                self.issues(
                    "| 이름 | 근거 |\n| --- | --- |\n"
                    "| `ws` | Basis: consumer and documented direct governance entry |\n"
                )
            ),
        )

    def test_korean_and_mixed_prose_pass(self) -> None:
        self.assertEqual(
            [],
            self.issues(
                "이 디렉터리는 운영 문서를 담습니다.\n\n"
                "release preparation command와 validation profile을 함께 실행합니다.\n"
            ),
        )

    def test_index_and_ledger_tables_are_ignored(self) -> None:
        text = "".join(
            f"## {section}\n\n| A | B |\n| --- | --- |\n"
            "| [x](./x/) | Summary taken from an English document title here |\n\n"
            for section in ("Documents", "Retention Envelopes", "Retention Assessments")
        )
        self.assertEqual([], self.issues(text))

    def test_code_links_and_tokens_are_ignored(self) -> None:
        self.assertEqual(
            [],
            self.issues(
                "```bash\nrun every one of these english words in a fence now\n```\n\n"
                "실행: `bash scripts/ws.sh release-prep --output-dir a b c d e f`\n\n"
                "1. 확인합니다: `bash scripts/ws.sh\n"
                "   release-prep --output-dir preview and more words here`\n"
            ),
        )

    def test_short_english_fragment_passes(self) -> None:
        self.assertEqual([], self.issues("See the Release Runbook.\n"))

    def test_scope_follows_the_language_rule(self) -> None:
        paths = docs_prose.korean_first_paths(
            frozenset(
                {
                    "README.md",
                    "scripts/README.md",
                    ".github/repository-surface.md",
                    "docs/05.operations/runbooks/0001-x.md",
                    "docs/03.specs/0001-x/spec.md",
                    "docs/98.archive/completed/0001-x/README.md",
                    "docs/98.archive/README.md",
                }
            )
        )
        self.assertEqual(
            [
                ".github/repository-surface.md",
                "README.md",
                "docs/05.operations/runbooks/0001-x.md",
                "docs/98.archive/README.md",
                "scripts/README.md",
            ],
            paths,
        )


class KoreanFirstTreeTests(unittest.TestCase):
    def test_readiness_runs_the_prose_check(self) -> None:
        source = (ROOT / "scripts/validation/readiness.py").read_text(encoding="utf-8")
        self.assertIn("docs_prose.validate_korean_first_prose()", source)


class LanguageCheckPrecisionTests(unittest.TestCase):
    """SPEC-0129: the prose and form-language checks fail closed."""

    def test_an_unmatched_backtick_hides_no_paragraph(self) -> None:
        issues = docs_prose.korean_first_prose_issues(
            "README.md",
            "한국어 문장 `foo 입니다.\n\n"
            "This paragraph is written entirely in English words here.\n\n"
            "다음 `bar` 입니다.\n",
        )
        self.assertEqual(1, len(issues))

    def test_an_unavailable_inventory_is_an_error(self) -> None:
        from unittest import mock

        failed = mock.Mock(returncode=128, stdout=b"", stderr=b"not a git repository")
        with mock.patch.object(docs_prose.subprocess, "run", return_value=failed):
            issues = docs_prose.validate_korean_first_prose()
        self.assertEqual(1, len(issues))
        self.assertIn("git ls-files", issues[0])

    def test_readiness_reports_a_mixed_language_form(self) -> None:
        registry = load()
        profiles = {profile.id: profile for profile in registry.profiles}
        runbook = profiles["operation:runbook"]
        spec = replace(profiles["sdlc:spec"], template=runbook.template)
        issues = docs_prose.validate_form_languages(
            replace(registry, profiles=(runbook, spec))
        )
        self.assertEqual(1, len(issues))
        source = (ROOT / "scripts/validation/readiness.py").read_text(encoding="utf-8")
        self.assertIn("docs_prose.validate_form_languages()", source)


class VendoredKoreanFirstTests(unittest.TestCase):
    def test_korean_first_scope_skips_a_vendored_readme(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".gitattributes").write_text("vendor/** linguist-vendored\n")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            self.assertEqual(
                ["README.md"],
                docs_prose.korean_first_paths(
                    frozenset({"README.md", "vendor/lib/README.md"}), root=root
                ),
            )

    def test_only_an_unregistered_readme_leaves_the_korean_first_scope(
        self,
    ) -> None:
        runbook = "docs/05.operations/runbooks/0001-x.md"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".gitattributes").write_text("** linguist-vendored\n")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            self.assertEqual(
                [runbook, "docs/README.md"],
                docs_prose.korean_first_paths(
                    frozenset({"docs/README.md", runbook, "vendor/lib/README.md"}),
                    root=root,
                ),
            )

    def test_a_failed_attribute_query_is_reported(self) -> None:
        failing = mock.patch.object(
            docs_prose,
            "vendored_readmes",
            side_effect=RuntimeError("git check-attr failed: probe"),
        )
        with failing:
            self.assertIn(
                "git check-attr failed: probe",
                "\n".join(docs_prose.validate_korean_first_prose()),
            )


if __name__ == "__main__":
    unittest.main()
