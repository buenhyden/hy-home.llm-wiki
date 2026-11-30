"""The distribution boundary delegates retired-root inspection once."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.validation import workspace_distribution as distribution


class DistributionAuthorityOnceTests(unittest.TestCase):
    def test_changelog_requires_a_version_section_and_source_provenance(self) -> None:
        canonical = (
            "# Changelog\n\n"
            "## [v1.2.3] - 2026-10-07\n"
            f"<!-- release-source: {'a' * 40}; previous-tag: none -->\n"
            "\n- Release note\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CHANGELOG.md"
            self.assertIn("cannot be read", distribution._changelog_errors(path)[0])
            path.write_text(canonical, encoding="utf-8")
            self.assertEqual([], distribution._changelog_errors(path))
            cases = (
                ("# Other\n\n", "canonical heading"),
                ("# Changelog\n\n\n", "versioned release section"),
                (
                    canonical.replace("## [v1.2.3]", "Text\n## [v1.2.3]"),
                    "content before",
                ),
                (canonical.replace("## [v1.2.3]", "## [v1.2.3.4]"), "invalid version"),
                (
                    canonical.replace("release-source:", "unknown-source:"),
                    "source provenance",
                ),
            )
            for content, diagnostic in cases:
                with self.subTest(diagnostic=diagnostic):
                    path.write_text(content, encoding="utf-8")
                    self.assertTrue(
                        any(
                            diagnostic in issue
                            for issue in distribution._changelog_errors(path)
                        )
                    )

    def test_retired_root_is_rejected_after_one_authority_scan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".project-template.json").write_text(
                '{"schema_version":1,"workspace_mode":"template",'
                '"project_name":"Project-Template"}',
                encoding="utf-8",
            )
            authority = root / ".agents"
            authority.mkdir()
            (authority / "README.md").write_text("# Authority\n", encoding="utf-8")
            for name in (
                "evaluations",
                "governance",
                "knowledge",
                "prompts",
                "roles",
                "skills",
            ):
                (authority / name).mkdir()
            retired = root / "docs/00.agent-governance"
            retired.mkdir(parents=True)
            runtime_scan = sys.modules[
                distribution.validate_common_authority.__module__
            ]
            scan = runtime_scan.retired_governance_descendants
            output = io.StringIO()
            with (
                mock.patch.dict(
                    distribution.os.environ, PROJECT_TEMPLATE_ROOT=str(root)
                ),
                mock.patch.object(
                    distribution,
                    "retired_governance_descendants",
                    wraps=scan,
                    create=True,
                ) as direct,
                mock.patch.object(
                    runtime_scan, "retired_governance_descendants", wraps=scan
                ) as delegated,
                contextlib.redirect_stdout(output),
            ):
                status = distribution._template_distribution("strict")

        self.assertEqual(1, status)
        self.assertIn("docs/00.agent-governance", output.getvalue())
        self.assertEqual(1, direct.call_count + delegated.call_count)


if __name__ == "__main__":
    unittest.main()
