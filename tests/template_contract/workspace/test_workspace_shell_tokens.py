#!/usr/bin/env python3
"""Verify shell token reconstruction and structural reference allowances."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import (  # noqa: F401
    WorkspacePathTestCase,
    _build_workspace,
    _fixture_inventory,
)


class ShellTokenTests(WorkspacePathTestCase):
    def run_shell_fixture(self, source: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "scripts/case.sh"
            script.parent.mkdir(parents=True)
            script.write_text(source, encoding="utf-8")
            self.initialize_fixture_repository(root)
            return self.run_validator(root)

    def test_structural_workspace_references_are_validated_semantically(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixtures = {
                ".gitignore": "_workspace/\n",
                ".graphifyignore": "_workspace/\n",
                "scripts/find.sh": (
                    'find "$ROOT" \\\n'
                    '  -path "$ROOT/_workspace" -prune -o \\\n'
                    "  -type f -print\n"
                ),
                "scripts/scan.sh": 'grep -r token . --exclude-dir="_workspace"\n',
                "scripts/case.sh": (
                    'case "$1" in\n  .git | _workspace | dist) return 0 ;;\nesac\n'
                ),
                "scripts/validation/workspace_constants.py": (
                    'WORKSPACE_PREFIX = "_workspace"\n'
                    'GENERIC_BOUNDARIES = {"_workspace/*", "_workspace/**"}\n'
                    'WORKSPACE_TOKEN_RE = re.compile(r"_workspace(?:/[^/]+)*")\n'
                    "PATH_ALLOWED_PREFIXES = {\n"
                    '    "scripts/producer.sh": ("_workspace/repo-support/audit",),\n'
                    "}\n"
                    "PYTHON_OUTPUT_CONTRACTS = {\n"
                    '    "scripts/producer.py": (\n'
                    '        "OUT_DIR",\n'
                    '        "REPO_ROOT",\n'
                    '        ("_workspace", "repo-support", "audit"),\n'
                    "    ),\n"
                    "}\n"
                ),
                "scripts/lib/stack_discovery.py": (
                    'EXCLUDED_PARTS = {"_workspace", "dist"}\n'
                ),
            }
            for relative, content in fixtures.items():
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_structural_workspace_reference_does_not_hide_invalid_sibling(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "scripts/scan.sh"
            script.parent.mkdir(parents=True)
            script.write_text(
                'grep -r token . --exclude-dir="_workspace" '
                'BAD="_workspace/legacy/output.txt"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("unregistered workspace path", result.stdout + result.stderr)

    def test_structural_workspace_reference_allows_only_its_identical_occurrence(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "scripts/scan.sh"
            script.parent.mkdir(parents=True)
            script.write_text(
                'grep -r token . --exclude-dir="_workspace" BAD="_workspace"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)
            output = result.stdout + result.stderr

            self.assertNotEqual(0, result.returncode)
            self.assertEqual(1, output.count("plain workspace root is prohibited"))

    def test_comment_structural_decoy_does_not_authorize_same_line_token(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "scripts/scan.sh"
            script.parent.mkdir(parents=True)
            script.write_text(
                'BAD="_workspace" # --exclude-dir="_workspace"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)
            output = result.stdout + result.stderr

            self.assertNotEqual(0, result.returncode)
            self.assertIn("plain workspace root is prohibited", output)
            occurrences = workspace_shell_tokens.extract_workspace_tokens(
                script.read_text(encoding="utf-8"),
                complete_quoted_literals=True,
            )
            self.assertEqual(2, len(occurrences))
            self.assertFalse(
                any(
                    workspace_shell_tokens.structural_shell_workspace_token(
                        "scripts/scan.sh",
                        script.read_text(encoding="utf-8"),
                        occurrence,
                    )
                    for occurrence in occurrences
                )
            )

    def test_pipeline_case_decoy_does_not_authorize_same_line_token(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "scripts/scan.sh"
            script.parent.mkdir(parents=True)
            script.write_text(
                'BAD="_workspace"; printf x | _workspace | cat\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)
            output = result.stdout + result.stderr

            self.assertNotEqual(0, result.returncode)
            self.assertIn("plain workspace root is prohibited", output)
            line = script.read_text(encoding="utf-8").rstrip("\n")
            self.assertEqual(
                set(),
                workspace_shell_tokens.shell_case_pattern_workspace_spans([(1, line)]),
            )

    def test_case_allowance_stops_at_first_heredoc_boundary(self) -> None:
        fixtures = {
            "case-before-boundary": (
                'case "$1" in _workspace) : ;; esac\ncat <<EOF\nEOF\n',
                0,
            ),
            "same-line-after-boundary": (
                'cat <<EOF; case "$1" in _workspace) : ;; esac\nEOF\n',
                1,
            ),
            "after-terminator": (
                'cat <<EOF\npayload\nEOF\ncase "$1" in _workspace) : ;; esac\n',
                1,
            ),
        }
        for name, (source, expected_errors) in fixtures.items():
            with self.subTest(name=name):
                result = self.run_shell_fixture(source)
                output = result.stdout + result.stderr
                self.assertEqual(expected_errors == 0, result.returncode == 0, output)
                self.assertEqual(
                    expected_errors,
                    output.count("plain workspace root is prohibited"),
                    output,
                )

    def test_ambiguous_heredoc_lookalikes_close_case_allowance(self) -> None:
        fixtures = {
            "ansi-c-quoted": "cat <<$'EOF'\nEOF\n",
            "locale-quoted": 'cat <<$"EOF"\nEOF\n',
            "command-substitution": 'printf "%s" "$(cat <<EOF)"\n',
            "missing-delimiter": "cat <<\n",
            "quoted": "printf '%s' '<<EOF'\n",
            "comment": "# cat <<EOF\n",
            "arithmetic": "value=$((1 << 2))\n",
        }
        for name, prefix in fixtures.items():
            with self.subTest(name=name):
                result = self.run_shell_fixture(
                    prefix + 'case "$1" in _workspace) : ;; esac\n'
                )
                output = result.stdout + result.stderr
                self.assertNotEqual(0, result.returncode)
                self.assertEqual(
                    1,
                    output.count("plain workspace root is prohibited"),
                    output,
                )

    def test_heredoc_workspace_tokens_remain_ordinary_errors(self) -> None:
        result = self.run_shell_fixture("cat <<_workspace\n_workspace\n")
        output = result.stdout + result.stderr

        self.assertNotEqual(0, result.returncode)
        self.assertEqual(2, output.count("plain workspace root is prohibited"), output)

    def test_case_structural_reference_allows_only_exact_pattern_occurrence(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "scripts/case.sh"
            script.parent.mkdir(parents=True)
            script.write_text(
                'case "$1" in _workspace) : ;; esac; BAD="_workspace"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)
            output = result.stdout + result.stderr

            self.assertNotEqual(0, result.returncode)
            self.assertEqual(1, output.count("plain workspace root is prohibited"))

    def test_python_structural_constant_allows_only_its_ast_node_span(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            owner = root / "scripts/validation/workspace_constants.py"
            owner.parent.mkdir(parents=True)
            owner.write_text(
                'WORKSPACE_PREFIX = "_workspace"; BAD = "_workspace"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)
            output = result.stdout + result.stderr

            self.assertNotEqual(0, result.returncode)
            self.assertEqual(1, output.count("plain workspace root is prohibited"))

    def test_structural_workspace_child_and_python_registry_drift_are_rejected(
        self,
    ) -> None:
        fixtures = {
            ".gitignore": "_workspace/legacy/\n",
            "scripts/find.sh": (
                'find "$ROOT" -path "$ROOT/_workspace/legacy" -prune -o '
                "-type f -print\n"
            ),
            "scripts/scan.sh": ('grep -r token . --exclude-dir="_workspace-cache"\n'),
            "scripts/case.sh": ('case "$1" in _workspace/legacy) return 0 ;; esac\n'),
            "scripts/validation/workspace_constants.py": (
                "PATH_ALLOWED_PREFIXES = {\n"
                '    "scripts/producer.sh": ("_workspace/repo-support/unknown",),\n'
                "}\n"
                'WORKSPACE_TOKEN_RE = re.compile(r"_workspace/legacy")\n'
            ),
        }
        for relative, content in fixtures.items():
            with (
                self.subTest(relative=relative),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("workspace path", result.stdout + result.stderr)

    def test_quoted_shell_paths_reject_non_delimiter_suffixes(self) -> None:
        relative = "scripts/qa/generate-sbom.sh"
        suffixes = (
            ":evil/out",
            "+evil/out",
            "@evil/out",
            "=evil/out",
            "[evil]/out",
            " evil/out",
            ",evil/out",
            "~evil/out",
            "한글/out",
        )
        for suffix in suffixes:
            with (
                self.subTest(suffix=suffix),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                path = root / relative
                path.parent.mkdir(parents=True)
                path.write_text(
                    f'OUTPUT_DIR="_workspace/repo-support/audit{suffix}"\n',
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(relative, result.stdout + result.stderr)

    def test_quoted_shell_paths_reject_prefixed_literal_suffixes(self) -> None:
        relative = "scripts/qa/generate-sbom.sh"
        cases = (
            'OUTPUT_DIR="./_workspace/repo-support/audit:evil/out"\n',
            'OUTPUT_DIR="$REPO_ROOT/_workspace/repo-support/audit:evil/out"\n',
            'cp "$REPO_ROOT/_workspace/repo-support/audit:evil/out" target\n',
        )
        for content in cases:
            with (
                self.subTest(content=content),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                path = root / relative
                path.parent.mkdir(parents=True)
                path.write_text(content, encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(relative, result.stdout + result.stderr)

    def test_quoted_shell_paths_reject_prefix_traversal(self) -> None:
        relative = "scripts/qa/generate-sbom.sh"
        prefixes = (
            "$TMP/",
            "nested/",
            "/tmp/",
            "$REPO_ROOT/../",
        )
        for prefix in prefixes:
            with (
                self.subTest(prefix=prefix),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                path = root / relative
                path.parent.mkdir(parents=True)
                path.write_text(
                    f'OUTPUT_DIR="{prefix}_workspace/repo-support/audit"\n',
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(relative, result.stdout + result.stderr)

    def test_quoted_shell_paths_reconstruct_adjacent_segments_before_validation(
        self,
    ) -> None:
        relative = "scripts/qa/generate-sbom.sh"
        cases = {
            "variable-prefix": '$TMP"/_workspace/repo-support/audit"\n',
            "absolute-prefix": '/tmp/"_workspace/repo-support/audit"\n',
            "split-traversal": ('"$REPO_ROOT/.."/_workspace/repo-support/audit\n'),
        }
        for case_name, value in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                path = root / relative
                path.parent.mkdir(parents=True)
                path.write_text(f"OUTPUT_DIR={value}", encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(relative, result.stdout + result.stderr)

    def test_quoted_shell_paths_allow_split_exact_registered_prefix(self) -> None:
        relative = "scripts/qa/generate-sbom.sh"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / relative
            path.parent.mkdir(parents=True)
            path.write_text(
                'OUTPUT_DIR=$REPO_ROOT"/_workspace/repo-support/audit"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_shell_continuations_reject_split_non_owner_prefixes(self) -> None:
        relative = "scripts/qa/generate-sbom.sh"
        cases = {
            "unquoted-variable": (
                "OUTPUT_DIR=$TMP/\\\n_workspace/repo-support/audit\n"
            ),
            "unquoted-absolute": (
                "OUTPUT_DIR=/tmp/\\\n" + "_workspace/repo-" + "support/audit\n"
            ),
            "double-quoted-traversal": (
                'OUTPUT_DIR="$REPO_ROOT/../\\\n_workspace/repo-support/audit"\n'
            ),
            "single-quoted-no-continuation": (
                "OUTPUT_DIR='$REPO_ROOT/\\\n_workspace/repo-support/audit'\n"
            ),
        }
        for case_name, content in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                path = root / relative
                path.parent.mkdir(parents=True)
                path.write_text(content, encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(relative, result.stdout + result.stderr)

    def test_shell_continuation_allows_exact_registered_prefix(self) -> None:
        relative = "scripts/qa/generate-sbom.sh"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / relative
            path.parent.mkdir(parents=True)
            path.write_text(
                "OUTPUT_DIR=$REPO_ROOT/\\\n_workspace/repo-support/audit\n",
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_open_shell_quotes_reject_multiline_non_owner_literals(self) -> None:
        relative = "scripts/qa/generate-sbom.sh"
        cases = {
            "double-quoted": ('OUTPUT_DIR="$TMP/\n_workspace/repo-support/audit"\n'),
            "single-quoted": ("OUTPUT_DIR='/tmp/\n_workspace/repo-support/audit'\n"),
            "backtick-dynamic": (
                "OUTPUT_DIR=`printf '/tmp/\n_workspace/repo-support/audit'`\n"
            ),
        }
        for case_name, content in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                path = root / relative
                path.parent.mkdir(parents=True)
                path.write_text(content, encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(relative, result.stdout + result.stderr)

    def test_unquoted_independent_shell_lines_are_not_concatenated(self) -> None:
        relative = "scripts/qa/generate-sbom.sh"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / relative
            path.parent.mkdir(parents=True)
            path.write_text(
                'PREFIX="$REPO_ROOT/"\nOUTPUT_DIR="_workspace/repo-support/audit"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_quoted_shell_path_prefix_policy_allows_exact_roles(self) -> None:
        cases = (
            (
                "scripts/qa/generate-sbom.sh",
                'OUTPUT_DIR="$REPO_ROOT/_workspace/repo-support/audit"\n',
            ),
            (
                "scripts/setup/lib/bootstrap-documents.sh",
                'PATTERN="*/_workspace/*"\n',
            ),
            (
                ".github/workflows/release-template-pr.yml",
                'verification: "bash scripts/ws.sh release-prep --output-dir '
                '_workspace/repo-support/previews/release-template"\n',
            ),
        )
        for relative, content in cases:
            with (
                self.subTest(relative=relative),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                path = root / relative
                path.parent.mkdir(parents=True)
                path.write_text(content, encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_delimited_prose_punctuation_preserves_registered_path(self) -> None:
        relative = "scripts/qa/generate-sbom.sh"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / relative
            path.parent.mkdir(parents=True)
            path.write_text(
                'OUTPUT_DIR="_workspace/repo-support/audit"\n'
                "# Keep `_workspace/repo-support/audit`, then publish.\n",
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_python_output_contract_rejects_keyword_and_ambiguous_open_writes(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "keyword-write": 'open(file="tracked-output", mode="w")\n',
            "keyword-append": 'open(file="tracked-output", mode="a")\n',
            "keyword-reordered": 'open(mode="w", file="tracked-output")\n',
            "keyword-dynamic-mode": (
                'MODE = get_mode()\nopen(file="tracked-output", mode=MODE)\n'
            ),
            "positional-dynamic-mode": (
                'MODE = get_mode()\nopen("tracked-output", mode=MODE)\n'
            ),
            "ambiguous-file-binding": (
                'open(OUT_DIR / "safe.json", file="tracked-output", mode="w")\n'
            ),
        }
        for case_name, sink_source in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{sink_source}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_tracks_structural_generator_consumers(
        self,
    ) -> None:
        events: list[str] = []

        def mark(label: str, value: object) -> object:
            events.append(label)
            return value

        runtime_source = (
            "value, = (mark('unpack-body', 1) for _ in "
            "mark('unpack-first', [0]))\n"
            "mark('needle', 2) not in (mark('membership-body', 1) for _ in "
            "mark('membership-first', [0]))\n"
        )
        exec(
            compile(runtime_source, "<structural-generator-consumers>", "exec"),
            {"mark": mark},
        )
        self.assertEqual(
            [
                "unpack-first",
                "unpack-body",
                "needle",
                "membership-first",
                "membership-body",
            ],
            events,
        )

        bad = "(OUT_DIR := Path('tracked-output'))"
        cases = {
            "tuple-unpack": (
                f"(value,) = ({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "extended-unpack": (
                f"first, *rest = ({bad} for _ in [0, 1])\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "membership-in": (
                f"Path('missing') in ({bad} for _ in [0])\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "membership-not-in": (
                f"Path('missing') not in ({bad} for _ in [0])\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "membership-chain-stops-before-restore": (
                "CANONICAL = OUT_DIR\n"
                f"Path('missing') in ({bad} for _ in [0]) == "
                "(OUT_DIR := CANONICAL)\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "plain-generator-binding-stays-lazy": (
                f"lazy = ({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                False,
            ),
            "ordinary-comparison-does-not-consume": (
                f"({bad} for _ in [0]) == ({bad} for _ in [0])\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "membership-body-restores-before-comparison-completes": (
                "CANONICAL = OUT_DIR\n"
                "Path('missing') not in "
                "(((OUT_DIR := Path('tracked-output')), "
                "(OUT_DIR := CANONICAL), Path('other'))[-1] for _ in [0])\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "unpack-target-runs-after-consumption": (
                "CANONICAL = OUT_DIR\n"
                "HOLDER = {}\n"
                f"HOLDER[(OUT_DIR := CANONICAL)], = ({bad} for _ in [0])\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
        }
        for case_name, (source, rejected) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(source, rejected=rejected)

    def test_python_output_contract_rejects_nested_and_ambiguous_scope_sinks(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "with-body": (
                "with managed_context():\n"
                '    TARGET = Path("tracked-output")\n'
                '    TARGET.write_text("{}")\n'
            ),
            "try-body": (
                "try:\n"
                '    Path("tracked-output").write_text("{}")\n'
                "except OSError:\n"
                "    pass\n"
            ),
            "unknown-branch-merge": (
                'TARGET = OUT_DIR / "safe.json"\n'
                "if runtime_condition():\n"
                '    TARGET = OUT_DIR / "other-safe.json"\n'
                "else:\n"
                '    TARGET = Path("tracked-output")\n'
                'TARGET.write_text("{}")\n'
            ),
            "parameter-shadow": (
                'def write_report(OUT_DIR):\n    OUT_DIR.write_text("{}")\n'
            ),
            "safe-then-unresolved": (
                'TARGET = OUT_DIR / "safe.json"\n'
                "TARGET = transform_output_path(TARGET)\n"
                'TARGET.write_text("{}")\n'
            ),
        }
        for case_name, sink_source in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{sink_source}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
