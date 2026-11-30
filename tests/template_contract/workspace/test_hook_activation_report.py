"""Contract tests for the report-only Git hook activation section.

The prerequisite report must expose whether repository hooks actually receive
events. `core.hooksPath` can divert every hook to a directory outside this
repository, in which case `.git/hooks/**` is inert and the declared enforcement
point never runs locally. The report must say so, and it must never install,
enable, disable, or rewrite hook state to find out.
"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[3]
SETUP_SCRIPT = ROOT / "scripts/setup/setup-environment.sh"

# The smallest tree the reporter runs against: it resolves its own root through
# git and sources one helper. Copying only these keeps each hook disposition
# reachable without a second copy of the template.
FIXTURE_FILES = (
    "scripts/lib/stack-discovery.sh",
    "scripts/setup/setup-environment.sh",
    ".project-template.json",
    # The reporter reads the hook types to observe from this file. Without it
    # the fixture would exercise only the `pre-commit` type and could not show
    # a declared stage going unobserved, which is the defect these cases exist
    # to catch.
    ".pre-commit-config.yaml",
)


def declared_hook_types() -> tuple[str, ...]:
    """Return the hook types a bare `pre-commit install` produces."""

    import re

    text = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    match = re.search(r"^default_install_hook_types:\s*\[(.*)\]", text, re.MULTILINE)
    if match is None:
        return ("pre-commit",)
    return tuple(part.strip() for part in match.group(1).split(",") if part.strip())


def install_fake_hooks(root: Path, *hook_types: str) -> None:
    """Place inert executables so a disposition can be chosen, not inherited."""

    for hook_type in hook_types:
        hook = root / ".git/hooks" / hook_type
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        hook.chmod(0o755)


def build_reporter_fixture(directory: str, *, hooks_path: str | None) -> Path:
    """Create a repository whose hook disposition is chosen, not inherited.

    `core.hooksPath` is always written locally. A developer's global value
    would otherwise decide which branch the reporter takes, and the case under
    test would depend on the machine running it.
    """

    root = Path(directory) / "repo"
    root.mkdir()
    for relative in FIXTURE_FILES:
        source = ROOT / relative
        if not source.is_file():
            continue
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        target.chmod(source.stat().st_mode)
    subprocess.run(["git", "init", "-q", "."], cwd=root, check=True)
    resolved = hooks_path or str(root / ".git/hooks")
    subprocess.run(
        ["git", "config", "--local", "core.hooksPath", resolved],
        cwd=root,
        check=True,
    )
    return root


def run_setup(
    cwd: Path, *, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SETUP_SCRIPT)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=False
    )


class HookActivationReportTest(unittest.TestCase):
    def test_report_declares_current_hook_dispositions(self) -> None:
        result = run_setup(ROOT)
        self.assertIn("[ Git hook activation ]", result.stdout)
        self.assertRegex(
            result.stdout,
            r"hook directory: (inside this repository|outside this repository|unresolved)",
        )
        self.assertRegex(result.stdout, r"pre-commit hook: (installed|absent)")
        self.assertIn("report-only", result.stdout)
        self.assertIn("CI is where the checks are guaranteed to run", result.stdout)
        self.assertIn("Running is not blocking", result.stdout)
        self.assertRegex(
            result.stdout,
            r"repository hook script references: "
            r"(all resolve|none present|not inspected|unresolved: )",
        )

    def test_report_mutates_no_hook_or_git_configuration(self) -> None:
        before_status = git(ROOT, "status", "--porcelain=v1").stdout
        before_hookspath = git(ROOT, "config", "--get", "core.hooksPath").stdout
        hooks_dir = ROOT / ".git" / "hooks"
        before_hooks = (
            sorted(p.name for p in hooks_dir.iterdir()) if hooks_dir.is_dir() else []
        )

        run_setup(ROOT)

        self.assertEqual(before_status, git(ROOT, "status", "--porcelain=v1").stdout)
        self.assertEqual(
            before_hookspath, git(ROOT, "config", "--get", "core.hooksPath").stdout
        )
        after_hooks = (
            sorted(p.name for p in hooks_dir.iterdir()) if hooks_dir.is_dir() else []
        )
        self.assertEqual(before_hooks, after_hooks)

    def test_a_diverted_directory_is_not_told_to_run_pre_commit_install(self) -> None:
        """`pre-commit install` refuses while `core.hooksPath` holds any value.

        It refuses even for a path pointing back at this repository, so the
        obvious instruction sends exactly the reader who needs it to an error
        rather than to a working hook. The report names what that reader can
        actually do instead.
        """

        with tempfile.TemporaryDirectory() as directory:
            elsewhere = Path(directory) / "diverted"
            elsewhere.mkdir()
            root = build_reporter_fixture(directory, hooks_path=str(elsewhere))
            report = run_setup(root).stdout

        self.assertIn("hook directory: outside this repository", report)
        self.assertIn("refuses while core.hooksPath is set", report)
        self.assertNotIn("To activate: run 'pre-commit install'", report)
        self.assertIn("git config --local --unset-all core.hooksPath", report)

    def test_global_hook_diversion_gets_global_scope_advice(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            elsewhere = Path(directory) / "diverted"
            elsewhere.mkdir()
            root = build_reporter_fixture(directory, hooks_path=str(elsewhere))
            git(root, "config", "--local", "--unset-all", "core.hooksPath")
            global_config = Path(directory) / "global.gitconfig"
            subprocess.run(
                [
                    "git",
                    "config",
                    "--file",
                    str(global_config),
                    "core.hooksPath",
                    str(elsewhere),
                ],
                check=True,
            )
            report = run_setup(
                root,
                env={
                    **os.environ,
                    "GIT_CONFIG_GLOBAL": str(global_config),
                    "GIT_CONFIG_NOSYSTEM": "1",
                },
            ).stdout

        self.assertIn("git config --global --unset-all core.hooksPath", report)

    def test_other_scope_hook_diversions_get_neutral_advice(self) -> None:
        for scope in ("system", "worktree", "command"):
            with self.subTest(scope=scope), tempfile.TemporaryDirectory() as directory:
                elsewhere = Path(directory) / "diverted"
                elsewhere.mkdir()
                root = build_reporter_fixture(directory, hooks_path=str(elsewhere))
                git(root, "config", "--local", "--unset-all", "core.hooksPath")
                environment = {**os.environ}
                if scope == "command":
                    environment.update(
                        {
                            "GIT_CONFIG_COUNT": "1",
                            "GIT_CONFIG_KEY_0": "core.hooksPath",
                            "GIT_CONFIG_VALUE_0": str(elsewhere),
                        }
                    )
                elif scope == "worktree":
                    git(root, "config", "extensions.worktreeConfig", "true")
                    git(root, "config", "--worktree", "core.hooksPath", str(elsewhere))
                else:
                    system_config = Path(directory) / "system.gitconfig"
                    subprocess.run(
                        [
                            "git",
                            "config",
                            "--file",
                            str(system_config),
                            "core.hooksPath",
                            str(elsewhere),
                        ],
                        check=True,
                    )
                    environment.update(
                        {
                            "GIT_CONFIG_SYSTEM": str(system_config),
                            "GIT_CONFIG_GLOBAL": "/dev/null",
                        }
                    )
                report = run_setup(root, env=environment).stdout

                self.assertIn(f"{scope}-scoped core.hooksPath", report)
                self.assertNotIn(
                    "git config --global --unset-all core.hooksPath", report
                )
                self.assertNotIn(
                    "git config --local --unset-all core.hooksPath", report
                )

    def test_a_repository_local_directory_is_told_how_to_install(self) -> None:
        """The refusal above is the diverted case, not advice withheld."""

        with tempfile.TemporaryDirectory() as directory:
            root = build_reporter_fixture(directory, hooks_path=None)
            report = run_setup(root).stdout

        self.assertIn("hook directory: inside this repository", report)
        self.assertIn("pre-commit hook: absent", report)
        self.assertIn("To activate: run 'pre-commit install'", report)

    def test_an_installed_hook_is_offered_no_activation_step(self) -> None:
        """Advice for a state the reader is already in is noise."""

        types = declared_hook_types()
        with tempfile.TemporaryDirectory() as directory:
            root = build_reporter_fixture(directory, hooks_path=None)
            install_fake_hooks(root, *types)
            report = run_setup(root).stdout

        for hook_type in types:
            with self.subTest(hook_type=hook_type):
                self.assertIn(f"{hook_type} hook: installed", report)
        self.assertNotIn("To activate:", report)

    def test_every_declared_hook_type_is_reported_not_only_the_first(self) -> None:
        """A declared stage with no installed hook must not read as covered.

        The message check was staged at `commit-msg` and correct while no
        `commit-msg` hook existed to run it. The report said the enforcement
        point was installed, because it observed the `pre-commit` type alone,
        so commits carried unvalidated messages under a green line.
        """

        types = declared_hook_types()
        self.assertIn("commit-msg", types)
        others = tuple(name for name in types if name != "pre-commit")

        with tempfile.TemporaryDirectory() as directory:
            root = build_reporter_fixture(directory, hooks_path=None)
            install_fake_hooks(root, "pre-commit")
            report = run_setup(root).stdout

        self.assertIn("pre-commit hook: installed", report)
        for hook_type in others:
            with self.subTest(hook_type=hook_type):
                self.assertIn(f"{hook_type} hook: absent", report)
        self.assertIn("To activate:", report)

    def test_every_disposition_names_a_route_needing_no_git_configuration(self) -> None:
        """Both activation routes change developer-owned configuration.

        A reader who will not change it still needs a way to see the same
        drift before committing, and the claim is bounded so the profile is
        not read as the hook set it does not replace.
        """

        with tempfile.TemporaryDirectory() as directory:
            elsewhere = Path(directory) / "diverted"
            elsewhere.mkdir()
            for hooks_path in (str(elsewhere), None):
                root = build_reporter_fixture(
                    tempfile.mkdtemp(dir=directory), hooks_path=hooks_path
                )
                report = run_setup(root).stdout
                with self.subTest(hooks_path=hooks_path):
                    self.assertIn("ws.sh validate --profile fast", report)
                    self.assertIn("It is not the hook set", report)

    def test_diverted_hook_content_is_not_disclosed_or_executed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            diverted = Path(directory) / "private-hooks"
            diverted.mkdir()
            executed = Path(directory) / "hook-executed"
            marker = "private-hook-sentinel-for-report-test"
            hook = diverted / "pre-commit"
            hook.write_text(
                f"#!/bin/sh\n# {marker}\ntouch '{executed}'\n",
                encoding="utf-8",
            )
            hook.chmod(0o700)
            root = build_reporter_fixture(directory, hooks_path=str(diverted))

            result = run_setup(root)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("hook directory: outside this repository", result.stdout)
            self.assertNotIn(marker, result.stdout + result.stderr)
            self.assertFalse(executed.exists())


if __name__ == "__main__":
    unittest.main()
