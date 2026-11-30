#!/usr/bin/env python3
"""Contract tests for the governed security validation owner."""

from __future__ import annotations

import contextlib
import io
import json
import os
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SECURITY_OWNER = ROOT / "scripts/validation/security.py"
WORKSPACE_OWNER = ROOT / "scripts/validation/workspace_constants.py"
SHARED_POLICY = ROOT / "scripts/lib/detect_secrets_policy.py"


def load_security() -> dict[str, object]:
    return runpy.run_path(
        str(SECURITY_OWNER),
        run_name="security_contract_under_test",
    )


def copy_secret_policy_fixture(root: Path) -> None:
    """Copy the exception-free governed baseline."""
    shutil.copyfile(ROOT / ".secrets.baseline", root / ".secrets.baseline")


class SecurityOwnerContractTests(unittest.TestCase):
    def test_secret_scanner_has_no_sha_line_bypass(self) -> None:
        policy_source = SHARED_POLICY.read_text(encoding="utf-8")
        security_source = SECURITY_OWNER.read_text(encoding="utf-8")
        precommit_source = (ROOT / ".pre-commit-config.yaml").read_text(
            encoding="utf-8"
        )
        baseline_source = (ROOT / ".secrets.baseline").read_text(encoding="utf-8")

        for source in (
            policy_source,
            security_source,
            precommit_source,
            baseline_source,
        ):
            with self.subTest(source=source[:40]):
                self.assertNotIn('"sha' + '256"', source)
                self.assertNotIn(
                    "DETECT_SECRETS_GOVERNED_" + "DIGEST_EXCLUDE",
                    source,
                )

    def test_security_and_workspace_consume_one_secret_policy(self) -> None:
        self.assertTrue(SHARED_POLICY.is_file())
        workspace_source = WORKSPACE_OWNER.read_text(encoding="utf-8")
        security_source = SECURITY_OWNER.read_text(encoding="utf-8")
        self.assertIn("from detect_secrets_policy import", workspace_source)
        self.assertIn("from detect_secrets_policy import", security_source)
        self.assertNotIn("DETECT_SECRETS_PLUGINS =", workspace_source)
        self.assertNotIn("DETECT_SECRETS_FILTERS =", workspace_source)

    def test_dependency_audit_fails_package_without_supported_lockfile(self) -> None:
        security = load_security()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "package.json").write_text("{}\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = security["run_dependency_audit"](root=root)

        self.assertEqual(1, status)
        self.assertIn(
            "package.json exists without a supported lockfile",
            output.getvalue(),
        )
        self.assertIn("FAILED with 1 issues", output.getvalue())

    def test_dependency_audit_preserves_manager_commands_and_accumulates(self) -> None:
        security = load_security()
        calls: list[tuple[tuple[str, ...], Path | None]] = []
        executable = str(Path("/bin/true").resolve())

        def runner(
            command: list[str], *, cwd: Path | None = None, timeout: float | None = None
        ) -> subprocess.CompletedProcess[str]:
            calls.append((tuple(command), cwd))
            return subprocess.CompletedProcess(command, 0, "", "")

        def lookup(tool: str) -> str | None:
            return executable if tool in {"npm", "corepack"} else None

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, lockfile in (
                ("npm-app", "package-lock.json"),
                ("pnpm-app", "pnpm-lock.yaml"),
                ("yarn-app", "yarn.lock"),
            ):
                package_root = root / name
                package_root.mkdir()
                (package_root / "package.json").write_text("{}\n", encoding="utf-8")
                (package_root / lockfile).write_text("\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = security["run_dependency_audit"](
                    root=root,
                    command_runner=runner,
                    tool_lookup=lookup,
                    environment={},
                )

        self.assertEqual(0, status, output.getvalue())
        self.assertEqual(
            [
                ((executable, "audit", "--audit-level=high"), root / "npm-app"),
                (
                    (executable, "pnpm", "audit", "--audit-level", "high"),
                    root / "pnpm-app",
                ),
                (
                    (executable, "yarn", "npm", "audit", "--severity", "high"),
                    root / "yarn-app",
                ),
            ],
            calls,
        )

    def test_missing_pip_audit_fails_for_an_active_python_manifest(self) -> None:
        security = load_security()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "requirements.txt").write_text("example==1\n", encoding="utf-8")
            local_output = io.StringIO()
            with contextlib.redirect_stdout(local_output):
                local_status = security["run_dependency_audit"](
                    root=root,
                    tool_lookup=lambda _tool: None,
                    environment={},
                )
            ci_output = io.StringIO()
            with contextlib.redirect_stdout(ci_output):
                ci_status = security["run_dependency_audit"](
                    root=root,
                    tool_lookup=lambda _tool: None,
                    environment={"CI": "true"},
                )

        self.assertEqual(1, local_status, local_output.getvalue())
        self.assertIn("unavailable", local_output.getvalue().lower())
        self.assertNotIn("All dependency audits passed", local_output.getvalue())
        self.assertEqual(1, ci_status)
        self.assertIn("pip-audit is required in CI", ci_output.getvalue())

    def test_python_project_audit_uses_positional_path_and_preserves_failure(
        self,
    ) -> None:
        security = load_security()
        executable = str(Path("/bin/true").resolve())
        for returncode in (0, 1):
            with (
                self.subTest(returncode=returncode),
                tempfile.TemporaryDirectory() as temp,
            ):
                root = Path(temp)
                (root / "pyproject.toml").write_text(
                    '[project]\nname = "audit-fixture"\nversion = "1.0"\n',
                    encoding="utf-8",
                )
                calls: list[tuple[tuple[str, ...], Path | None]] = []

                def runner(
                    command: list[str],
                    *,
                    cwd: Path | None = None,
                    timeout: float | None = None,
                ) -> subprocess.CompletedProcess[str]:
                    calls.append((tuple(command), cwd))
                    return subprocess.CompletedProcess(command, returncode, "", "")

                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    status = security["run_dependency_audit"](
                        root=root,
                        command_runner=runner,
                        tool_lookup=lambda tool: (
                            executable if tool == "pip-audit" else None
                        ),
                        environment={"CI": "true"},
                    )

                self.assertEqual([((executable, str(root)), None)], calls)
                self.assertEqual(returncode, status, output.getvalue())
                if returncode:
                    self.assertIn(
                        "Dependency audit FAILED with 1 issues.", output.getvalue()
                    )
                else:
                    self.assertIn(
                        "Python project audit: OK for pyproject.toml", output.getvalue()
                    )

    def test_secret_diagnostics_emit_paths_but_never_scanner_payload(self) -> None:
        security = load_security()
        detector_value = "synthetic-" + "credential-material"
        scanner_payload = json.dumps(
            {
                "version": "1.5.0",
                "results": {
                    "safe-fixture/credential.txt": [
                        {
                            "type": "Secret Keyword",
                            "hashed_secret": detector_value,
                            "line_number": 1,
                        }
                    ]
                },
            }
        )

        def runner(
            command: list[str], *, cwd: Path | None = None, timeout: float | None = None
        ) -> subprocess.CompletedProcess[str]:
            if "--version" in command:
                return subprocess.CompletedProcess(command, 0, "1.5.0\n", "")
            return subprocess.CompletedProcess(
                command, 1, scanner_payload, detector_value
            )

        output = io.StringIO()
        with contextlib.redirect_stdout(output), tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_secret_policy_fixture(root)
            fixture = root / "safe-fixture/credential.txt"
            fixture.parent.mkdir()
            fixture.write_text("governed fixture\n", encoding="utf-8")
            status = security["run_secret_scan"](
                root=root,
                command_runner=runner,
                tool_lookup=lambda _tool: "/bin/true",
                file_inventory=lambda _root: ["safe-fixture/credential.txt"],
            )

        rendered = output.getvalue()
        self.assertEqual(1, status)
        self.assertIn("safe-fixture/credential.txt", rendered)
        self.assertNotIn(detector_value, rendered)
        self.assertNotIn("line_number", rendered)

    def test_secret_scan_tool_boundary_is_controlled(self) -> None:
        security = load_security()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = security["run_secret_scan"](
                root=ROOT,
                tool_lookup=lambda _tool: None,
            )

        self.assertEqual(2, status)
        self.assertIn("detect-secrets-hook 1.5.0 is required", output.getvalue())

    def test_secret_inventory_rejects_control_and_symlink_paths(self) -> None:
        security = load_security()
        with tempfile.TemporaryDirectory() as temp:
            container = Path(temp)
            root = container / "root"
            root.mkdir()
            outside = container / "outside"
            outside.mkdir()
            (outside / "payload.txt").write_text("fixture\n", encoding="utf-8")
            (root / "linked").symlink_to(outside, target_is_directory=True)
            files, errors = security["_safe_inventory"](
                root,
                ["unsafe\nname.txt", "linked/payload.txt"],
            )

        self.assertEqual([], files)
        self.assertEqual(
            [
                (
                    "[SECRET_SCAN_PATH] linked/payload.txt: "
                    "regular single-link file required"
                ),
                "[SECRET_SCAN_PATH] unsafe repository path",
            ],
            errors,
        )
        self.assertNotIn("unsafe\nname.txt", "\n".join(errors))

    def test_secret_scan_rejects_drifted_baseline_configuration(self) -> None:
        security = load_security()
        scan_calls = 0

        def runner(
            command: list[str], *, cwd: Path | None = None, timeout: float | None = None
        ) -> subprocess.CompletedProcess[str]:
            nonlocal scan_calls
            if "--version" in command:
                return subprocess.CompletedProcess(command, 0, "1.5.0\n", "")
            scan_calls += 1
            return subprocess.CompletedProcess(command, 0, "", "")

        output = io.StringIO()
        with contextlib.redirect_stdout(output), tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".secrets.baseline").write_text(
                json.dumps(
                    {
                        "version": "1.5.0",
                        "plugins_used": [],
                        "filters_used": [],
                        "results": {},
                    }
                ),
                encoding="utf-8",
            )
            status = security["run_secret_scan"](
                root=root,
                command_runner=runner,
                tool_lookup=lambda _tool: "/bin/true",
                file_inventory=lambda _root: [],
            )

        self.assertEqual(2, status)
        self.assertEqual(0, scan_calls)
        self.assertIn(
            "baseline configuration is invalid or contains allowlisted results",
            output.getvalue(),
        )

    def test_standalone_inventory_includes_provider_surfaces(self) -> None:
        security = load_security()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            relatives = [
                ".claude/provider.txt",
                ".codex/provider.txt",
            ]
            for relative in relatives:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("provider fixture\n", encoding="utf-8")

            files, errors = security["_safe_inventory"](root, relatives)

        self.assertEqual([], errors)
        self.assertEqual(relatives, files)

    def test_the_commit_stage_scanners_select_provider_paths(self) -> None:
        """A provider-only commit must reach a secret scanner by itself.

        This is the coverage that lets the repository-wide `secret-scan` leave
        the commit path. While the enforcement point excluded the two provider
        roots globally, every filename-passing hook received an empty list on a
        commit staging only those paths, so the whole-workspace read inside the
        always-run document check was the only thing that looked at them. The
        assertion is on the configuration's own matching rules rather than on
        the presence of a string, because what matters is whether a file is
        selected, not how the exclusion happens to be spelled.
        """

        import re

        import yaml

        config = yaml.safe_load(
            (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
        )
        global_exclude = re.compile(config["exclude"])
        candidates = (".claude/README.md", ".codex/agents/backend-engineer.toml")
        for candidate in candidates:
            with self.subTest(path=candidate, rule="global exclude"):
                self.assertIsNone(global_exclude.search(candidate))

        hooks = {
            hook["id"]: hook
            for repository in config["repos"]
            for hook in repository["hooks"]
        }
        for scanner in ("detect-secrets", "gitleaks"):
            hook = hooks[scanner]
            files = re.compile(hook.get("files", ""))
            exclude = hook.get("exclude")
            excluded = re.compile(exclude) if exclude else None
            for candidate in candidates:
                with self.subTest(path=candidate, hook=scanner):
                    self.assertIsNotNone(files.search(candidate))
                    if excluded is not None:
                        self.assertIsNone(excluded.search(candidate))

    def test_the_commit_message_file_reaches_the_message_check(self) -> None:
        """The message check must receive the file Git hands the hook.

        Git passes the message as `.git/COMMIT_EDITMSG`. While the global
        exclude matched `.git/`, the commit-msg hook received an empty file
        list and reported `(no files to check)Skipped` with a zero exit, so no
        commit message was ever validated even though the grammar, the hook,
        and its stage were all declared correctly. A skipped check reads as a
        pass, which is why this asserts on selection rather than on the hook
        being present.
        """

        import re

        import yaml

        config = yaml.safe_load(
            (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
        )
        message_file = ".git/COMMIT_EDITMSG"
        self.assertIsNone(re.compile(config["exclude"]).search(message_file))

        hook = next(
            candidate
            for repository in config["repos"]
            for candidate in repository["hooks"]
            if candidate["id"] == "commitizen"
        )
        self.assertEqual(hook.get("stages"), ["commit-msg"])
        self.assertIsNotNone(re.compile(hook.get("files", "")).search(message_file))
        hook_exclude = hook.get("exclude")
        if hook_exclude is not None:
            self.assertIsNone(re.compile(hook_exclude).search(message_file))

    def test_runtime_provider_secret_mutation_is_path_only_and_cleans_up(self) -> None:
        security = load_security()
        detector = shutil.which("detect-secrets-hook")
        self.assertIsNotNone(detector, "detect-secrets-hook test prerequisite missing")
        repository: Path | None = None
        rendered = ""
        planted = ""
        status = 2
        scanner_paths: set[str] = set()
        scanner_error = ""

        with tempfile.TemporaryDirectory() as temp:
            repository = Path(temp) / "repo"
            repository.mkdir()
            subprocess.run(
                ["git", "init", "--quiet", str(repository)],
                check=True,
                capture_output=True,
                text=True,
            )
            copy_secret_policy_fixture(repository)
            planted = "gh" + "p_" + "A" * 36
            provider_paths = (
                ".claude/provider-fixture.txt",
                ".codex/provider-fixture.txt",
            )
            for relative in provider_paths:
                target = repository / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f"credential={planted}\n", encoding="utf-8")

            def runner(
                command: list[str],
                *,
                cwd: Path | None = None,
                timeout: float | None = None,
            ) -> subprocess.CompletedProcess[str]:
                nonlocal scanner_error
                result = security["_run_secret_command"](
                    command,
                    cwd=cwd,
                    timeout=timeout,
                )
                if result.returncode == 1:
                    try:
                        payload = json.loads(result.stdout)
                    except json.JSONDecodeError:
                        scanner_error = result.stderr
                    else:
                        scanner_paths.update(payload.get("results", {}))
                return result

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = security["run_secret_scan"](
                    root=repository,
                    command_runner=runner,
                )
            rendered = output.getvalue()

        self.assertIsNotNone(repository)
        self.assertFalse(
            repository.exists(), "temporary mutation fixture was not cleaned"
        )
        self.assertEqual(
            1,
            status,
            f"{rendered} paths={sorted(scanner_paths)!r} error={scanner_error!r}",
        )
        self.assertFalse(
            planted in rendered,
            "scanner diagnostics exposed planted secret content",
        )
        self.assertNotIn("hashed_secret", rendered)
        for relative in provider_paths:
            self.assertIn(relative, rendered)

    def test_dependency_audit_rejects_unsafe_manifest_and_lockfile_nodes(self) -> None:
        security = load_security()
        cases = (
            "package-symlink",
            "lock-symlink",
            "requirements-hardlink",
            "pyproject-fifo",
        )
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                outside = root / "ordinary-source"
                outside.write_text("{}\n", encoding="utf-8")
                package = root / "package.json"
                lockfile = root / "package-lock.json"
                if case == "package-symlink":
                    package.symlink_to(outside)
                    lockfile.write_text("{}\n", encoding="utf-8")
                elif case == "lock-symlink":
                    package.write_text("{}\n", encoding="utf-8")
                    lockfile.symlink_to(outside)
                elif case == "requirements-hardlink":
                    os.link(outside, root / "requirements.txt")
                else:
                    os.mkfifo(root / "pyproject.toml")
                calls: list[list[str]] = []

                def runner(
                    command: list[str],
                    *,
                    cwd: Path | None = None,
                    timeout: float | None = None,
                ) -> subprocess.CompletedProcess[str]:
                    calls.append(command)
                    return subprocess.CompletedProcess(command, 0, "", "")

                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    status = security["run_dependency_audit"](
                        root=root,
                        command_runner=runner,
                        tool_lookup=lambda _tool: "/bin/true",
                        environment={"CI": "true"},
                    )

                self.assertEqual(1, status, output.getvalue())
                self.assertEqual([], calls)
                self.assertIn("regular single-link file required", output.getvalue())

    def test_secret_scan_rejects_duplicate_keys_and_nonempty_results(self) -> None:
        security = load_security()
        mutations = ("duplicate-key", "nonempty-results")
        for mutation in mutations:
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                copy_secret_policy_fixture(root)
                baseline = root / ".secrets.baseline"
                if mutation == "duplicate-key":
                    text = baseline.read_text(encoding="utf-8")
                    baseline.write_text(
                        text.replace(
                            '  "version": "1.5.0",',
                            '  "version": "1.5.0",\n  "version": "1.5.0",',
                            1,
                        ),
                        encoding="utf-8",
                    )
                else:
                    payload = json.loads(baseline.read_text(encoding="utf-8"))
                    payload["results"] = {"fixture.txt": []}
                    baseline.write_text(json.dumps(payload) + "\n", encoding="utf-8")
                scan_calls = 0

                def runner(
                    command: list[str],
                    *,
                    cwd: Path | None = None,
                    timeout: float | None = None,
                ) -> subprocess.CompletedProcess[str]:
                    nonlocal scan_calls
                    if "--version" not in command:
                        scan_calls += 1
                    return subprocess.CompletedProcess(command, 0, "1.5.0\n", "")

                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    status = security["run_secret_scan"](
                        root=root,
                        command_runner=runner,
                        tool_lookup=lambda _tool: "/bin/true",
                        file_inventory=lambda _root: [],
                    )

                self.assertEqual(2, status, output.getvalue())
                self.assertEqual(0, scan_calls)
                self.assertIn("SECRET_SCAN_POLICY", output.getvalue())

    def test_secret_scan_uses_stable_snapshot_and_resolved_tool(self) -> None:
        security = load_security()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "repo"
            root.mkdir()
            copy_secret_policy_fixture(root)
            provider = root / ".claude/provider.txt"
            provider.parent.mkdir(parents=True)
            provider.write_bytes(b"original provider bytes\n")
            tool = root / "bin/detect-secrets-hook"
            tool.parent.mkdir()
            tool.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            tool.chmod(0o755)
            alias = root / "bin/detect-secrets-alias"
            alias.symlink_to(tool)
            calls: list[tuple[list[str], Path | None, float | None]] = []

            def runner(
                command: list[str],
                *,
                cwd: Path | None = None,
                timeout: float | None = None,
            ) -> subprocess.CompletedProcess[str]:
                calls.append((command, cwd, timeout))
                if "--version" in command:
                    return subprocess.CompletedProcess(command, 0, "1.5.0\n", "")
                provider.write_bytes(b"replacement after snapshot\n")
                observed = (cwd / ".claude/provider.txt").read_bytes() if cwd else b""
                return subprocess.CompletedProcess(
                    command,
                    0 if observed == b"original provider bytes\n" else 9,
                    "",
                    "",
                )

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = security["run_secret_scan"](
                    root=root,
                    command_runner=runner,
                    tool_lookup=lambda _tool: str(alias),
                    file_inventory=lambda _root: [".claude/provider.txt"],
                )

        self.assertEqual(0, status, output.getvalue())
        self.assertTrue(all(Path(call[0][0]) == tool.resolve() for call in calls))
        self.assertTrue(all(call[2] is not None for call in calls))
        self.assertNotEqual(root, calls[-1][1])

    def test_baseline_bytes_are_bound_to_the_scan_snapshot(self) -> None:
        security = load_security()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_secret_policy_fixture(root)
            relative = ".secrets.baseline"
            baseline = root / relative
            governed_bytes = baseline.read_bytes()

            def inventory(_root: Path) -> list[str]:
                baseline.write_bytes(b"replacement after baseline validation\n")
                return [relative]

            def runner(
                command: list[str],
                *,
                cwd: Path | None = None,
                timeout: float | None = None,
            ) -> subprocess.CompletedProcess[str]:
                if "--version" in command:
                    return subprocess.CompletedProcess(command, 0, "1.5.0\n", "")
                observed = (cwd / relative).read_bytes() if cwd else b""
                return subprocess.CompletedProcess(
                    command,
                    0 if observed == governed_bytes else 9,
                    "",
                    "",
                )

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = security["run_secret_scan"](
                    root=root,
                    command_runner=runner,
                    tool_lookup=lambda _tool: "/bin/true",
                    file_inventory=inventory,
                )

        self.assertEqual(0, status, output.getvalue())

    def test_secret_scan_rejects_hardlinks_before_scanner_execution(self) -> None:
        security = load_security()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_secret_policy_fixture(root)
            source = root / "source.txt"
            source.write_text("fixture\n", encoding="utf-8")
            linked = root / ".claude/linked.txt"
            linked.parent.mkdir()
            os.link(source, linked)
            scans = 0

            def runner(
                command: list[str],
                *,
                cwd: Path | None = None,
                timeout: float | None = None,
            ) -> subprocess.CompletedProcess[str]:
                nonlocal scans
                if "--version" not in command:
                    scans += 1
                return subprocess.CompletedProcess(command, 0, "1.5.0\n", "")

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = security["run_secret_scan"](
                    root=root,
                    command_runner=runner,
                    tool_lookup=lambda _tool: "/bin/true",
                    file_inventory=lambda _root: [".claude/linked.txt"],
                )

        self.assertEqual(1, status, output.getvalue())
        self.assertEqual(0, scans)
        self.assertIn("regular single-link file required", output.getvalue())

    def test_credential_shaped_path_label_cannot_verify_low_entropy_guess(self) -> None:
        security = load_security()
        unsafe_path = ".codex/password=042069.txt"
        safe_path = ".codex/provider-fixture.txt"

        label = security["_display_path"](unsafe_path)

        self.assertEqual("[REDACTED-PATH]", label)
        self.assertNotIn("password", label)
        self.assertNotIn("042069", label)
        self.assertNotIn("f3020e00191a", label)
        self.assertEqual(safe_path, security["_display_path"](safe_path))

    def test_secret_scan_redacts_credential_shaped_finding_paths(self) -> None:
        security = load_security()
        relative = ".codex/password=042069.txt"
        payload = json.dumps({"results": {relative: [{"type": "GitHub Token"}]}})
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_secret_policy_fixture(root)
            target = root / relative
            target.parent.mkdir(parents=True)
            target.write_text("benign\n", encoding="utf-8")

            def runner(
                command: list[str],
                *,
                cwd: Path | None = None,
                timeout: float | None = None,
            ) -> subprocess.CompletedProcess[str]:
                if "--version" in command:
                    return subprocess.CompletedProcess(command, 0, "1.5.0\n", "")
                return subprocess.CompletedProcess(command, 1, payload, "042069")

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = security["run_secret_scan"](
                    root=root,
                    command_runner=runner,
                    tool_lookup=lambda _tool: "/bin/true",
                    file_inventory=lambda _root: [relative],
                )

        rendered = output.getvalue()
        self.assertEqual(1, status, rendered)
        self.assertNotIn(relative, rendered)
        self.assertNotIn("password", rendered)
        self.assertNotIn("042069", rendered)
        self.assertNotIn("f3020e00191a", rendered)
        self.assertIn("[REDACTED-PATH]", rendered)

    def test_tool_timeouts_fail_closed_without_traceback(self) -> None:
        security = load_security()

        def timeout_runner(
            command: list[str],
            *,
            cwd: Path | None = None,
            timeout: float | None = None,
        ) -> subprocess.CompletedProcess[str]:
            raise subprocess.TimeoutExpired(command, timeout or 0)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_secret_policy_fixture(root)
            secret_output = io.StringIO()
            with contextlib.redirect_stdout(secret_output):
                secret_status = security["run_secret_scan"](
                    root=root,
                    command_runner=timeout_runner,
                    tool_lookup=lambda _tool: "/bin/true",
                    file_inventory=lambda _root: [],
                )
            (root / "package.json").write_text("{}\n", encoding="utf-8")
            (root / "package-lock.json").write_text("{}\n", encoding="utf-8")
            audit_output = io.StringIO()
            with contextlib.redirect_stdout(audit_output):
                audit_status = security["run_dependency_audit"](
                    root=root,
                    command_runner=timeout_runner,
                    tool_lookup=lambda _tool: "/bin/true",
                    environment={"CI": "true"},
                )

        self.assertEqual(2, secret_status, secret_output.getvalue())
        self.assertEqual(1, audit_status, audit_output.getvalue())
        self.assertIn("execution timed out", secret_output.getvalue())
        self.assertIn("FAILED", audit_output.getvalue())


if __name__ == "__main__":
    unittest.main()
