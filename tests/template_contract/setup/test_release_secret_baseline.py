"""A release preview may discard findings only for files it really omits."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from scripts.lib.detect_secrets_policy import (
    DETECT_SECRETS_FILTERS,
    DETECT_SECRETS_PLUGINS,
    DETECT_SECRETS_VERSION,
    validate_baseline_contract,
)
from scripts.lib.release_secret_baseline import project_release_secret_baseline


OMITTED_DOCUMENT = "docs/03.specs/0001-example/tasks/tsk-0001-complete.md"


def _run_git(root: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True)


def _baseline(path: str = OMITTED_DOCUMENT) -> dict[str, object]:
    return {
        "version": DETECT_SECRETS_VERSION,
        "plugins_used": sorted(
            (copy.deepcopy(value) for value in DETECT_SECRETS_PLUGINS.values()),
            key=lambda value: value["name"],
        ),
        "filters_used": sorted(
            (copy.deepcopy(value) for value in DETECT_SECRETS_FILTERS.values()),
            key=lambda value: value["path"],
        ),
        "results": {
            path: [
                {
                    "type": "Hex High Entropy String",
                    "filename": path,
                    "hashed_secret": "a" * 40,
                    "is_verified": False,
                    "line_number": 3,
                    "is_secret": False,
                }
            ]
        },
        "generated_at": "2026-01-01T00:00:00Z",
    }


class ReleaseSecretBaselineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        container = Path(self.directory.name)
        self.source = container / "source"
        self.preview = container / "preview"
        self.source.mkdir()
        self.preview.mkdir()
        document = self.source / OMITTED_DOCUMENT
        document.parent.mkdir(parents=True)
        document.write_text("# Completed example\n", encoding="utf-8")
        self.source_baseline = self.source / ".secrets.baseline"
        self.preview_baseline = self.preview / ".secrets.baseline"
        self.source_baseline.write_text(
            json.dumps(_baseline()) + "\n", encoding="utf-8"
        )
        shutil.copyfile(self.source_baseline, self.preview_baseline)
        _run_git(self.source, "init", "-q")
        _run_git(self.source, "add", ".secrets.baseline", OMITTED_DOCUMENT)

    def project(self, omissions: set[str] | None = None) -> int:
        return project_release_secret_baseline(
            self.source,
            self.preview,
            {OMITTED_DOCUMENT} if omissions is None else omissions,
        )

    def test_only_tracked_omitted_nonsecret_results_are_removed(self) -> None:
        original = self.source_baseline.read_bytes()

        self.assertEqual(1, self.project())

        projected = json.loads(self.preview_baseline.read_text(encoding="utf-8"))
        self.assertEqual({}, projected["results"])
        self.assertEqual([], validate_baseline_contract(projected))
        self.assertEqual(original, self.source_baseline.read_bytes())

    def test_hardlinked_preview_does_not_mutate_source_baseline(self) -> None:
        original = self.source_baseline.read_bytes()
        self.preview_baseline.unlink()
        os.link(self.source_baseline, self.preview_baseline)

        self.assertEqual(1, self.project())

        self.assertEqual(original, self.source_baseline.read_bytes())
        projected = json.loads(self.preview_baseline.read_text(encoding="utf-8"))
        self.assertEqual({}, projected["results"])

    def test_retained_result_cannot_be_projected_away(self) -> None:
        retained = self.preview / OMITTED_DOCUMENT
        retained.parent.mkdir(parents=True)
        retained.write_text("# Still included\n", encoding="utf-8")
        original = self.preview_baseline.read_bytes()

        with self.assertRaises(ValueError):
            self.project()

        self.assertEqual(original, self.preview_baseline.read_bytes())

    def test_unlisted_result_cannot_be_projected_away(self) -> None:
        original = self.preview_baseline.read_bytes()

        with self.assertRaises(ValueError):
            self.project(set())

        self.assertEqual(original, self.preview_baseline.read_bytes())

    def test_unsafe_omission_path_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.project({"../outside.md"})

    def test_symlinked_source_result_path_is_rejected(self) -> None:
        document = self.source / OMITTED_DOCUMENT
        document.unlink()
        document.symlink_to(self.source_baseline)
        _run_git(self.source, "add", OMITTED_DOCUMENT)

        with self.assertRaises(ValueError):
            self.project()

    def test_secret_result_is_not_treated_as_nonsecret_false_positive(self) -> None:
        payload = _baseline()
        payload["results"][OMITTED_DOCUMENT][0]["is_secret"] = True
        self.source_baseline.write_text(json.dumps(payload) + "\n", encoding="utf-8")
        shutil.copyfile(self.source_baseline, self.preview_baseline)

        with self.assertRaises(ValueError):
            self.project()

    def test_malformed_result_and_config_drift_are_rejected(self) -> None:
        for change in ("record", "configuration"):
            with self.subTest(change=change):
                payload = _baseline()
                if change == "record":
                    del payload["results"][OMITTED_DOCUMENT][0]["filename"]
                else:
                    payload["plugins_used"].pop()
                self.source_baseline.write_text(
                    json.dumps(payload) + "\n", encoding="utf-8"
                )
                shutil.copyfile(self.source_baseline, self.preview_baseline)

                with self.assertRaises(ValueError):
                    self.project()


if __name__ == "__main__":
    unittest.main()
