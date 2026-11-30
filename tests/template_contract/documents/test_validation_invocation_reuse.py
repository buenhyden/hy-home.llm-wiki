"""The document command reuses work produced within one invocation."""

from __future__ import annotations

import contextlib
import io
import json
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from tests.template_contract.lifecycle.test_p03_execution_authority import (
    _commit,
    _package,
)
from tests.template_contract.support.legacy_registry import generation_four_registry


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/lib"))

import document_validation  # noqa: E402
import archive_assessments  # noqa: E402
import archive_history  # noqa: E402
import archive_envelopes  # noqa: E402
import archive_invocation  # noqa: E402
import document_invocation  # noqa: E402


class ValidationInvocationReuseTests(unittest.TestCase):
    def test_native_frozen_and_unavailable_parses_keep_current_registry_fallback(
        self,
    ) -> None:
        command = runpy.run_path(str(ROOT / "scripts/validation/documents.py"))
        registry, diagnostics = command["load_registry"](
            ROOT / "docs/99.templates/registry.json", repo_root=ROOT
        )
        self.assertIsNotNone(registry, diagnostics)
        current_parser = command["_parse_registered_frontmatter"]
        frozen = (
            "docs/98.archive/completed/0122-operations-contract-convergence/spec.md"
        )
        cases = (
            (".claude/agents/qa-inspector.md", {}, set()),
            (frozen, {str(Path(frozen).parent): replace(registry)}, set()),
            (frozen, {}, {str(Path(frozen).parent)}),
        )
        for path, generations, unavailable in cases:
            with self.subTest(path=path, unavailable=bool(unavailable)):
                calls: list[str] = []

                def counted(current_registry, selected_path, text):
                    calls.append(selected_path)
                    return current_parser(current_registry, selected_path, text)

                text = (ROOT / path).read_text(encoding="utf-8")
                _findings, parsed = document_invocation.validated_document_and_parse(
                    registry,
                    generations,
                    unavailable,
                    path=path,
                    text=text,
                    root=ROOT,
                    parse_current=counted,
                )
                self.assertEqual([path], calls)
                self.assertIsNotNone(parsed)

    def test_archive_context_rechecks_changed_head_root_and_unavailable_state(
        self,
    ) -> None:
        with (
            tempfile.TemporaryDirectory() as first,
            tempfile.TemporaryDirectory() as second,
        ):
            roots = (Path(first), Path(second))
            for root in roots:
                subprocess.run(["git", "init", "-q", str(root)], check=True)
                subprocess.run(
                    [
                        "git",
                        "-C",
                        str(root),
                        "-c",
                        "user.name=Fixture",
                        "-c",
                        "user.email=fixture@example.invalid",
                        "commit",
                        "-q",
                        "--allow-empty",
                        "-m",
                        "fixture",
                    ],
                    check=True,
                )
            context = archive_invocation.archive_invocation_context(roots[0])
            calls: list[Path] = []
            original = archive_history._archive_git_context

            def counted(root: Path):
                calls.append(root)
                return original(root)

            resolved = archive_invocation.resolved_archive_context(
                roots[0], context, counted
            )
            self.assertEqual(context.git_context, resolved)
            self.assertEqual([], calls)
            archive_invocation.resolved_archive_context(roots[1], context, counted)
            self.assertEqual([roots[1]], calls)
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(roots[0]),
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "-q",
                    "--allow-empty",
                    "-m",
                    "second",
                ],
                check=True,
            )
            archive_invocation.resolved_archive_context(roots[0], context, counted)
            self.assertEqual([roots[1], roots[0]], calls)
            refreshed = archive_invocation.archive_invocation_context(roots[0])
            head = subprocess.run(
                ["git", "-C", str(roots[0]), "rev-parse", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            (roots[0] / ".git/shallow").write_text(head + "\n", encoding="ascii")
            state = subprocess.run(
                ["git", "-C", str(roots[0]), "rev-parse", "--is-shallow-repository"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.assertEqual("true", state)
            self.assertIsNone(
                archive_invocation.resolved_archive_context(
                    roots[0], refreshed, counted
                )
            )
            self.assertEqual([roots[1], roots[0], roots[0]], calls)

        with tempfile.TemporaryDirectory() as absent:
            root = Path(absent)
            unavailable = archive_invocation.archive_invocation_context(root)
            self.assertIsNone(unavailable.git_context)
            calls = []
            self.assertIsNone(
                archive_invocation.resolved_archive_context(root, unavailable, counted)
            )
            self.assertEqual([root], calls)

    def test_archive_git_preflight_is_reused_across_all_three_checks(self) -> None:
        command = runpy.run_path(str(ROOT / "scripts/validation/documents.py"))
        main = command["main"]
        registry, diagnostics = command["load_registry"](
            ROOT / "docs/99.templates/registry.json", repo_root=ROOT
        )
        self.assertIsNotNone(registry, diagnostics)
        calls: list[Path] = []
        original = archive_history._archive_git_context

        def counted(root: Path):
            calls.append(root)
            return original(root)

        with tempfile.TemporaryDirectory() as directory:
            fixture_root = Path(directory)
            archive_index = fixture_root / "docs/98.archive/README.md"
            archive_index.parent.mkdir(parents=True)
            archive_index.write_text("# Archive\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q", str(fixture_root)], check=True)
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(fixture_root),
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "-q",
                    "--allow-empty",
                    "-m",
                    "fixture",
                ],
                check=True,
            )
            output = io.StringIO()
            with (
                patch.dict(
                    main.__globals__,
                    {
                        "load_registry": lambda *_args, **_kwargs: (registry, []),
                        "_expand_template_selectors": lambda *_args: [],
                        "_discover_governed_paths": lambda *_args: [],
                        "_safe_selector": lambda *_args: (archive_index, None),
                    },
                ),
                patch.object(archive_assessments, "_archive_git_context", counted),
                patch.object(archive_history, "_archive_git_context", counted),
                patch.object(archive_envelopes, "_archive_git_context", counted),
                contextlib.redirect_stdout(output),
            ):
                main(
                    [
                        "contracts",
                        "--root",
                        str(fixture_root),
                        "--mode",
                        "all",
                        "--format",
                        "json",
                    ]
                )
            self.assertEqual([fixture_root], calls)

    def test_current_document_is_parsed_once_for_validation_and_history(self) -> None:
        command = runpy.run_path(str(ROOT / "scripts/validation/documents.py"))
        main = command["main"]
        calls: list[str] = []
        original_validation_parse = document_validation.parse_profile_frontmatter
        original_command_parse = main.__globals__["parse_profile_frontmatter"]

        def validation_parse(*args: object, **kwargs: object):
            calls.append("validate")
            return original_validation_parse(*args, **kwargs)

        def command_parse(*args: object, **kwargs: object):
            calls.append("history")
            return original_command_parse(*args, **kwargs)

        # The newest tracked Spec survives any one package moving to the Archive.
        path = max(
            subprocess.run(
                ["git", "ls-files", "docs/03.specs/*/spec.md"],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=True,
            ).stdout.split()
        )
        output = io.StringIO()
        with (
            patch.object(
                document_validation, "parse_profile_frontmatter", validation_parse
            ),
            patch.dict(main.__globals__, {"parse_profile_frontmatter": command_parse}),
            contextlib.redirect_stdout(output),
        ):
            main(
                [
                    "contracts",
                    "--root",
                    str(ROOT),
                    "--mode",
                    "paths",
                    "--path",
                    path,
                    "--format",
                    "json",
                ]
            )

        payload = json.loads(output.getvalue())
        self.assertEqual(1, payload["validated"])
        self.assertEqual(["validate"], calls)

    def test_historical_document_uses_its_selected_contract_before_current_history_parse(
        self,
    ) -> None:
        command = runpy.run_path(str(ROOT / "scripts/validation/documents.py"))
        main = command["main"]
        calls: list[str] = []
        original_validation_parse = document_validation.parse_profile_frontmatter
        original_command_parse = main.__globals__["parse_profile_frontmatter"]

        def validation_parse(*args: object, **kwargs: object):
            calls.append("validate")
            return original_validation_parse(*args, **kwargs)

        def command_parse(*args: object, **kwargs: object):
            calls.append("history")
            return original_command_parse(*args, **kwargs)

        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(ROOT / ".agents", root / ".agents")
            shutil.copytree(ROOT / "docs/99.templates", root / "docs/99.templates")
            package = _package(root, "0001-historical", "0001")
            registry_path = root / "docs/99.templates/registry.json"
            registry_path.write_text(generation_four_registry(ROOT), encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "retain generation-four package")
            registry_path.write_bytes(
                (ROOT / "docs/99.templates/registry.json").read_bytes()
            )
            _commit(root, "adopt current registry")
            with (
                patch.object(
                    document_validation, "parse_profile_frontmatter", validation_parse
                ),
                patch.dict(
                    main.__globals__, {"parse_profile_frontmatter": command_parse}
                ),
                contextlib.redirect_stdout(output),
            ):
                main(
                    [
                        "contracts",
                        "--root",
                        str(root),
                        "--mode",
                        "paths",
                        "--path",
                        package.relative_to(root).as_posix() + "/spec.md",
                        "--format",
                        "json",
                    ]
                )

        payload = json.loads(output.getvalue())
        self.assertEqual(1, payload["validated"])
        self.assertEqual(["validate", "history"], calls)


if __name__ == "__main__":
    unittest.main()
