#!/usr/bin/env python3
"""Verify validation leaves form one flat, non-recursive execution registry."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.profile_support import *  # noqa: F401,F403


class ProfileCompositionTests(unittest.TestCase):
    def test_leaf_requires_exactly_one_execution_mode(self) -> None:
        owner = profile_owner()
        for arguments in ({}, {"argv": ("echo",), "adapter": "echo"}):
            with self.subTest(arguments=arguments):
                with self.assertRaisesRegex(ValueError, "exactly one execution mode"):
                    owner.ValidationLeaf(**arguments)

    def test_profile_prerequisites_are_derived_from_selected_leaves(self) -> None:
        owner = profile_owner()
        self.assertEqual((), owner.required_binaries("fast"))
        self.assertEqual(("detect-secrets-hook",), owner.required_binaries("task"))
        self.assertEqual(
            ("detect-secrets-hook", "prettier"),
            owner.required_binaries("full"),
        )
        self.assertEqual(("rsync",), owner.required_binaries("regression"))
        for profile in owner.PROFILES:
            with self.subTest(profile=profile):
                self.assertNotIn("pre-commit", owner.required_binaries(profile))

    def test_regression_prerequisites_report_missing_rsync_before_execution(
        self,
    ) -> None:
        owner = profile_owner()
        available = {
            "detect-secrets-hook": "/fixture/detect-secrets-hook",
            "prettier": "/fixture/prettier",
        }
        with (
            mock.patch.object(owner.shutil, "which", side_effect=available.get),
            mock.patch.object(
                owner, "_jsonschema_version", return_value=owner.JSONSCHEMA_VERSION
            ),
            mock.patch.object(
                owner, "_pyyaml_version", return_value=owner.PYYAML_VERSION
            ),
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            result = owner.check_prerequisites("regression")

        self.assertEqual(1, result)
        self.assertIn(
            "rsync is required by validation profile 'regression'", errors.getvalue()
        )

        available["rsync"] = "/fixture/rsync"
        with (
            mock.patch.object(owner.shutil, "which", side_effect=available.get),
            mock.patch.object(
                owner, "_jsonschema_version", return_value=owner.JSONSCHEMA_VERSION
            ),
            mock.patch.object(
                owner, "_pyyaml_version", return_value=owner.PYYAML_VERSION
            ),
        ):
            self.assertEqual(0, owner.check_prerequisites("regression"))

    def test_derived_full_skips_template_only_rsync_prerequisite(self) -> None:
        owner = profile_owner()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".project-template.json").write_text(
                '{"schema_version": 1, "workspace_mode": "derived", '
                '"project_name": "Example"}',
                encoding="utf-8",
            )
            self.assertEqual(
                ("detect-secrets-hook", "prettier"),
                owner.required_binaries("full", root=root),
            )
            version = subprocess.CompletedProcess(
                (), 0, stdout=owner.DETECT_SECRETS_VERSION
            )
            with (
                mock.patch.object(
                    owner.shutil,
                    "which",
                    side_effect=lambda binary: (
                        "/fixture/detect-secrets-hook"
                        if binary == "detect-secrets-hook"
                        else "/fixture/prettier"
                        if binary == "prettier"
                        else None
                    ),
                ),
                mock.patch.object(owner.subprocess, "run", return_value=version),
                mock.patch.object(
                    owner.validation_prettier,
                    "pinned_binary",
                    return_value="/fixture/prettier",
                ),
            ):
                self.assertEqual(0, owner.check_prerequisites("full", root=root))

    def test_template_regression_rejects_missing_jsonschema_before_contract_tests(
        self,
    ) -> None:
        owner = profile_owner()
        available = {
            "detect-secrets-hook": "/fixture/detect-secrets-hook",
            "rsync": "/fixture/rsync",
        }
        with (
            mock.patch.object(owner.shutil, "which", side_effect=available.get),
            mock.patch.object(owner, "_jsonschema_version", return_value=None),
            mock.patch.object(
                owner, "_pyyaml_version", return_value=owner.PYYAML_VERSION
            ),
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            result = owner.check_prerequisites("regression")

        self.assertEqual(1, result)
        self.assertIn("jsonschema 4.10.3 is required", errors.getvalue())

    def test_template_regression_rejects_other_jsonschema_version(self) -> None:
        owner = profile_owner()
        available = {
            "detect-secrets-hook": "/fixture/detect-secrets-hook",
            "rsync": "/fixture/rsync",
        }
        with (
            mock.patch.object(owner.shutil, "which", side_effect=available.get),
            mock.patch.object(owner, "_jsonschema_version", return_value="4.9.0"),
            mock.patch.object(
                owner, "_pyyaml_version", return_value=owner.PYYAML_VERSION
            ),
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            result = owner.check_prerequisites("regression")

        self.assertEqual(1, result)
        self.assertIn("jsonschema 4.10.3 is required", errors.getvalue())

    def test_jsonschema_is_not_required_by_release_or_derived_full(self) -> None:
        owner = profile_owner()
        available = {
            "detect-secrets-hook": "/fixture/detect-secrets-hook",
            "prettier": "/fixture/prettier",
        }
        detector = subprocess.CompletedProcess(
            (), 0, stdout=owner.DETECT_SECRETS_VERSION
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".project-template.json").write_text(
                '{"schema_version": 1, "workspace_mode": "derived", '
                '"project_name": "Example"}',
                encoding="utf-8",
            )
            with (
                mock.patch.object(owner.shutil, "which", side_effect=available.get),
                mock.patch.object(owner.subprocess, "run", return_value=detector),
                mock.patch.object(owner, "_jsonschema_version", return_value=None),
                mock.patch.object(
                    owner.validation_prettier,
                    "pinned_binary",
                    return_value="/fixture/prettier",
                ),
            ):
                self.assertEqual(0, owner.check_prerequisites("full", root=root))
                self.assertEqual(0, owner.check_prerequisites("release"))

    def test_invalid_identity_blocks_template_prerequisite_decision(self) -> None:
        owner = profile_owner()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".project-template.json").write_text("{}", encoding="utf-8")
            version = subprocess.CompletedProcess(
                (), 0, stdout=owner.DETECT_SECRETS_VERSION
            )
            with (
                mock.patch.object(owner.shutil, "which", return_value="/fixture/tool"),
                mock.patch.object(owner.subprocess, "run", return_value=version),
                contextlib.redirect_stderr(io.StringIO()) as errors,
            ):
                result = owner.check_prerequisites("full", root=root)
            self.assertEqual(1, result)
            self.assertIn("valid workspace identity", errors.getvalue())

    def test_adapter_identity_is_anchored_to_the_selected_root(self) -> None:
        owner = profile_owner()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            identity = owner.normalized_leaf_identity(
                owner.LEAVES["yaml-lint"], root, "fast"
            )

        self.assertEqual(
            str((root / "scripts/validation/profiles.py").resolve()),
            identity[1],
        )

    def test_every_registered_leaf_is_direct_and_non_recursive(self) -> None:
        owner = profile_owner()
        for member, leaf in owner.LEAVES.items():
            with self.subTest(member=member):
                self.assertFalse(owner._leaf_dispatches_profile(leaf))

    def test_composition_rejects_an_actual_ws_profile_leaf(self) -> None:
        owner = profile_owner()
        recursive = owner.ValidationLeaf(
            argv=("bash", "scripts/ws.sh", "validate", "--profile", "fast")
        )
        with mock.patch.dict(
            owner.LEAVES,
            {"document-contract-all": recursive},
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "validation members cannot dispatch another profile",
            ):
                owner._validate_composition()


if __name__ == "__main__":
    unittest.main()
