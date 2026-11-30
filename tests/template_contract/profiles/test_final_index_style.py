"""Final commit style checks the staged candidate without changing it."""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/validation"))
import final_index_style  # noqa: E402
import validation_impact  # noqa: E402


class FinalIndexStyleTests(unittest.TestCase):
    def test_staged_inventory_rejects_control_character_path(self) -> None:
        """A malformed staged name cannot be passed to formatter commands."""
        with patch.object(final_index_style, "_git", return_value=b"bad\nname.py\0"):
            with self.assertRaises(validation_impact.ImpactError):
                final_index_style._paths(Path("/synthetic"))

    def test_staged_format_config_checks_unchanged_python_and_json_from_index(
        self,
    ) -> None:
        """A staged shared config widens both formatters to the staged corpus."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repository"
            root.mkdir()
            self.fixture(root)
            (root / "app.py").write_text("x = 1\n")
            (root / "data.json").write_text("{}\n")
            config = root / ".pre-commit-config.yaml"
            config.write_text("baseline\n")
            self.git(root, "add", "app.py", "data.json", ".pre-commit-config.yaml")
            self.git(
                root,
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "-qm",
                "formatter corpus",
            )
            config.write_text("changed config\n")
            self.git(root, "add", ".pre-commit-config.yaml")
            before = (root / ".git/index").read_bytes()
            calls = Path(directory) / "calls.txt"
            tool = Path(directory) / "format-check"
            tool.write_text(
                '#!/bin/sh\nprintf "%s|%s\\n" "$PWD" "$*" >> "$P05_CALLS"\n'
            )
            tool.chmod(0o755)
            with (
                patch.dict(os.environ, {"P05_CALLS": str(calls)}),
                patch.object(
                    final_index_style.profiles,
                    "_pinned_ruff_version",
                    return_value="0.16.6",
                ),
                patch.object(
                    final_index_style.profiles,
                    "_local_ruff_version",
                    return_value="0.16.6",
                ),
                patch.object(
                    final_index_style.profiles,
                    "_pinned_ruff_command",
                    return_value=(str(tool),),
                ),
                patch.object(
                    final_index_style.profiles.validation_prettier,
                    "pinned_binary",
                    return_value=str(tool),
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                status = final_index_style.check(root)
            self.assertEqual(0, status)
            self.assertEqual(before, (root / ".git/index").read_bytes())
            invocations = calls.read_text().splitlines()
            self.assertEqual(2, len(invocations))
            self.assertIn("format --check -- app.py", invocations[0])
            self.assertIn("--check -- data.json", invocations[1])

    def test_prepared_verification_rejects_links_before_outside_read(self) -> None:
        """A tampered candidate cannot make verification read outside its clone."""
        for relative, ancestor in (("notes.txt", False), ("docs/note.txt", True)):
            with (
                self.subTest(relative=relative),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory) / "repository"
                root.mkdir()
                self.fixture(root)
                if ancestor:
                    path = root / relative
                    path.parent.mkdir()
                    path.write_text("staged\n")
                    self.git(root, "add", relative)
                outside = Path(directory) / "outside"
                outside.mkdir()
                outside_file = outside / Path(relative).name
                outside_file.write_text("controlled outside marker\n")
                reads: list[Path] = []
                original_read = Path.read_bytes
                with validation_impact.prepared_index(root) as (candidate, snapshot):
                    destination = snapshot / relative
                    if ancestor:
                        shutil.rmtree(destination.parent)
                        destination.parent.symlink_to(outside, target_is_directory=True)
                    else:
                        destination.unlink()
                        destination.symlink_to(outside_file)

                    def monitored_read(path: Path) -> bytes:
                        if path.resolve() == outside_file:
                            reads.append(path)
                        return original_read(path)

                    with patch.object(Path, "read_bytes", monitored_read):
                        with self.assertRaises(validation_impact.ImpactError):
                            validation_impact.verify_prepared_index(snapshot, candidate)
                self.assertEqual(
                    [], reads, "verification read a controlled outside marker"
                )

    def test_index_snapshot_preserves_staged_blob_bytes_under_eol_attributes(
        self,
    ) -> None:
        """Git checkout conversion cannot change the bytes a style check sees."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = self.fixture(root)
            (root / ".gitattributes").write_text(
                "*.txt text eol=crlf\n", encoding="utf-8"
            )
            path.write_bytes(b"changed\n")
            self.git(root, "add", ".gitattributes", "notes.txt")
            staged_blob = self.git(root, "show", ":notes.txt")
            self.assertEqual(b"changed\n", staged_blob)
            index_before = (root / ".git/index").read_bytes()
            candidate = validation_impact.index_candidate(root)
            with validation_impact.index_snapshot(root, candidate) as snapshot:
                self.assertEqual(staged_blob, (snapshot / "notes.txt").read_bytes())
            self.assertEqual(index_before, (root / ".git/index").read_bytes())

    def test_index_snapshot_retains_exact_remote_tracking_ref(self) -> None:
        """Release checks must see the ref present in the source repository."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            head = self.git(root, "rev-parse", "HEAD").strip()
            for branch in ("main", "dev"):
                self.git(
                    root, "update-ref", f"refs/remotes/origin/{branch}", head.decode()
                )
            source_refs = self.git(
                root,
                "for-each-ref",
                "--format=%(refname):%(objectname)",
                "refs/remotes/origin",
            ).splitlines()
            before = (root / ".git/index").read_bytes()
            candidate = validation_impact.index_candidate(root)
            with validation_impact.index_snapshot(root, candidate) as snapshot:
                snapshot_refs = self.git(
                    snapshot,
                    "for-each-ref",
                    "--format=%(refname):%(objectname)",
                    "refs/remotes/origin",
                ).splitlines()
                self.assertEqual(source_refs, snapshot_refs)
            self.assertEqual(before, (root / ".git/index").read_bytes())

    def git(self, root: Path, *args: str) -> bytes:
        return subprocess.run(
            ["git", *args], cwd=root, check=True, capture_output=True
        ).stdout

    def fixture(self, root: Path) -> Path:
        self.git(root, "init", "-q")
        path = root / "notes.txt"
        path.write_text("baseline\n", encoding="utf-8")
        self.git(root, "add", "notes.txt")
        self.git(
            root,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "-qm",
            "baseline",
        )
        return path

    def test_staged_style_verdict_ignores_unstaged_edits_and_preserves_index(
        self,
    ) -> None:
        """A valid staged candidate remains valid when worktree text is malformed."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = self.fixture(root)
            path.write_text("staged text\n", encoding="utf-8")
            self.git(root, "add", "notes.txt")
            staged = self.git(root, "diff", "--cached", "--binary")
            index_before = (root / ".git/index").read_bytes()
            path.write_text("unstaged trailing space  ", encoding="utf-8")
            before = path.read_bytes()
            with contextlib.redirect_stdout(io.StringIO()):
                status = final_index_style.check(root)
            self.assertEqual(0, status)
            self.assertEqual(staged, self.git(root, "diff", "--cached", "--binary"))
            self.assertEqual(index_before, (root / ".git/index").read_bytes())
            self.assertEqual(before, path.read_bytes())

    def test_staged_bad_style_fails_even_when_worktree_is_fixed(self) -> None:
        """The checker cannot be fooled by a clean unstaged copy."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = self.fixture(root)
            path.write_text("staged trailing space  \n", encoding="utf-8")
            self.git(root, "add", "notes.txt")
            staged = self.git(root, "diff", "--cached", "--binary")
            index_before = (root / ".git/index").read_bytes()
            path.write_text("clean unstaged text\n", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                status = final_index_style.check(root)
            self.assertEqual(1, status)
            self.assertEqual(staged, self.git(root, "diff", "--cached", "--binary"))
            self.assertEqual(index_before, (root / ".git/index").read_bytes())

    def test_staged_python_requires_pinned_formatter(self) -> None:
        """Missing formatter evidence cannot become a style PASS."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            (root / "source.py").write_text("x = 1\n", encoding="utf-8")
            self.git(root, "add", "source.py")
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                status = final_index_style.check(root)
            self.assertEqual(1, status)
            self.assertIn("pinned Ruff", errors.getvalue())

    def test_staged_json_requires_pinned_prettier(self) -> None:
        """A selected JSON format check fails closed when its tool is absent."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            (root / "data.json").write_text("{}\n")
            self.git(root, "add", "data.json")
            before = (root / ".git/index").read_bytes()
            with (
                patch.object(
                    final_index_style.profiles.validation_prettier,
                    "pinned_binary",
                    return_value=None,
                ),
                contextlib.redirect_stderr(io.StringIO()) as errors,
            ):
                status = final_index_style.check(root)
            self.assertEqual(1, status)
            self.assertIn("pinned Prettier", errors.getvalue())
            self.assertEqual(before, (root / ".git/index").read_bytes())

    def test_local_pre_commit_hook_reads_staged_linter_config_after_stash(self) -> None:
        """A local hook must see staged lint inputs, including config files."""
        if shutil.which("pre-commit") is None:
            self.skipTest("pre-commit is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            files = (".yamllint", ".markdownlint-cli2.yaml", ".shellcheckrc")
            (root / "check.py").write_text(
                "from pathlib import Path\n"
                f"assert all(Path(name).read_text() == 'A\\n' for name in {files!r})\n"
            )
            (root / ".pre-commit-config.yaml").write_text(
                "repos:\n- repo: local\n  hooks:\n"
                "  - id: staged-config\n    name: staged-config\n"
                "    entry: python3 check.py\n    language: system\n"
                "    pass_filenames: false\n    always_run: true\n"
            )
            for name in files:
                (root / name).write_text("A\n")
            self.git(root, "add", "check.py", ".pre-commit-config.yaml", *files)
            for name in files:
                (root / name).write_text("B\n")
            result = subprocess.run(
                ["pre-commit", "run"],
                cwd=root,
                capture_output=True,
                text=True,
                env={**os.environ, "PRE_COMMIT_HOME": str(root / "hook-cache")},
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            for name in files:
                self.assertEqual("B\n", (root / name).read_text())

    def test_local_pre_commit_rejects_unstaged_hook_declaration(self) -> None:
        """Pre-commit fails closed before an unstaged hook declaration can run."""
        if shutil.which("pre-commit") is None:
            self.skipTest("pre-commit is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            for marker in ("A", "B"):
                (root / f"check_{marker}.py").write_text(f"print('{marker}-HOOK')\n")
            config = root / ".pre-commit-config.yaml"

            def declaration(marker: str) -> str:
                return (
                    "repos:\n- repo: local\n  hooks:\n"
                    "  - id: declaration\n    name: declaration\n"
                    f"    entry: python3 check_{marker}.py\n"
                    "    language: system\n    pass_filenames: false\n    always_run: true\n"
                    "    verbose: true\n"
                )

            config.write_text(declaration("A"))
            self.git(root, "add", ".pre-commit-config.yaml", "check_A.py", "check_B.py")
            config.write_text(declaration("B"))
            result = subprocess.run(
                ["pre-commit", "run"],
                cwd=root,
                capture_output=True,
                text=True,
                env={**os.environ, "PRE_COMMIT_HOME": str(root / "hook-cache")},
                check=False,
            )
            self.assertNotEqual(0, result.returncode)
            self.assertIn(
                "pre-commit configuration is unstaged", result.stdout + result.stderr
            )
            self.assertNotIn("A-HOOK", result.stdout)
            self.assertNotIn("B-HOOK", result.stdout)


if __name__ == "__main__":
    unittest.main()
