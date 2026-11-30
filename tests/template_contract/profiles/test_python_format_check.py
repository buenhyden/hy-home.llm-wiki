#!/usr/bin/env python3
"""Verify the read-only Python format member detects drift and skips honestly."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import json
import unittest
from unittest.mock import patch

from tests.template_contract.support.profile_support import *  # noqa: F401,F403

MEMBER = "python-format-check"

PRE_COMMIT = ROOT / ".pre-commit-config.yaml"

# Run the member in its own interpreter. `_run_command` hands the child this
# process's stdout, so an in-process call would write past a captured buffer and
# the assertion would read an empty string rather than the diagnostic.
RUNNER = """
import sys
sys.path.insert(0, "scripts/validation")
import profiles

with open("/dev/null", "rb") as devnull:
    raise SystemExit(profiles.run_member(sys.argv[1], root=__import__(
        "pathlib").Path(sys.argv[2]), stdin=devnull))
"""

# Ruff rewrites both lines: the mapping gains canonical spacing and the string
# gains the configured quote style. The file is otherwise valid Python, so a
# failure here is the formatter's verdict and never a parse error.
MISFORMATTED = "value = {  'key':1 }\n"
FORMATTED = 'value = {"key": 1}\n'

RUFF_CONFIG = 'line-length = 88\n\n[format]\nquote-style = "double"\n'


class PythonFormatCheckTests(unittest.TestCase):
    """Bind the member to the drift it is supposed to report."""

    def test_changed_profile_refuses_unresolvable_pinned_ruff(self) -> None:
        profiles = profile_owner()
        with (
            patch.object(profiles.shutil, "which", return_value="/usr/bin/ruff"),
            patch.object(profiles, "_pinned_ruff_version", return_value="0.16.6"),
            patch.object(profiles, "_local_ruff_version", return_value="0.14.14"),
            patch.object(profiles, "_pinned_ruff_command", return_value=None),
        ):
            self.assertEqual(
                1,
                profiles.check_selected_prerequisites(("python-format-check",)),
            )

    def _run(self, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-c", RUNNER, MEMBER, str(root)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def _isolated_root(self, directory: str, body: str) -> Path:
        root = Path(directory)
        (root / ".ruff.toml").write_text(RUFF_CONFIG, encoding="utf-8")
        (root / "subject.py").write_text(body, encoding="utf-8")
        return root

    def test_a_deliberately_misformatted_file_fails_the_member(self) -> None:
        """The member reports the defect that reached `dev` unreported.

        Without this the member could be reduced to a command that always
        succeeds and every other case here would still pass.
        """

        if shutil.which("ruff") is None:
            self.skipTest("ruff is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = self._isolated_root(directory, MISFORMATTED)
            result = self._run(root)
            self.assertNotEqual(0, result.returncode)
            self.assertIn("subject.py", result.stdout + result.stderr)

    def test_the_member_leaves_the_subject_unchanged(self) -> None:
        """`ws validate` reports formatting and never performs it."""

        if shutil.which("ruff") is None:
            self.skipTest("ruff is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = self._isolated_root(directory, MISFORMATTED)
            self._run(root)
            self.assertEqual(
                MISFORMATTED, (root / "subject.py").read_text(encoding="utf-8")
            )

    def test_a_formatted_subject_passes(self) -> None:
        """The failure above is the drift, not the fixture or the invocation."""

        if shutil.which("ruff") is None:
            self.skipTest("ruff is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = self._isolated_root(directory, FORMATTED)
            self.assertEqual(0, self._run(root).returncode)

    def test_a_missing_ruff_is_reported_rather_than_counted_as_a_pass(self) -> None:
        """An absent formatter is an unavailable check, not a clean tree.

        The member returns zero so an optional local tool cannot fail the
        profile, which is only honest while the run also names it as a check
        that did not run.
        """

        owner = profile_owner()
        with tempfile.TemporaryDirectory() as directory:
            empty = Path(directory) / "bin"
            empty.mkdir()
            with mock.patch.dict(os.environ, {"PATH": str(empty)}, clear=False):
                self.assertIsNone(shutil.which("ruff"))
                unexecuted = owner._unexecuted_members(owner.PROFILES["full"])
        reported = {name: reason for name, _, reason in unexecuted}
        self.assertIn(MEMBER, reported)
        self.assertIn("ruff", reported[MEMBER])

    def test_the_member_belongs_to_every_profile_that_reads_a_tree(self) -> None:
        """`task` asks about documents; the other three read the working tree.

        `fast` is the pre-commit path, so a formatter verdict has to be
        available before a commit rather than only in the profile a reviewer
        runs afterwards.
        """

        owner = profile_owner()
        for profile in ("fast", "full", "release"):
            with self.subTest(profile=profile):
                self.assertIn(MEMBER, owner.PROFILES[profile])
        self.assertNotIn(MEMBER, owner.PROFILES["task"])

    def test_the_pre_commit_entry_point_reaches_the_member(self) -> None:
        """Commit validation uses the stage-aware changed selector."""

        entry = re.search(
            r"id: validate-docs-schema\n.*?entry: (.+)",
            PRE_COMMIT.read_text("utf-8"),
            re.S,
        )
        if entry is None:
            self.fail("the validate-docs-schema hook declares no entry")
        self.assertIn(
            "--profile changed --base HEAD --stage commit", entry.group(1).strip()
        )
        self.assertIn(MEMBER, profile_owner().PROFILES["full"])


# A stub reports a version this member must read and runs no formatter, so the
# two versions under test are chosen rather than whatever the host installed.
RUFF_STUB = """#!/bin/sh
if [ "$1" = "--version" ]; then
  echo "ruff {version}"
  exit 0
