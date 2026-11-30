"""Exercise the local Git message exception boundary and shared semantics."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HOOK = ROOT / "scripts/validation/commit_message_exceptions.py"


class CommitMessageExceptionTests(unittest.TestCase):
    def check_message(self, message: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory(prefix="commit-msg-qa-") as directory:
            path = Path(directory) / "COMMIT_EDITMSG"
            path.write_text(message, encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(HOOK), str(path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )

    def test_git_generated_merge_and_revert_messages_pass(self) -> None:
        accepted = (
            "Merge pull request #12 from owner/topic\n\nfeat: add feature\n",
            "Merge branch 'topic'\n",
            'Revert "fix: add guard"\n\nThis reverts commit ' + "a" * 40 + ".\n",
        )
        for message in accepted:
            with self.subTest(message=message):
                result = self.check_message(message)
                self.assertEqual(0, result.returncode, result.stderr)

    def test_git_generated_revert_preserves_quotes_in_original_subject(self) -> None:
        with tempfile.TemporaryDirectory(prefix="quoted-revert-qa-") as directory:
            repository = Path(directory)

            def git(*arguments: str) -> bytes:
                return subprocess.run(
                    ["git", *arguments],
                    cwd=repository,
                    check=True,
                    capture_output=True,
                ).stdout

            git("init", "-q")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            document = repository / "file.txt"
            document.write_text("base\n", encoding="utf-8")
            git("add", "file.txt")
            git("commit", "-qm", "chore: initialize")
            document.write_text("new\n", encoding="utf-8")
            git("add", "file.txt")
            git("commit", "-qm", 'fix: handle "quoted" values')
            git("revert", "--no-edit", "HEAD")
            message = git("show", "-s", "--format=%B", "HEAD").decode("utf-8")

        self.assertIn('Revert "fix: handle "quoted" values"\n\n', message)
        self.assertIn("This reverts commit ", message)
        result = self.check_message(message)
        self.assertEqual(0, result.returncode, result.stderr)

    def test_spoofed_exception_prefixes_fail(self) -> None:
        for message in ("Merge nonsense\n", "Revert nonsense\n", "Merge\n", "Revert\n"):
            with self.subTest(message=message):
                result = self.check_message(message)
                self.assertNotEqual(0, result.returncode, result.stderr)

    def test_native_comment_filter_cannot_hide_spoofed_prefix(self) -> None:
        # Commitizen removes initial comment lines before checking prefixes.
        for message in (
            "# Git comment\nMerge nonsense\n",
            "# Git comment\nRevert nonsense\n",
        ):
            with self.subTest(message=message):
                result = self.check_message(message)
                self.assertNotEqual(0, result.returncode, result.stderr)

        valid = "# Git comment\nMerge branch 'topic'\n"
        result = self.check_message(valid)
        self.assertEqual(0, result.returncode, result.stderr)

    def test_native_scissor_excludes_editor_tail(self) -> None:
        generated = (
            'Revert "fix: old behavior"\n\nThis reverts commit '
            + "a" * 40
            + ".\n# ------------------------ >8 ------------------------\n"
            + "Merge nonsense\n"
        )
        result = self.check_message(generated)
        self.assertEqual(0, result.returncode, result.stderr)

    def test_native_whitespace_trim_cannot_hide_spoofed_prefix(self) -> None:
        for message in (
            "\nMerge nonsense\n",
            "  Revert nonsense\n",
            "# Git comment\n\nMerge nonsense\n",
        ):
            with self.subTest(message=message):
                result = self.check_message(message)
                self.assertNotEqual(0, result.returncode, result.stderr)

        valid = "\n Merge branch 'topic' \n"
        result = self.check_message(valid)
        self.assertEqual(0, result.returncode, result.stderr)

    def test_ordinary_conventional_message_is_left_to_native_commitizen(self) -> None:
        for message in ("fix: add guard\n", "fix: \n", "unknown: Add guard\n"):
            with self.subTest(message=message):
                result = self.check_message(message)
                self.assertEqual(0, result.returncode, result.stderr)

    def test_mixed_case_conventional_revert_is_not_a_generated_exception(self) -> None:
        for message in (
            "Revert: restore previous behavior\n",
            "Revert(api): restore previous behavior\n",
            "Revert!: restore previous behavior\n",
        ):
            with self.subTest(message=message):
                result = self.check_message(message)
                self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotEqual(0, self.check_message("Revert nonsense\n").returncode)


if __name__ == "__main__":
    unittest.main()
