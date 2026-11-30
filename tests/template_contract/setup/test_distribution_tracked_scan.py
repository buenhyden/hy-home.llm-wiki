"""In a Git checkout, the strict scan reads only files the release carries."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/validation"))
import workspace_distribution  # noqa: E402

HOME = "/" + "home/maintainer/"


class TrackedScanTests(unittest.TestCase):
    def test_ignored_cache_is_skipped_and_carried_files_are_scanned(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
            (root / "__pycache__").mkdir()
            (root / "__pycache__/x.pyc").write_bytes(f"{HOME}cache".encode())
            self.assertEqual(
                [], workspace_distribution._maintainer_content_errors(root)
            )
            memory = root / "data/memory.sqlite3"
            memory.parent.mkdir()
            memory.write_bytes(b"")
            self.assertEqual(
                ["Shared-memory runtime path in release skeleton: data/memory.sqlite3"],
                workspace_distribution._maintainer_content_errors(root),
            )
            memory.unlink()
            for name in ("tracked.txt", "untracked.txt"):
                with self.subTest(name=name):
                    path = root / name
                    path.write_text(f"cd {HOME}repo\n", encoding="utf-8")
                    if name == "tracked.txt":
                        subprocess.run(["git", "add", name], cwd=root, check=True)
                    errors = workspace_distribution._maintainer_content_errors(root)
                    self.assertEqual(
                        [f"Absolute home path in release skeleton: {name}"], errors
                    )
                    subprocess.run(
                        ["git", "rm", "-q", "--cached", "--ignore-unmatch", name],
                        cwd=root,
                        check=True,
                    )
                    path.unlink()


if __name__ == "__main__":
    unittest.main()
