"""Release projection admission checks against a disposable, real Git history."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.lib import release_projection as projection
from scripts.lib.release_projection import prove_release_projection
from scripts.validation.transitions import validate_transitions

SOURCE = Path(__file__).resolve().parents[3]


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=root, text=True, stderr=subprocess.PIPE
    ).strip()


class ReleaseProjectionTests(unittest.TestCase):
    """The candidate has main's HEAD and dev's fully staged source tree."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="release-projection-qa-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "candidate"
        subprocess.run(
            ["git", "clone", "--shared", "-q", str(SOURCE), str(self.root)],
            check=True,
            stderr=subprocess.PIPE,
        )
        self.main = git(SOURCE, "rev-parse", "origin/main")
        self.source = git(SOURCE, "rev-parse", "origin/dev")
        git(self.root, "update-ref", "refs/remotes/origin/main", self.main)
        git(self.root, "update-ref", "refs/remotes/origin/dev", self.source)
        git(self.root, "checkout", "-q", "-B", "release/qa-projection", self.main)
        git(
            self.root,
            "restore",
            "--source",
            self.source,
            "--staged",
            "--worktree",
            ":/",
        )
        self.preview = Path(self.temporary.name) / "preview"
        self.preview.mkdir()
        for item in git(self.root, "ls-files", "-z").split("\0"):
            if not item:
                continue
            source = self.root / item
            target = self.preview / item
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_symlink():
                target.symlink_to(os.readlink(source))
            elif source.is_file():
                shutil.copy2(source, target)
        self.generator = patch(
            "scripts.lib.release_projection._generate_preview",
            return_value=self.preview,
        )
        self.generator.start()
        self.addCleanup(self.generator.stop)

    def assert_rejected(self) -> None:
        result = prove_release_projection(self.root, self.source)
        self.assertFalse(result.valid, result)

    def test_exact_generated_index_is_admitted(self) -> None:
        result = prove_release_projection(self.root, self.source)
        self.assertTrue(result.valid, result)

    def test_forged_source_oid_is_rejected(self) -> None:
        self.assertFalse(prove_release_projection(self.root, self.main).valid)
        self.assertFalse(prove_release_projection(self.root, "not-an-oid").valid)
        git(self.root, "update-ref", "refs/remotes/origin/dev", self.main)
        self.assert_rejected()

    def test_release_claims_cannot_override_wrong_source(self) -> None:
        with patch.dict(
            os.environ,
            {
                "PROJECT_TEMPLATE_RELEASE_SOURCE": self.main,
                "PROJECT_TEMPLATE_RELEASE_RECEIPT": "approved",
                "PROJECT_TEMPLATE_RELEASE_BODY": "generated preview verified",
            },
        ):
            self.assertEqual(1, validate_transitions(self.root))

    def test_non_main_head_and_wrong_branch_are_rejected(self) -> None:
        git(self.root, "commit", "-qm", "candidate", "--allow-empty")
        self.assert_rejected()
        git(self.root, "reset", "--hard", "-q", self.main)
        git(self.root, "checkout", "-q", "-B", "feature/qa-projection")
        self.assert_rejected()

    def test_missing_extra_or_modified_staged_content_is_rejected(self) -> None:
        relative = "README.md"
        original = (self.root / relative).read_bytes()
        (self.root / relative).write_bytes(original + b"\nforged\n")
        git(self.root, "add", relative)
        self.assert_rejected()
        git(
            self.root,
            "restore",
            "--source",
            self.source,
            "--staged",
            "--worktree",
            relative,
        )
        (self.root / "unwanted-extra.txt").write_text("extra", encoding="utf-8")
        git(self.root, "add", "unwanted-extra.txt")
        self.assert_rejected()

    def test_unstaged_tracked_change_is_rejected(self) -> None:
        with (self.root / "README.md").open("ab") as stream:
            stream.write(b"\nunstaged\n")
        self.assert_rejected()

    def test_skip_worktree_flag_cannot_hide_changed_bytes(self) -> None:
        git(self.root, "update-index", "--skip-worktree", "README.md")
        with (self.root / "README.md").open("ab") as stream:
            stream.write(b"\nhidden change\n")
        self.assertEqual("", git(self.root, "diff", "--name-only"))
        self.assert_rejected()

    def test_git_environment_redirect_to_another_checkout_is_rejected(self) -> None:
        with patch.dict(
            os.environ,
            {
                "GIT_DIR": git(SOURCE, "rev-parse", "--absolute-git-dir"),
                "GIT_WORK_TREE": str(SOURCE),
            },
        ):
            self.assert_rejected()

    def test_foreign_index_file_is_rejected(self) -> None:
        foreign = Path(self.temporary.name) / "foreign.index"
        shutil.copy2(self.root / ".git/index", foreign)
        with patch.dict(os.environ, {"GIT_INDEX_FILE": str(foreign)}):
            self.assert_rejected()

    def test_untracked_extra_is_rejected(self) -> None:
        (self.root / "stray.txt").write_text("stray", encoding="utf-8")
        self.assert_rejected()

    def test_staged_mode_change_is_rejected(self) -> None:
        oid = git(self.root, "hash-object", "-w", "README.md")
        git(self.root, "update-index", "--cacheinfo", f"100755,{oid},README.md")
        self.assert_rejected()

    def test_unexpected_staged_cache_is_rejected(self) -> None:
        cache = self.root / "__pycache__/noise.pyc"
        cache.parent.mkdir()
        cache.write_bytes(b"unexpected bytecode")
        git(self.root, "add", "-f", "__pycache__/noise.pyc")
        self.assert_rejected()

    def test_preview_symlink_does_not_match_regular_index_entry(self) -> None:
        (self.preview / "README.md").unlink()
        (self.preview / "README.md").symlink_to("docs/README.md")
        self.assert_rejected()

    def test_shallow_history_is_rejected(self) -> None:
        shallow = self.root / git(self.root, "rev-parse", "--git-path", "shallow")
        shallow.write_text(self.source + "\n", encoding="ascii")
        self.assert_rejected()

    def test_stopped_generation_five_main_is_rejected(self) -> None:
        git(self.root, "reset", "--hard", "-q", self.main)
        registry = self.root / "docs/99.templates/registry.json"
        data = json.loads(registry.read_text(encoding="utf-8"))
        data["schema_version"] = "5.0.0"
        registry.write_text(json.dumps(data), encoding="utf-8")
        git(self.root, "add", "docs/99.templates/registry.json")
        git(
            self.root,
            "-c",
            "user.name=QA",
            "-c",
            "user.email=qa@example.test",
            "commit",
            "-qm",
            "stopped generation five main",
        )
        git(
            self.root,
            "update-ref",
            "refs/remotes/origin/main",
            git(self.root, "rev-parse", "HEAD"),
        )
        git(
            self.root,
            "restore",
            "--source",
            self.source,
            "--staged",
            "--worktree",
            ":/",
        )
        self.assert_rejected()

    def test_failed_regeneration_is_rejected(self) -> None:
        with patch(
            "scripts.lib.release_projection._generate_preview",
            side_effect=RuntimeError("preview failed"),
        ):
            self.assert_rejected()

    def test_absent_source_input_keeps_ordinary_transition_rejection(self) -> None:
        with patch.dict(os.environ):
            os.environ.pop("PROJECT_TEMPLATE_RELEASE_SOURCE", None)
            self.assertEqual(1, validate_transitions(self.root))

    def test_disposable_clone_does_not_change_original_checkout(self) -> None:
        before = (
            git(SOURCE, "rev-parse", "HEAD"),
            git(SOURCE, "show-ref"),
            git(SOURCE, "ls-files", "-s"),
            git(SOURCE, "worktree", "list", "--porcelain"),
            git(SOURCE, "status", "--porcelain"),
        )
        self.assertTrue(prove_release_projection(self.root, self.source).valid)
        after = (
            git(SOURCE, "rev-parse", "HEAD"),
            git(SOURCE, "show-ref"),
            git(SOURCE, "ls-files", "-s"),
            git(SOURCE, "worktree", "list", "--porcelain"),
            git(SOURCE, "status", "--porcelain"),
        )
        self.assertEqual(before, after)

    def test_linked_worktree_hook_environment_keeps_original_unchanged(self) -> None:
        linked = Path(self.temporary.name) / "linked-release"
        git(
            self.root,
            "worktree",
            "add",
            "-q",
            "-b",
            "release/qa-linked",
            str(linked),
            self.main,
        )
        git(linked, "restore", "--source", self.source, "--staged", "--worktree", ":/")
        before = (
            git(SOURCE, "rev-parse", "HEAD"),
            git(SOURCE, "show-ref"),
            git(SOURCE, "ls-files", "-s"),
            git(SOURCE, "worktree", "list", "--porcelain"),
            git(linked, "rev-parse", "HEAD"),
            git(linked, "ls-files", "-s"),
            git(linked, "status", "--porcelain"),
            git(linked, "worktree", "list", "--porcelain"),
        )
        environment = {
            "GIT_DIR": git(linked, "rev-parse", "--absolute-git-dir"),
            "GIT_WORK_TREE": str(linked),
            "GIT_INDEX_FILE": git(linked, "rev-parse", "--git-path", "index"),
        }
        with patch.dict(os.environ, environment):
            result = prove_release_projection(linked, self.source)
        self.assertTrue(result.valid, result)
        after = (
            git(SOURCE, "rev-parse", "HEAD"),
            git(SOURCE, "show-ref"),
            git(SOURCE, "ls-files", "-s"),
            git(SOURCE, "worktree", "list", "--porcelain"),
            git(linked, "rev-parse", "HEAD"),
            git(linked, "ls-files", "-s"),
            git(linked, "status", "--porcelain"),
            git(linked, "worktree", "list", "--porcelain"),
        )
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()


