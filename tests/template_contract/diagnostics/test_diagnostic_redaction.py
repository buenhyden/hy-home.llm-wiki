#!/usr/bin/env python3
"""Verify that diagnostics and workspace paths never carry a secret value."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import (  # noqa: F401
    WorkspacePathTestCase,
    _build_workspace,
    _fixture_inventory,
)


class DiagnosticRedactionTests(WorkspacePathTestCase):
    def test_secret_names_and_unredacted_diagnostics_never_echo_secret_values(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            workspace = root / "_workspace"
            secret_path = workspace / "repo-support/analysis/task/access-token.txt"
            secret_path.parent.mkdir(parents=True)
            secret_path.write_text("placeholder\n", encoding="utf-8")
            credential = "gh" + "p_" + "N" * 36
            diagnostic = workspace / "diagnostics/hooks/failure.txt"
            diagnostic.parent.mkdir(parents=True)
            diagnostic.write_text(
                f"Authorization: Bearer {credential}\n", encoding="utf-8"
            )

            result = self.run_validator(root, workspace_root=workspace)

            self.assertNotEqual(0, result.returncode)
            output = result.stdout + result.stderr
            self.assertIn(
                "_workspace/repo-support/analysis/task/access-token.txt", output
            )
            self.assertIn("_workspace/diagnostics/hooks/failure.txt", output)
            self.assertNotIn(credential, output)

    def test_github_fine_grained_pat_is_redacted_by_shared_cli(self) -> None:
        credential = "git" + "hub_" + "pat_" + "A" * 40

        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/qa/redact-diagnostics.py")],
            cwd=ROOT,
            input=f"credential={credential}\n",
            text=True,
            capture_output=True,
            check=False,
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn(credential, result.stdout)
        self.assertIn("[REDACTED]", result.stdout)

    def test_truncated_private_key_is_redacted_by_shared_cli(self) -> None:
        fragment = "RAW_PRIVATE_KEY_FRAGMENT_MUST_NOT_PERSIST"
        private_header = "-----BEGIN " + "PRIVATE KEY-----"

        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/qa/redact-diagnostics.py")],
            cwd=ROOT,
            input=f"{private_header}\n{fragment}\n",
            text=True,
            capture_output=True,
            check=False,
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn(fragment, result.stdout)
        self.assertIn("[REDACTED PRIVATE KEY]", result.stdout)

    def test_labeled_and_mismatched_private_keys_are_redacted_to_a_safe_boundary(
        self,
    ) -> None:
        private_header = "-----BEGIN " + "PRIVATE KEY-----"
        rsa_private_header = "-----BEGIN RSA " + "PRIVATE KEY-----"
        cases = {
            "key-value-header": (
                f"private_key={private_header}\nKEY_VALUE_BODY_MUST_NOT_PERSIST\n"
            ),
            "mismatched-footer": (
                f"{rsa_private_header}\n"
                "MISMATCHED_BODY_MUST_NOT_PERSIST\n"
                "-----END PRIVATE KEY-----\n"
                "MISMATCHED_TAIL_MUST_NOT_PERSIST\n"
            ),
        }
        for case_name, diagnostic in cases.items():
            with self.subTest(case_name=case_name):
                result = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "scripts/qa/redact-diagnostics.py"),
                    ],
                    cwd=ROOT,
                    input=diagnostic,
                    text=True,
                    capture_output=True,
                    check=False,
                )

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertNotIn("MUST_NOT_PERSIST", result.stdout)
                self.assertIn("[REDACTED PRIVATE KEY]", result.stdout)

    def test_quoted_credentials_are_redacted_without_losing_syntax(self) -> None:
        login_label = "pa" + "ss" + "wo" + "rd"
        service_label = "ap" + "i_" + "ke" + "y"
        cases = {
            "double-quoted-password": (
                f'{login_label}="s3cr3t-value"\n',
                'password="[REDACTED]"\n',
            ),
            "single-quoted-api-key": (
                f"{service_label}='secret-value'\n",
                "api_key='[REDACTED]'\n",
            ),
            "quoted-bearer": (
                'Authorization: "Bearer abcdefghijklmnop"\n',
                'Authorization: "[REDACTED]"\n',
            ),
            "unquoted-bearer": (
                "Authorization: Bearer abcdefghijklmnop\n",
                "Authorization: [REDACTED]\n",
            ),
            "unquoted-basic": (
                "Authorization: Basic dXNlcjpwYXNz\n",
                "Authorization: [REDACTED]\n",
            ),
            "unquoted-digest": (
                'Authorization: Digest username="Mufasa", realm="test"\n',
                "Authorization: [REDACTED]\n",
            ),
            "unquoted-token-adjacent-punctuation": (
                "Authorization: Token opaque-token-value),\n",
                "Authorization: [REDACTED]),\n",
            ),
            "partially-redacted-authorization-tail": (
                "Authorization: [REDACTED] dXNlcjpwYXNz\n",
                "Authorization: [REDACTED]\n",
            ),
            "json-whitespace-and-punctuation": (
                f'  "{login_label}" : "json-' + 'secret!",\n',
                '  "password" : "[REDACTED]",\n',
            ),
            "json-escaped-quote": (
                f'"{login_label}": "escaped-\\"' + 'secret",\n',
                '"password": "[REDACTED]",\n',
            ),
            "uppercase-key-adjacent-punctuation": (
                f"({service_label.upper()}='UPPER-secret/value+='),\n",
                "(API_KEY='[REDACTED]'),\n",
            ),
        }
        for case_name, (diagnostic, expected) in cases.items():
            with self.subTest(case_name=case_name):
                result = subprocess.run(
                    [sys.executable, str(ROOT / "scripts/qa/redact-diagnostics.py")],
                    cwd=ROOT,
                    input=diagnostic,
                    text=True,
                    capture_output=True,
                    check=False,
                )

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(expected, result.stdout)

        benign = (
            'password="[REDACTED]"\n'
            'api_key="${API_KEY}"\n'
            'token="string"\n'
            "Authorization: ${AUTHORIZATION}\n"
            "Authorization: [REDACTED]\n"
            'message="secret-value"\n'
        )
        benign_result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/qa/redact-diagnostics.py")],
            cwd=ROOT,
            input=benign,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(0, benign_result.returncode, benign_result.stderr)
        self.assertEqual(benign, benign_result.stdout)

    def test_quoted_credentials_are_detected_by_workspace_validator(self) -> None:
        login_label = "pa" + "ss" + "wo" + "rd"
        service_label = "ap" + "i_" + "ke" + "y"
        credentials = {
            "double-quoted-password": f'{login_label}="s3cr3t-value"\n',
            "single-quoted-api-key": f"{service_label}='secret-value'\n",
            "quoted-bearer": 'Authorization: "Bearer abcdefghijklmnop"\n',
            "unquoted-bearer": "Authorization: Bearer abcdefghijklmnop\n",
            "unquoted-basic": "Authorization: Basic dXNlcjpwYXNz\n",
            "unquoted-digest": (
                'Authorization: Digest username="Mufasa", realm="test"\n'
            ),
            "unquoted-token-adjacent-punctuation": (
                "Authorization: Token opaque-token-value),\n"
            ),
            "partially-redacted-authorization-tail": (
                "Authorization: [REDACTED] dXNlcjpwYXNz\n"
            ),
            "json-whitespace": f'"{login_label}" : "json-' + 'secret!",\n',
            "json-escaped-quote": f'"{login_label}": "escaped-\\"' + 'secret",\n',
            "uppercase-adjacent-punctuation": (
                f"({service_label.upper()}='UPPER-secret/value+='),\n"
            ),
        }
        for case_name, diagnostic_text in credentials.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                (root / "README.md").write_text("fixture\n", encoding="utf-8")
                self.initialize_fixture_repository(root)
                diagnostic = root / "_workspace/diagnostics/ci/context.txt"
                diagnostic.parent.mkdir(parents=True)
                diagnostic.write_text(diagnostic_text, encoding="utf-8")

                result = self.run_validator(root, workspace_root=diagnostic.parents[2])

                self.assertNotEqual(0, result.returncode)
                output = result.stdout + result.stderr
                self.assertIn("_workspace/diagnostics/ci/context.txt", output)
                self.assertNotIn("secret", output.lower().replace("unredacted", ""))
                self.assertNotIn(diagnostic_text.strip(), output)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            diagnostic = root / "_workspace/diagnostics/ci/context.txt"
            diagnostic.parent.mkdir(parents=True)
            diagnostic.write_text(
                'password="[REDACTED]"\n'
                'api_key="${API_KEY}"\n'
                'token="string"\n'
                "Authorization: ${AUTHORIZATION}\n"
                "Authorization: [REDACTED]\n"
                'message="secret-value"\n',
                encoding="utf-8",
            )

            benign_result = self.run_validator(
                root, workspace_root=diagnostic.parents[2]
            )

            self.assertEqual(
                0,
                benign_result.returncode,
                benign_result.stdout + benign_result.stderr,
            )

    def test_github_fine_grained_pat_in_diagnostics_fails_without_echo(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            credential = "git" + "hub_" + "pat_" + "A" * 40
            diagnostic = root / "_workspace/diagnostics/ci/context.txt"
            diagnostic.parent.mkdir(parents=True)
            diagnostic.write_text(f"credential={credential}\n", encoding="utf-8")

            result = self.run_validator(root, workspace_root=root / "_workspace")

            self.assertNotEqual(0, result.returncode)
            output = result.stdout + result.stderr
            self.assertIn("_workspace/diagnostics/ci/context.txt", output)
            self.assertNotIn(credential, output)

    def test_repo_support_secret_content_and_auth_names_are_path_only_failures(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            workspace = root / "_workspace"
            support = workspace / "repo-support/analysis/task"
            support.mkdir(parents=True)
            credential = "support-secret-value-must-never-appear"
            secret_content = support / "notes.txt"
            secret_content.write_text(f"api_key={credential}\n", encoding="utf-8")
            for name in (".netrc", ".npmrc"):
                (support / name).write_text(
                    "machine example.invalid\n", encoding="utf-8"
                )
            (support / ".ssh").mkdir()

            result = self.run_validator(root, workspace_root=workspace)

            self.assertNotEqual(0, result.returncode)
            output = result.stdout + result.stderr
            for relative in (
                "_workspace/repo-support/analysis/task/notes.txt",
                "_workspace/repo-support/analysis/task/.netrc",
                "_workspace/repo-support/analysis/task/.npmrc",
                "_workspace/repo-support/analysis/task/.ssh",
            ):
                self.assertIn(relative, output)
            self.assertNotIn(credential, output)

    def test_auth_dotfile_backups_and_private_key_content_are_path_only_failures(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            support = root / "_workspace/repo-support/analysis/security"
            support.mkdir(parents=True)
            for name in (".netrc.bak", ".npmrc.backup"):
                (support / name).write_text("placeholder\n", encoding="utf-8")
            private_material = "PRIVATE_KEY_BODY_MUST_NEVER_APPEAR"
            private_header = "-----BEGIN " + "PRIVATE KEY-----"
            pem = support / "review-input.txt"
            pem.write_text(
                f"{private_header}\n{private_material}\n-----END PRIVATE KEY-----\n",
                encoding="utf-8",
            )

            result = self.run_validator(root, workspace_root=root / "_workspace")

            self.assertNotEqual(0, result.returncode)
            output = result.stdout + result.stderr
            for relative in (
                "_workspace/repo-support/analysis/security/.netrc.bak",
                "_workspace/repo-support/analysis/security/.npmrc.backup",
                "_workspace/repo-support/analysis/security/review-input.txt",
            ):
                self.assertIn(relative, output)
            self.assertNotIn(private_material, output)

    def test_ai_remediation_publishes_metadata_without_repository_diagnostics(
        self,
    ) -> None:
        workflow = (ROOT / ".github/workflows/ai-remediation.yml").read_text(
            encoding="utf-8"
        )

        self.assertIn("failed-run-metadata.txt", workflow)
        self.assertNotIn("scripts/ws.sh info", workflow)
        self.assertNotIn("scripts/qa/redact-diagnostics.py", workflow)
        self.assertNotIn("scripts/harness/collect-context.sh", workflow)

    def test_ci_context_bundle_redacts_git_diff_under_ci_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            readme = root / "README.md"
            readme.write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "-qm",
                    "fixture baseline",
                ],
                cwd=root,
                check=True,
            )
            credential = "gh" + "p_" + "C" * 36
            readme.write_text(f"fixture\n{credential}\n", encoding="utf-8")

            result = run(
                ["bash", str(ROOT / "scripts/harness/collect-context.sh")],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            bundles = list((root / "_workspace/diagnostics/ci").iterdir())
            self.assertEqual(1, len(bundles))
            diff = (bundles[0] / "uncommitted_changes.diff").read_text(encoding="utf-8")
            self.assertIn("[REDACTED]", diff)
            self.assertNotIn(credential, diff)

    def test_ci_redactor_failure_leaves_no_raw_final_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            readme = root / "README.md"
            readme.write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "-qm",
                    "fixture baseline",
                ],
                cwd=root,
                check=True,
            )
            credential = "gh" + "p_" + "C" * 32
            readme.write_text(f"fixture\n{credential}\n", encoding="utf-8")
            binary_dir = root / "bin"
            binary_dir.mkdir()
            counter = root / "python-count"
            python = binary_dir / "python3"
            python.write_text(
                "#!/usr/bin/env bash\n"
                f"counter={counter!s}\n"
                'count=$(cat "$counter" 2>/dev/null || echo 0)\n'
                "count=$((count + 1))\n"
                'printf "%s" "$count" > "$counter"\n'
                'if [ "$count" -ge 4 ]; then exit 1; fi\n'
                'exec /usr/bin/python3 "$@"\n',
                encoding="utf-8",
            )
            python.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{binary_dir}:{environment['PATH']}"

            result = run(
                ["bash", str(ROOT / "scripts/harness/collect-context.sh")],
                cwd=root,
                env=environment,
            )

            self.assertNotEqual(0, result.returncode)
            diagnostics = root / "_workspace/diagnostics/ci"
            for path in diagnostics.rglob("*"):
                if path.is_file():
                    self.assertNotIn(
                        credential,
                        path.read_text(encoding="utf-8", errors="replace"),
                    )

    def test_ci_publication_failure_cleans_redacted_temp_and_final_files(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            readme = root / "README.md"
            readme.write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "-qm",
                    "fixture baseline",
                ],
                cwd=root,
                check=True,
            )
            binary_dir = root / "bin"
            binary_dir.mkdir()
            mv = binary_dir / "mv"
            mv.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
            mv.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{binary_dir}:{environment['PATH']}"

            result = run(
                ["bash", str(ROOT / "scripts/harness/collect-context.sh")],
                cwd=root,
                env=environment,
            )

            self.assertNotEqual(0, result.returncode)
            diagnostics = root / "_workspace/diagnostics/ci"
            self.assertEqual(
                [], [path for path in diagnostics.rglob("*") if path.is_file()]
            )


if __name__ == "__main__":
    unittest.main()
