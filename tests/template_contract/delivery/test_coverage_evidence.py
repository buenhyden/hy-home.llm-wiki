#!/usr/bin/env python3
"""Require measured coverage against the project's explicit threshold."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CHECK = ROOT / ".github/checks/check-coverage.sh"


class CoverageEvidenceTests(unittest.TestCase):
    def run_check(
        self,
        evidence: str | None,
        *,
        active: bool = True,
        threshold: str | None = "90",
    ) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            helper = root / "scripts/lib/stack-discovery.sh"
            helper.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / "scripts/lib/stack-discovery.sh", helper)
            if active:
                (root / "package.json").write_text("{}\n", encoding="utf-8")
            report = root / "coverage.xml"
            if evidence is not None:
                report.write_text(evidence, encoding="utf-8")
            environment = {**os.environ}
            environment.pop("MIN_COVERAGE", None)
            environment.pop("COVERAGE_THRESHOLD", None)
            if threshold is not None:
                environment["COVERAGE_THRESHOLD"] = threshold
            return subprocess.run(
                ["bash", str(CHECK), str(report)],
                cwd=root,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )

    def assert_failure(self, result: subprocess.CompletedProcess[str], message: str):
        output = result.stdout + result.stderr
        self.assertEqual(1, result.returncode, output)
        self.assertIn(f"QUALITY CHECK FAILED: {message}", output)
        self.assertNotIn("QUALITY CHECK PASSED", output)

    def test_missing_artifact_skips_only_without_an_active_stack(self) -> None:
        absent = self.run_check(None, active=False)
        self.assertEqual(0, absent.returncode, absent.stdout + absent.stderr)
        self.assertIn(
            "QUALITY CHECK SKIPPED: no active stack manifest found", absent.stdout
        )
        self.assertNotIn("QUALITY CHECK PASSED", absent.stdout)
        active = self.run_check(None)
        self.assert_failure(active, "mandatory coverage report")

    def test_no_stack_needs_no_configured_threshold(self) -> None:
        absent = self.run_check(None, active=False, threshold=None)
        self.assertEqual(0, absent.returncode, absent.stdout + absent.stderr)
        self.assertIn(
            "QUALITY CHECK SKIPPED: no active stack manifest found", absent.stdout
        )
        self.assertNotIn("QUALITY CHECK PASSED", absent.stdout)

    def test_active_stack_requires_an_explicit_threshold(self) -> None:
        evidence = '<coverage line-rate="0.9" lines-valid="10" lines-covered="9"/>'
        self.assert_failure(
            self.run_check(evidence, threshold=None),
            "COVERAGE_THRESHOLD must be configured for an active stack.",
        )

    def test_xml_and_lcov_measured_lines_pass_with_or_without_a_stack(self) -> None:
        reports = (
            '<coverage line-rate="0.9" lines-valid="10" lines-covered="9"/>',
            "TN:\nSF:application.py\nLF:10\nLH:9\nend_of_record\n",
        )
        self.assertTrue(reports)
        for active in (False, True):
            for evidence in reports:
                with self.subTest(active=active, evidence=evidence):
                    result = self.run_check(evidence, active=active)
                    self.assertEqual(
                        0, result.returncode, result.stdout + result.stderr
                    )
                    self.assertIn("Actual Coverage:   90.00%", result.stdout)
                    self.assertIn("QUALITY CHECK PASSED", result.stdout)

    def test_invalid_xml_evidence_fails_even_without_an_active_stack(self) -> None:
        cases = {
            '<coverage line-rate="nan" lines-valid="10" lines-covered="9"/>': "XML line-rate must be finite and within 0..1.",
            '<coverage line-rate="inf" lines-valid="10" lines-covered="9"/>': "XML line-rate must be finite and within 0..1.",
            '<coverage line-rate="1.1" lines-valid="10" lines-covered="9"/>': "XML line-rate must be finite and within 0..1.",
            '<coverage line-rate="-0.1" lines-valid="10" lines-covered="9"/>': "XML line-rate must be finite and within 0..1.",
            '<coverage line-rate="1" lines-valid="0" lines-covered="0"/>': "XML lines-valid must be a positive integer.",
            '<coverage line-rate="1"/>': "XML lines-valid must be a positive integer.",
            '<coverage line-rate="1" lines-valid="10" lines-covered="11"/>': "XML lines-covered must be between zero and lines-valid.",
            '<coverage line-rate="1" lines-valid="10" lines-covered="-1"/>': "XML lines-covered must be between zero and lines-valid.",
            '<coverage line-rate="1" lines-valid="nan" lines-covered="0"/>': "XML lines-valid must be a positive integer.",
            "<coverage>\nLF:10\nLH:10\n": "coverage XML is malformed.",
        }
        self.assertTrue(cases)
        for active in (False, True):
            for evidence, diagnostic in cases.items():
                with self.subTest(active=active, evidence=evidence):
                    self.assert_failure(
                        self.run_check(evidence, active=active), diagnostic
                    )

    def test_invalid_lcov_and_rate_only_summaries_are_rejected(self) -> None:
        cases = {
            "LF:0\nLH:0\n": "LCOV must contain a positive number of measured lines.",
            "LF:10\nLH:11\n": "LCOV line counts must satisfy 0 <= LH <= LF.",
            "LF:10\n": "each LCOV record must contain one LF and one LH count.",
            "LF:10\nLH:nan\n": "LCOV line counts must be nonnegative integers.",
            "LF:10\nLH:9\nLH:1\n": "each LCOV record must contain one LF and one LH count.",
            "Lines: 100%\n": "coverage evidence must be measured XML or LCOV.",
            "": "coverage evidence must be measured XML or LCOV.",
        }
        self.assertTrue(cases)
        for evidence, diagnostic in cases.items():
            with self.subTest(evidence=evidence):
                self.assert_failure(self.run_check(evidence), diagnostic)

    def test_threshold_uses_measured_counts_without_display_rounding(self) -> None:
        reports = (
            '<coverage line-rate="0.89999" lines-valid="100000" lines-covered="89999"/>',
            "LF:100000\nLH:89999\n",
        )
        for evidence in reports:
            with self.subTest(evidence=evidence):
                self.assert_failure(
                    self.run_check(evidence),
                    "Code coverage is below the 90% minimum threshold.",
                )

    def test_project_can_set_a_threshold_below_ninety(self) -> None:
        evidence = '<coverage line-rate="0.8" lines-valid="10" lines-covered="8"/>'
        passing = self.run_check(evidence, threshold="80")
        self.assertEqual(0, passing.returncode, passing.stdout + passing.stderr)
        self.assertIn("QUALITY CHECK PASSED", passing.stdout)
        self.assert_failure(
            self.run_check(evidence, threshold="81"),
            "Code coverage is below the 81% minimum threshold.",
        )

    def test_lcov_records_are_validated_before_aggregation(self) -> None:
        evidence = "LF:10\nLH:11\nend_of_record\nLF:10\nLH:7\nend_of_record\n"
        self.assert_failure(
            self.run_check(evidence), "LCOV line counts must satisfy 0 <= LH <= LF."
        )
        valid = self.run_check("LF:10\nLH:8\nend_of_record\nLF:10\nLH:10\n")
        self.assertEqual(0, valid.returncode, valid.stdout + valid.stderr)
        self.assertIn("Actual Coverage:   90.00%", valid.stdout)

    def test_lcov_source_record_without_counts_is_not_discarded(self) -> None:
        evidence = (
            "SF:covered.py\nLF:10\nLH:10\nend_of_record\n"
            "SF:missing.py\nDA:1,0\nend_of_record\n"
        )
        self.assert_failure(
            self.run_check(evidence),
            "each LCOV record must contain one LF and one LH count.",
        )

    def test_invalid_threshold_cannot_disable_the_threshold(self) -> None:
        evidence = '<coverage line-rate="0.9" lines-valid="10" lines-covered="9"/>'
        for threshold in ("nan", "NaN", "inf", "-inf", "-1", "101", "invalid", ""):
            with self.subTest(threshold=threshold):
                self.assert_failure(
                    self.run_check(evidence, threshold=threshold),
                    "coverage threshold must be finite and within 0..100.",
                )

    def test_threshold_range_accepts_zero_and_one_hundred(self) -> None:
        evidence = '<coverage line-rate="0" lines-valid="10" lines-covered="0"/>'
        zero = self.run_check(evidence, threshold="0")
        self.assertEqual(0, zero.returncode, zero.stdout + zero.stderr)
        perfect = '<coverage line-rate="1" lines-valid="10" lines-covered="10"/>'
        hundred = self.run_check(perfect, threshold="100")
        self.assertEqual(0, hundred.returncode, hundred.stdout + hundred.stderr)


if __name__ == "__main__":
    unittest.main()
