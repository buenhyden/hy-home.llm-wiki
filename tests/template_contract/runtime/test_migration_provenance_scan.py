#!/usr/bin/env python3
"""Public migration fingerprints admit exact values, preserving seeded detection."""

from __future__ import annotations
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
from tests.template_contract.support.profile_migration_support import (
    retained_migration_row,
)


class MigrationProvenanceScanTests(unittest.TestCase):
    def scan(self, key, value):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copyfile(ROOT / ".secrets.baseline", root / ".secrets.baseline")
            (root / "provenance.json").write_text(json.dumps({key: value}) + "\n")
            result = subprocess.run(
                [
                    "detect-secrets-hook",
                    "--baseline",
                    ".secrets.baseline",
                    "provenance.json",
                ],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            # Detector output contains no need-to-retain synthetic value.
            return result.returncode

    def values(self):
        row = retained_migration_row()
        return {key: row[key] for key in ("source_revision", "source_profile_hash")}

    def test_exact_verified_public_provenance_is_admitted(self):
        for key, value in self.values().items():
            with self.subTest(key=key):
                self.assertEqual(0, self.scan(key, value))

    def test_seeded_literal_in_each_provenance_position_is_detected(self):
        seed = hashlib.sha256(b"P02 seeded literal detection preservation").hexdigest()
        for key, public in self.values().items():
            with self.subTest(key=key):
                self.assertEqual(1, self.scan(key, seed[: len(public)]))
                changed = ("a" if public[0] != "a" else "b") + public[1:]
                self.assertEqual(1, self.scan(key, changed))
                self.assertEqual(1, self.scan(key, public + seed[:8]))

    def test_baseline_remains_without_result_allowlisting(self):
        from scripts.lib.detect_secrets_policy import validate_baseline_contract

        baseline = json.loads((ROOT / ".secrets.baseline").read_text())
        self.assertEqual({}, baseline["results"])
        self.assertFalse(validate_baseline_contract(baseline))

    def test_policy_source_has_no_line_allowlist_and_detects_seeded_literal(self):
        policy = (ROOT / "scripts/lib/detect_secrets_policy.py").read_text()
        self.assertNotIn("pragma: allowlist secret", policy)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copyfile(ROOT / ".secrets.baseline", root / ".secrets.baseline")
            seed = hashlib.sha256(
                b"P02 policy source seeded detector proof"
            ).hexdigest()
            public = next(iter(self.values().values()))
            (root / "policy.py").write_text(
                "PROVENANCE_PATTERN = " + repr(public) + " + " + repr(seed) + "\n"
            )
            result = subprocess.run(
                ["detect-secrets-hook", "--baseline", ".secrets.baseline", "policy.py"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(1, result.returncode)