class ReleaseProjectionPrimitiveBoundaryTests(unittest.TestCase):
    def test_candidate_git_reads_ignore_replace_objects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            git(root, "config", "user.name", "QA")
            git(root, "config", "user.email", "qa@example.invalid")
            artifact = root / "artifact.txt"
            artifact.write_text("original\n", encoding="utf-8")
            git(root, "add", "artifact.txt")
            git(root, "commit", "-qm", "original")
            original = git(root, "rev-parse", "HEAD")
            artifact.write_text("replacement\n", encoding="utf-8")
            git(root, "add", "artifact.txt")
            git(root, "commit", "-qm", "replacement")
            replacement = git(root, "rev-parse", "HEAD")
            git(root, "replace", original, replacement)
            self.assertEqual(
                b"original\n",
                projection._git(root, "show", f"{original}:artifact.txt"),
            )

    def test_generator_uses_pinned_preview_and_isolated_environment(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            with (
                patch.dict(
                    os.environ,
                    {"GIT_DIR": "/tmp/forged", "PROJECT_TEMPLATE_ROOT": "/tmp/forged"},
                ),
                patch.object(projection, "_command", return_value=b"") as command,
            ):
                preview = projection._generate_preview(source, "a" * 40)
            self.assertEqual(
                source / "_workspace/repo-support/previews/release-template", preview
            )
            args = command.call_args
            self.assertEqual("release-prep", args.args[3])
            self.assertIn("--changelog-ref", args.args)
            self.assertEqual(
                "a" * 40, args.args[args.args.index("--changelog-ref") + 1]
            )
            self.assertEqual("1", args.kwargs["env"]["PYTHONDONTWRITEBYTECODE"])
            self.assertNotIn("GIT_DIR", args.kwargs["env"])
            self.assertNotIn("PROJECT_TEMPLATE_ROOT", args.kwargs["env"])

    def test_missing_and_special_generated_entries_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(projection._ProofError):
                projection._preview_tree(root / "missing")
            fifo = root / "unexpected.fifo"
            os.mkfifo(fifo)
            with self.assertRaises(projection._ProofError):
                projection._preview_tree(root)
            fifo.unlink()
            (root / "target").write_bytes(b"target")
            (root / "alias").symlink_to("target")
            entries = projection._preview_tree(root)
            self.assertEqual((0o120000, b"target"), entries["alias"])

    def test_unavailable_and_failed_command_are_rejected(self) -> None:
        with (
            patch.object(projection.subprocess, "run", side_effect=OSError("missing")),
            self.assertRaises(projection._ProofError),
        ):
            projection._command(Path("/tmp"), "unavailable")
        failed = subprocess.CompletedProcess([], 1, stdout=b"", stderr=b"bad command")
        with (
            patch.object(projection.subprocess, "run", return_value=failed),
            self.assertRaises(projection._ProofError),
        ):
            projection._command(Path("/tmp"), "false")

    def test_malformed_unsupported_and_invalid_registry_are_rejected(self) -> None:
        with (
            patch.object(projection, "_git", return_value=b"bad json"),
            self.assertRaises(projection._ProofError),
        ):
            projection._generation(Path("/tmp"), "0" * 40, historical=True)
        with (
            patch.object(
                projection, "_git", return_value=b'{"schema_version":"5.0.0"}'
            ),
            self.assertRaises(projection._ProofError),
        ):
            projection._generation(Path("/tmp"), "0" * 40, historical=True)
        with (
            patch.object(
                projection, "_git", return_value=b'{"schema_version":"6.0.0"}'
            ),
            patch.object(
                projection, "_parse_registry_text", return_value=(None, ["invalid"])
            ),
            self.assertRaises(projection._ProofError),
        ):
            projection._generation(Path("/tmp"), "0" * 40, historical=False)