fi
exit 0
"""

PINNED_CONFIG = """repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v{version}
    hooks:
      - id: ruff-format
"""


class PythonFormatCheckPinTests(unittest.TestCase):
    """Name the split between the reporter here and the enforcing hook."""

    def _root(self, directory: str, *, pinned: str) -> tuple[Path, Path]:
        root = Path(directory)
        (root / ".ruff.toml").write_text(RUFF_CONFIG, encoding="utf-8")
        (root / "subject.py").write_text(FORMATTED, encoding="utf-8")
        (root / ".pre-commit-config.yaml").write_text(
            PINNED_CONFIG.format(version=pinned), encoding="utf-8"
        )
        stub_dir = root / "stub"
        stub_dir.mkdir()
        return root, stub_dir

    def _stub_ruff(self, stub_dir: Path, version: str) -> None:
        binary = stub_dir / "ruff"
        binary.write_text(RUFF_STUB.format(version=version), encoding="utf-8")
        binary.chmod(0o755)

    def _stub_uvx(self, stub_dir: Path, version: str, *, verdict: int = 0) -> None:
        """A launcher that serves the pinned version without a network fetch."""

        binary = stub_dir / "uvx"
        binary.write_text(
            "#!/bin/sh\n"
            'case "$2" in\n'
            f'  --version) echo "ruff {version}"; exit 0 ;;\n'
            f"esac\nexit {verdict}\n",
            encoding="utf-8",
        )
        binary.chmod(0o755)

    def _stub_failing_ruff(self, stub_dir: Path, version: str) -> None:
        """A stub whose format verdict fails, to prove the verdict is unused."""

        # Only the trailing verdict fails. `--version` must still answer, or
        # the split this proves would never be detected in the first place.
        script = RUFF_STUB.format(version=version).rsplit("exit 0", 1)
        binary = stub_dir / "ruff"
        binary.write_text("exit 1".join(script), encoding="utf-8")
        binary.chmod(0o755)

    def _path(self, stub_dir: Path, *, isolated: bool) -> str:
        """Isolated runs see only the stubs, so no host launcher can answer."""

        if isolated:
            return str(stub_dir)
        return f"{stub_dir}{os.pathsep}{os.environ['PATH']}"

    def _run(
        self, root: Path, stub_dir: Path, *, isolated: bool = False
    ) -> subprocess.CompletedProcess[str]:
        environment = {
            **os.environ,
            "PATH": self._path(stub_dir, isolated=isolated),
        }
        return subprocess.run(
            [sys.executable, "-c", RUNNER, MEMBER, str(root)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            env=environment,
        )

    def test_a_version_split_from_the_enforcing_hook_is_named(self) -> None:
        """The reporter promised the verdict of a hook it does not run.

        This member exists to report the formatter verdict the pinned
        `ruff-format` hook enforces, and it reports the verdict of whatever
        `ruff` the host happens to have. Ruff changes formatting between
        releases, so the two can disagree, and nothing said so.
        """

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir = self._root(directory, pinned="0.14.14")
            self._stub_ruff(stub_dir, "9.9.9")
            output = self._run(root, stub_dir, isolated=True)
            combined = output.stdout + output.stderr
            self.assertIn("0.14.14", combined)
            self.assertIn("9.9.9", combined)

    def test_a_matching_version_is_not_reported_as_a_split(self) -> None:
        """The warning above is the drift, not a line printed unconditionally."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir = self._root(directory, pinned="9.9.9")
            self._stub_ruff(stub_dir, "9.9.9")
            output = self._run(root, stub_dir)
            self.assertNotIn("9.9.9", output.stdout + output.stderr)

    def test_the_pinned_version_is_read_rather_than_carried_here(self) -> None:
        """A second copy of the pin would drift from the enforcement point."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir = self._root(directory, pinned="1.2.3")
            self._stub_ruff(stub_dir, "9.9.9")
            output = self._run(root, stub_dir)
            combined = output.stdout + output.stderr
            self.assertIn("1.2.3", combined)

    def test_an_unreadable_pin_still_reports_the_formatter_verdict(self) -> None:
        """A missing pin degrades the note, never the check that matters."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir = self._root(directory, pinned="0.14.14")
            (root / ".pre-commit-config.yaml").write_text(
                "{not: valid: yaml", encoding="utf-8"
            )
            self._stub_ruff(stub_dir, "9.9.9")
            self.assertEqual(0, self._run(root, stub_dir).returncode)

    def test_a_split_version_does_not_return_its_own_verdict(self) -> None:
        """A different Ruff cannot answer the question this member asks.

        Ruff 0.16.6 reformatted a file that the pinned 0.14.14 hook accepts, so
        `--profile fast` failed locally while the enforcement point passed. The
        member reported an unpinned tool's verdict as the enforced one. It now
        declines to answer and names the command that does.
        """

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir = self._root(directory, pinned="0.14.14")
            self._stub_failing_ruff(stub_dir, "9.9.9")
            output = self._run(root, stub_dir, isolated=True)
            combined = output.stdout + output.stderr
            self.assertEqual(0, output.returncode, combined)
            self.assertIn("0.14.14", combined)
            self.assertIn("9.9.9", combined)
            self.assertIn("pre-commit run ruff-format", combined)

    def test_a_matching_version_still_returns_the_formatter_verdict(self) -> None:
        """Declining on a split must not turn the member into a no-op."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir = self._root(directory, pinned="9.9.9")
            self._stub_failing_ruff(stub_dir, "9.9.9")
            self.assertEqual(1, self._run(root, stub_dir).returncode)

    def test_a_split_version_is_reported_as_a_check_that_did_not_run(self) -> None:
        """Declining to answer is a skip, and a skip is not a pass.

        `quality-standards.md` says a skipped or unavailable check is not a
        pass, and the profile reporter names those. Returning 0 without
        appearing there would have hidden the skip inside a clean run.
        """

        reporter = (
            "import sys, json;"
            'sys.path.insert(0, "scripts/validation");'
            "import profiles, pathlib;"
            "print(json.dumps(profiles._unexecuted_members("
            '("python-format-check",), root=pathlib.Path(sys.argv[1]))))'
        )
        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir = self._root(directory, pinned="0.14.14")
            self._stub_ruff(stub_dir, "9.9.9")
            output = subprocess.run(
                [sys.executable, "-c", reporter, str(root)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
                env={**os.environ, "PATH": self._path(stub_dir, isolated=True)},
            )
            self.assertEqual(0, output.returncode, output.stderr)
            reported = json.loads(output.stdout)
            self.assertEqual(1, len(reported), reported)
            member, outcome, reason = reported[0]
            self.assertEqual("python-format-check", member)
            self.assertEqual("unavailable", outcome)
            self.assertIn("0.14.14", reason)
            self.assertIn("9.9.9", reason)

    def test_a_split_version_runs_the_pinned_formatter(self) -> None:
        """The member reports the pinned verdict rather than declining.

        Declining was honest but left the local run without a formatting
        verdict at all. When the host Ruff is not the pinned one, the pinned
        one is fetched by the launcher and answers instead, so the reported
        verdict is the enforced verdict.
        """

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir = self._root(directory, pinned="0.14.14")
            self._stub_failing_ruff(stub_dir, "9.9.9")
            self._stub_uvx(stub_dir, "0.14.14", verdict=1)
            # The host stub would also fail, so the exit code alone cannot tell
            # them apart; the absence of the decline notice is what does.
            output = self._run(root, stub_dir)
            self.assertEqual(1, output.returncode)
            self.assertNotIn(
                "pre-commit run ruff-format", output.stdout + output.stderr
            )

    def test_the_pinned_formatter_verdict_can_pass(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir = self._root(directory, pinned="0.14.14")
            self._stub_failing_ruff(stub_dir, "9.9.9")
            self._stub_uvx(stub_dir, "0.14.14", verdict=0)
            self.assertEqual(0, self._run(root, stub_dir).returncode)

    def test_a_launcher_that_cannot_serve_the_pin_declines(self) -> None:
        """A wrong or unavailable pinned build must not be read as a verdict."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir = self._root(directory, pinned="0.14.14")
            self._stub_failing_ruff(stub_dir, "9.9.9")
            self._stub_uvx(stub_dir, "7.7.7")
            output = self._run(root, stub_dir)
            combined = output.stdout + output.stderr
            self.assertEqual(0, output.returncode, combined)
            self.assertIn("pre-commit run ruff-format", combined)

    def test_the_repository_pin_is_the_one_this_member_names(self) -> None:
        """The check is bound to the real enforcement point, not only a fixture."""

        pinned = profile_owner()._pinned_ruff_version(ROOT)
        self.assertIsNotNone(pinned, "no ruff-format pin was read")
        self.assertRegex(pinned, r"^[0-9]+\.[0-9]+")
        self.assertIn(f"rev: v{pinned}", PRE_COMMIT.read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
