"""A retained blob at an exact commit is read from Git once per process."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.lib import archive_history, archive_invocation

READS = {"ls-tree", "show", "cat-file"}
PRESENT = archive_invocation._blob_present


def _commit(root: Path, text: str) -> str:
    (root / "note.md").write_text(text, encoding="utf-8")
    for command in (
        ["git", "add", "note.md"],
        [
            "git",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.test",
            "commit",
            "-qm",
            text,
        ],
    ):
        subprocess.run(command, cwd=root, check=True, capture_output=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


class RevisionReadCacheTests(unittest.TestCase):
    def test_exact_commit_reads_once_and_moving_refs_are_not_cached(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            first = _commit(root, "first\n")
            reads: list[str] = []
            original = subprocess.run

            def counting(args, *rest, **kwargs):
                if isinstance(args, list) and args[:1] == ["git"] and args[1] in READS:
                    reads.append(args[1])
                return original(args, *rest, **kwargs)

            def present(*args):
                reads.append("present")
                return PRESENT(*args)

            with (
                mock.patch.object(archive_invocation.subprocess, "run", counting),
                mock.patch.object(archive_invocation, "_blob_present", present),
            ):
                for _ in range(3):
                    self.assertEqual(
                        "first\n",
                        archive_history.revision_regular_text(root, first, "note.md"),
                    )
                # one ls-tree and one show, then a presence check on each reuse
                self.assertEqual(["ls-tree", "show", "present", "present"], reads)
                self.assertEqual(
                    "first\n",
                    archive_history.revision_regular_text(root, "HEAD", "note.md"),
                )
                _commit(root, "second\n")
                self.assertEqual(
                    "second\n",
                    archive_history.revision_regular_text(root, "HEAD", "note.md"),
                )
                self.assertEqual(8, len(reads))  # a moving ref is read every time
                self.assertEqual(
                    "first\n",
                    archive_history.revision_regular_text(root, first, "note.md"),
                )
                self.assertEqual("present", reads[-1])
                self.assertEqual(9, len(reads))


if __name__ == "__main__":
    unittest.main()
