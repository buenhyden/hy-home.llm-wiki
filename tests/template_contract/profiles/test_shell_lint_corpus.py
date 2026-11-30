#!/usr/bin/env python3
"""Every governed shell file reaches the linter that owns shell defects."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.profile_support import *  # noqa: F401,F403

MEMBER = "shell-lint"

PRE_COMMIT = ROOT / ".pre-commit-config.yaml"

# Run the member in its own interpreter for the same reason the format-check
# member is run that way: `_run_command` hands the child this process's stdout.
RUNNER = """
import sys
sys.path.insert(0, "scripts/validation")
import profiles

with open("/dev/null", "rb") as devnull:
    raise SystemExit(profiles.run_member(sys.argv[1], root=__import__(
        "pathlib").Path(sys.argv[2]), stdin=devnull))
"""

# `$fooo` is undefined while `foo` is set, so ShellCheck reports SC2154 and
# SC2034 on any file it actually opens. A file that reaches the linter fails;
# a file the corpus never selected passes silently, which is the defect.
BAD_SCRIPT = '#!/usr/bin/env bash\nfoo=1\necho "$fooo"\n'
GOOD_SCRIPT = '#!/usr/bin/env bash\nfoo=1\necho "$foo"\n'


def _tracked_shell_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "*.sh"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in result.stdout.splitlines() if line.strip()]


class ShellLintCorpusTests(unittest.TestCase):
    """Bind the selected corpus to the shell files the repository tracks."""

    def _run(self, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-c", RUNNER, MEMBER, str(root)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def _isolated_root(self, directory: str, placements: dict[str, str]) -> Path:
        """Create every selected root so `find` has each path to walk."""

        root = Path(directory)
        for relative in profile_owner().SHELL_LINT_ROOTS:
            (root / relative).mkdir(parents=True, exist_ok=True)
        for relative, body in placements.items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")
        return root

    def test_every_tracked_shell_file_is_inside_a_selected_root(self) -> None:
        """The alarm for a shell file added where the linter does not look.

        The roots were kept by hand and `.codex/` was absent, so a script
        stored there was excluded from `pre-commit` by the provider path
        exclusion and never selected here either. Nothing reported it.
        """

        roots = profile_owner().SHELL_LINT_ROOTS
        tracked = _tracked_shell_files()
        self.assertTrue(tracked, "the repository tracks no shell files to check")
        unreachable = [path for path in tracked if not path.startswith(tuple(roots))]
        self.assertEqual(
            [],
            unreachable,
            f"tracked shell files outside {roots}: {unreachable}",
        )

    def test_a_provider_script_reaches_the_linter(self) -> None:
        """`.codex/` is selected in fact, not only listed in the constant."""

        if shutil.which("shellcheck") is None:
            self.skipTest("shellcheck is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = self._isolated_root(directory, {".codex/probe.sh": BAD_SCRIPT})
            result = self._run(root)
            self.assertNotEqual(0, result.returncode)
            self.assertIn("probe.sh", result.stdout + result.stderr)

    def test_a_clean_provider_script_passes(self) -> None:
        """The failure above is the defect, not the placement or invocation."""

        if shutil.which("shellcheck") is None:
            self.skipTest("shellcheck is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = self._isolated_root(directory, {".codex/probe.sh": GOOD_SCRIPT})
            self.assertEqual(0, self._run(root).returncode)

    def test_an_absent_root_does_not_fail_the_member(self) -> None:
        """A derived project may not carry every provider directory.

        `find` exits non-zero for a path that does not exist, so naming a root
        the workspace removed would report a shell defect that no file has.
        """

        if shutil.which("shellcheck") is None:
            self.skipTest("shellcheck is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "scripts/ok.sh").write_text(GOOD_SCRIPT, encoding="utf-8")
            self.assertEqual(0, self._run(root).returncode)

    def test_this_member_owns_the_whole_provider_corpus(self) -> None:
        """The staged hook sees a commit; this member sees the repository.

        The enforcement point no longer hides the provider roots, so the
        `shellcheck` hook does reach a provider script that a commit touches.
        That is a different observation from this one: the hook reads the staged
        set, and a script nobody is currently editing is never in it. This
        member walks the roots themselves, so it stays the owner of provider
        shell defects and the roots must keep naming those directories.
        """

        excluded = PRE_COMMIT.read_text("utf-8")
        self.assertNotIn(r"\.codex($|/)", excluded)
        self.assertNotIn(r"\.claude($|/)", excluded)
        roots = profile_owner().SHELL_LINT_ROOTS
        self.assertIn(".codex/", roots)
        self.assertIn(".claude/hooks/", roots)


if __name__ == "__main__":
    unittest.main()
