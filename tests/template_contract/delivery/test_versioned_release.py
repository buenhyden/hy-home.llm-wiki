"""Prospective release authority and negative input boundaries."""

from __future__ import annotations

import subprocess
import sys
import unittest
import importlib.util
import hashlib
import io
import os
import shutil
import tarfile
import tempfile
import urllib.request
import urllib.error
from pathlib import Path
from unittest.mock import patch

import yaml


ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github/workflows/release.yml"
HELPER = ROOT / "scripts/setup/versioned-release.py"
OID = "a" * 40


def release_owner():
    spec = importlib.util.spec_from_file_location(
        "versioned_release_under_test", HELPER
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VersionedReleaseTests(unittest.TestCase):
    def test_api_handles_missing_release_and_rejects_remote_errors(self) -> None:
        owner = release_owner()
        missing = urllib.error.HTTPError(
            "https://api.github.com/example", 404, "missing", {}, None
        )
        with patch.object(owner, "http_open", side_effect=missing):
            self.assertIsNone(owner.api("GET", "/example", "token", missing_ok=True))
            with self.assertRaisesRegex(owner.ReleaseError, "HTTP 404"):
                owner.api("GET", "/example", "token")
        with patch.object(owner, "http_open", return_value=io.BytesIO(b"{broken")):
            with self.assertRaisesRegex(owner.ReleaseError, "unavailable"):
                owner.api("GET", "/example", "token")
        with patch.object(
            owner, "http_open", return_value=io.BytesIO(b'{"id":7}')
        ) as opened:
            self.assertEqual({"id": 7}, owner.api("GET", "/example", "token"))
            self.assertEqual(
                "Bearer token", opened.call_args.args[0].get_header("Authorization")
            )

    def test_annotated_release_tag_resolves_to_exact_commit(self) -> None:
        owner = release_owner()
        responses = [
            {"object": {"type": "tag", "sha": "b" * 40}},
            {"object": {"type": "commit", "sha": OID}},
        ]
        with patch.object(owner, "api", side_effect=responses) as api:
            self.assertEqual(OID, owner.tag_target("owner/repo", "v1.2.3", "token"))
        self.assertEqual(2, api.call_count)
        with patch.object(
            owner, "api", return_value={"object": {"type": "blob", "sha": OID}}
        ):
            with self.assertRaisesRegex(owner.ReleaseError, "resolve to a commit"):
                owner.tag_target("owner/repo", "v1.2.3", "token")

    def test_asset_upload_requires_confirmed_bytes_on_trusted_endpoint(self) -> None:
        owner = release_owner()
        endpoint = (
            "https://uploads.github.com/repos/owner/repo/releases/7/assets{?name,label}"
        )
        with patch.object(
            owner,
            "http_open",
            return_value=io.BytesIO(b'{"state":"uploaded","size":4}'),
        ) as opened:
            owner.upload_asset(
                endpoint,
                "bundle.tar.gz",
                b"data",
                "token",
                repo="owner/repo",
                release_id=7,
            )
            request = opened.call_args.args[0]
            self.assertEqual("POST", request.get_method())
            self.assertEqual(b"data", request.data)
            self.assertIn("?name=bundle.tar.gz", request.full_url)
        with patch.object(
            owner,
            "http_open",
            return_value=io.BytesIO(b'{"state":"uploaded","size":3}'),
        ):
            with self.assertRaisesRegex(owner.ReleaseError, "size evidence"):
                owner.upload_asset(
                    endpoint,
                    "bundle.tar.gz",
                    b"data",
                    "token",
                    repo="owner/repo",
                    release_id=7,
                )

    def test_semver_precedence_rejects_downgrades_and_leading_zero_prerelease(
        self,
    ) -> None:
        owner = release_owner()
        ordered = ("v1.2.3-alpha.2", "v1.2.3-alpha.10", "v1.2.3-beta", "v1.2.3")
        for left, right in zip(ordered, ordered[1:]):
            with self.subTest(left=left, right=right):
                self.assertLess(owner.compare_version(left, right), 0)
                self.assertGreater(owner.compare_version(right, left), 0)
        with self.assertRaisesRegex(owner.ReleaseError, "prerelease"):
            owner.semver("v1.2.3-alpha.01")

    def test_prepared_notes_bind_conventional_history_to_merged_main(self) -> None:
        owner = release_owner()
        with tempfile.TemporaryDirectory(prefix="release-notes-qa-") as temporary:
            root = Path(temporary)
            subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
            for key, value in (
                ("user.name", "QA"),
                ("user.email", "qa@example.invalid"),
            ):
                subprocess.run(["git", "config", key, value], cwd=root, check=True)
            shutil.copy2(ROOT / ".cz.toml", root / ".cz.toml")
            historical_entry = (
                "## [v1.0.0] - 2026-01-01\n\n"
                "Historical wording retained byte for byte.\n\n"
            )
            (root / "CHANGELOG.md").write_text(
                owner.HEADER + historical_entry, encoding="utf-8"
            )
            subprocess.run(
                ["git", "add", ".cz.toml", "CHANGELOG.md"], cwd=root, check=True
            )
            subprocess.run(
                ["git", "commit", "-qm", "chore: Initialize grammar"],
                cwd=root,
                check=True,
            )
            subprocess.run(["git", "tag", "v1.0.0"], cwd=root, check=True)
            (root / "feature.txt").write_text("capability\n", encoding="utf-8")
            subprocess.run(["git", "add", "feature.txt"], cwd=root, check=True)
            subprocess.run(
                ["git", "commit", "-qm", "feat(core): Add capability"],
                cwd=root,
                check=True,
            )
            source = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip()
            subprocess.run(
                ["git", "update-ref", "refs/remotes/origin/main", source],
                cwd=root,
                check=True,
            )
            previous = Path.cwd()
            try:
                os.chdir(root)
                owner.prepare("v1.1.0", source)
                self.assertIn(
                    f"<!-- release-source: {source}; previous-tag: v1.0.0 -->",
                    (root / "CHANGELOG.md").read_text(encoding="utf-8"),
                )
                self.assertTrue(
                    (root / "CHANGELOG.md")
                    .read_text(encoding="utf-8")
                    .endswith(historical_entry)
                )
                subprocess.run(["git", "add", "CHANGELOG.md"], cwd=root, check=True)
                subprocess.run(
                    ["git", "commit", "-qm", "docs(release): Prepare changelog"],
                    cwd=root,
                    check=True,
                )
                merged = subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], cwd=root, text=True
                ).strip()
                subprocess.run(
                    ["git", "update-ref", "refs/remotes/origin/main", merged],
                    cwd=root,
                    check=True,
                )
                notes = owner.publication_notes("v1.1.0", merged)
                self.assertIn("### Added\n- **core:** Add capability", notes)
                self.assertIn(f"release-source: {source}", notes)
                self.assertNotIn("Initialize grammar", notes)
            finally:
                os.chdir(previous)

    def test_publish_refuses_failed_strict_distribution_before_api(self) -> None:
        owner = release_owner()
        with (
            patch.object(owner, "require_checkout"),
            patch.object(owner, "publication_notes", return_value="reviewed notes"),
            patch.object(
                owner,
                "run",
                side_effect=lambda *args, **kwargs: (_ for _ in ()).throw(
                    owner.ReleaseError("strict distribution failed")
                ),
            ) as runner,
            patch.object(owner, "api") as api,
            patch.dict(
                os.environ,
                {"GITHUB_REPOSITORY": "owner/repo", "GH_TOKEN": "fixture-token"},
            ),
        ):
            with self.assertRaisesRegex(owner.ReleaseError, "strict distribution"):
                owner.publish("v1.2.3", OID)
            api.assert_not_called()
        self.assertTrue(runner.called)
        self.assertTrue(
            any("template-distribution" in call.args for call in runner.call_args_list)
        )

    def test_first_changelog_ends_without_a_blank_line(self) -> None:
        owner = release_owner()
        with tempfile.TemporaryDirectory(prefix="release-first-notes-") as temporary:
            root = Path(temporary)
            subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
            for key, value in (
                ("user.name", "QA"),
                ("user.email", "qa@example.invalid"),
            ):
                subprocess.run(["git", "config", key, value], cwd=root, check=True)
            shutil.copy2(ROOT / ".cz.toml", root / ".cz.toml")
            subprocess.run(["git", "add", ".cz.toml"], cwd=root, check=True)
            subprocess.run(
                ["git", "commit", "-qm", "feat(core): Add capability"],
                cwd=root,
                check=True,
            )
            source = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip()
            previous = Path.cwd()
            try:
                os.chdir(root)
                text = owner.expected_changelog("v0.1.0", source, None)
            finally:
                os.chdir(previous)
            # `git diff --check` rejects a blank line at the end of the file.
            self.assertTrue(text.endswith(")\n"), repr(text[-20:]))
            (root / "CHANGELOG.md").write_text(text, encoding="utf-8")
            subprocess.run(["git", "add", "CHANGELOG.md"], cwd=root, check=True)
            checked = subprocess.run(
                ["git", "diff", "--cached", "--check"], cwd=root, capture_output=True
            )
            self.assertEqual(0, checked.returncode, checked.stdout)

    def test_api_redirect_does_not_forward_authorization_to_another_host(self) -> None:
        owner = release_owner()
        request = urllib.request.Request(
            "https://api.github.com/repos/owner/repo",
            headers={"Authorization": "Bearer fixture-token"},
        )
        self.assertIsNone(
            owner._NoRedirect().redirect_request(
                request, None, 302, "Found", {}, "https://attacker.invalid/collect"
            )
        )

    def test_git_ignores_poisoned_git_environment_and_requires_repository_root(
        self,
    ) -> None:
        owner = release_owner()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
            (root / "README.md").write_text("main\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=root, check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "-qm",
                    "main",
                ],
                cwd=root,
                check=True,
            )
            oid = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip()
            subprocess.run(
                ["git", "update-ref", "refs/remotes/origin/main", oid],
                cwd=root,
                check=True,
            )
            prior = Path.cwd()
            try:
                os.chdir(root)
                with patch.dict(
                    os.environ,
                    {
                        "GIT_DIR": str(root / "missing"),
                        "GIT_WORK_TREE": str(root / "elsewhere"),
                        "GIT_CONFIG_COUNT": "1",
                        "GIT_CONFIG_KEY_0": "core.bare",
                        "GIT_CONFIG_VALUE_0": "true",
                        "GIT_REPLACE_REF_BASE": "refs/replace/attacker",
                    },
                ):
                    self.assertEqual(
                        str(root), owner.git("rev-parse", "--show-toplevel")
                    )
                nested = root / "nested"
                nested.mkdir()
                os.chdir(nested)
                with self.assertRaisesRegex(
                    owner.ReleaseError, "checkout root|top-level|repository root"
                ):
                    owner.require_checkout(oid)
            finally:
                os.chdir(prior)

    def test_commit_schema_tracks_the_trusted_toml_contract(self) -> None:
        owner = release_owner()
        original = (ROOT / ".cz.toml").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / ".cz.toml"
            config.write_text(original, encoding="utf-8")
            prior = Path.cwd()
            try:
                os.chdir(root)
                self.assertTrue(
                    owner.commit_schema_accepts("feat: Allowed release note")
                )
                # A changed trusted schema must immediately change the release parser.
                self.assertIn("(?i:feat|fix|", original)
                config.write_text(
                    original.replace("(?i:feat|fix|", "(?i:fix|", 1), encoding="utf-8"
                )
                self.assertFalse(
                    owner.commit_schema_accepts("feat: Allowed release note")
                )
            finally:
                os.chdir(prior)

    def test_release_entry_distinguishes_breaking_footer_from_body_mention(
        self,
    ) -> None:
        owner = release_owner()
        records = (
            (
                "a" * 40,
                "feat: Mention breaking change",
                "The guide quotes BREAKING CHANGE: as an example.",
            ),
            (
                "b" * 40,
                "fix: Use alternate footer",
                "Details.\n\nBREAKING-CHANGE: Remove old option",
            ),
            ("c" * 40, "feat!: Signal breaking change", "A short explanation."),
            (
                "d" * 40,
                "feat: Quote indented marker",
                "Example:\n  BREAKING CHANGE: sample only",
            ),
            (
                "e" * 40,
                "feat: Mention marker in paragraph",
                "Reason\nBREAKING CHANGE: quoted without a footer separator",
            ),
            (
                "f" * 40,
                "fix: Use footer after reference",
                "Details.\n\nRefs: #12\nBREAKING CHANGE: Remove old field",
            ),
            ("1" * 40, "feat: Use spaced footer", "BREAKING CHANGE: Remove old value"),
        )
        raw = "".join("\0".join(record) + "\0" for record in records).encode()
        prior = Path.cwd()
        try:
            os.chdir(ROOT)
            with (
                patch.object(owner, "run", return_value=raw),
                patch.object(owner, "git", return_value="2026-10-09T00:00:00Z"),
            ):
                entry = owner.release_entry("v1.2.3", OID, None)
        finally:
            os.chdir(prior)
        added = entry.split("### Added\n", 1)[1].split("\n\n", 1)[0]
        breaking = entry.split("### Breaking Changes\n", 1)[1].split("\n\n", 1)[0]
        for subject in (
            "Mention breaking change",
            "Quote indented marker",
            "Mention marker in paragraph",
        ):
            self.assertIn(subject, added)
            self.assertNotIn(subject, breaking)
        for subject in (
            "Use alternate footer",
            "Signal breaking change",
            "Use footer after reference",
            "Use spaced footer",
        ):
            self.assertIn(subject, breaking)

    def test_release_entry_includes_native_generated_revert(self) -> None:
        owner = release_owner()
        subject = 'Revert "fix: old behavior"'
        body = "This reverts commit " + "b" * 40 + "."
        quoted_subject = 'Revert "fix: handle "quoted" values"'
        quoted_body = "This reverts commit " + "c" * 40 + "."
        raw = (
            "a" * 40
            + "\0"
            + subject
            + "\0"
            + body
            + "\0"
            + "d" * 40
            + "\0"
            + quoted_subject
            + "\0"
            + quoted_body
            + "\0"
        ).encode()
        prior = Path.cwd()
        try:
            os.chdir(ROOT)
            with (
                patch.object(owner, "run", return_value=raw),
                patch.object(owner, "git", return_value="2026-10-09T00:00:00Z"),
            ):
                entry = owner.release_entry("v1.2.3", OID, None)
        finally:
            os.chdir(prior)
        self.assertIn("### Removed\n", entry)
        self.assertIn('- Revert "fix: old behavior" (`aaaaaaaaaaaa`)', entry)
        self.assertIn('- Revert "fix: handle "quoted" values" (`dddddddddddd`)', entry)

    def test_release_entry_uses_native_trim_for_git_subjects(self) -> None:
        owner = release_owner()
        records = (
            ("e" * 40, "  fix: padded subject", "text"),
            (
                "f" * 40,
                "feat: Explain migration",
                "Reason.\n\n  BREAKING CHANGE: indented example only",
            ),
            (
                "1" * 40,
                '  Revert "fix: old behavior"',
                "This reverts commit " + "b" * 40 + ".",
            ),
        )
        raw = "".join("\0".join(record) + "\0" for record in records).encode()
        prior = Path.cwd()
        try:
            os.chdir(ROOT)
            with (
                patch.object(owner, "run", return_value=raw),
                patch.object(owner, "git", return_value="2026-10-09T00:00:00Z"),
            ):
                entry = owner.release_entry("v1.2.3", OID, None)
        finally:
            os.chdir(prior)
        self.assertIn("### Fixed\n- padded subject (`eeeeeeeeeeee`)", entry)
        self.assertIn("### Added\n- Explain migration (`ffffffffffff`)", entry)
        self.assertNotIn("### Breaking Changes", entry)
        self.assertIn(
            '### Removed\n- Revert "fix: old behavior" (`111111111111`)', entry
        )

    def test_upload_rejects_host_tricks_before_opening_connection(self) -> None:
        owner = release_owner()
        for url in (
            "http://uploads.github.com/assets{?name}",
            "https://user@uploads.github.com/assets{?name}",
            "https://uploads.github.com:444/assets{?name}",
            "https://uploads.github.com/assets#fragment{?name}",
        ):
            with (
                self.subTest(url=url),
                patch.object(owner.urllib.request, "urlopen") as opened,
            ):
                with self.assertRaises(owner.ReleaseError):
                    owner.upload_asset(url, "asset.tar.gz", b"data", "fixture-token")
                opened.assert_not_called()

    def test_download_pins_repository_without_using_current_gh_context(self) -> None:
        owner = release_owner()
        seen = []

        def fake_run(*args, **kwargs):
            seen.append(args)
            destination = Path(args[args.index("--dir") + 1])
            (destination / "asset.tar.gz").write_bytes(b"expected")
            return b""

        with (
            patch.dict(os.environ, {"GITHUB_REPOSITORY": "owner/repo"}),
            patch.object(owner, "run", side_effect=fake_run),
        ):
            self.assertEqual(
                b"expected",
                owner.asset_bytes("v1.2.3", "asset.tar.gz", "fixture-token"),
            )
        self.assertIn(
            ("--repo", "owner/repo"),
            [tuple(seen[0][i : i + 2]) for i in range(len(seen[0]) - 1)],
        )

    def test_release_template_pr_does_not_embed_token_in_git_remote(self) -> None:
        workflow = yaml.safe_load(
            (ROOT / ".github/workflows/release-template-pr.yml").read_text()
        )
        jobs = workflow["jobs"]
        steps = jobs["prepare-release-pr"]["steps"]
        source = "\n".join(step.get("run", "") for step in steps)
        self.assertNotIn("git remote set-url origin https://x-access-token", source)
        checkout = next(
            step
            for step in steps
            if step.get("uses", "").startswith("actions/checkout@")
        )
        self.assertFalse(checkout["with"]["persist-credentials"])
        self.assertIn("gh auth setup-git", source)

    def test_review_branch_divergence_refuses_update_and_equal_tree_is_noop(
        self,
    ) -> None:
        source = WORKFLOW.read_text(encoding="utf-8")
        workflow = yaml.safe_load(source)
        step = next(
            step
            for step in workflow["jobs"]["version-release"]["steps"]
            if step.get("name") == "Publish changelog review branch"
        )["run"]
        fragment = step[step.index("branch=") : step.index("pr_body=")]

        def git(root: Path, *args: str) -> str:
            result = subprocess.run(
                ["git", *args], cwd=root, capture_output=True, text=True, check=True
            )
            return result.stdout.strip()

        with tempfile.TemporaryDirectory() as directory:
            top = Path(directory)
            remote = top / "remote.git"
            git(top, "init", "--bare", str(remote))
            seed = top / "seed"
            seed.mkdir()
            git(seed, "init")
            git(seed, "config", "user.name", "Fixture")
            git(seed, "config", "user.email", "fixture@example.invalid")
            (seed / "README.md").write_text("main\n", encoding="utf-8")
            git(seed, "add", "README.md")
            git(seed, "commit", "-qm", "main")
            git(seed, "branch", "-M", "main")
            git(seed, "remote", "add", "origin", str(remote))
            git(seed, "push", "-q", "origin", "main")
            main_oid = git(seed, "rev-parse", "HEAD")

            def candidate(name: str, content: str) -> Path:
                path = top / name
                git(top, "clone", "-q", "--branch", "main", str(remote), str(path))
                git(path, "config", "user.name", "Fixture")
                git(path, "config", "user.email", "fixture@example.invalid")
                git(path, "checkout", "-qb", "release/notes-v1.2.3")
                (path / "CHANGELOG.md").write_text(content, encoding="utf-8")
                git(path, "add", "CHANGELOG.md")
                git(
                    path, "commit", "-qm", "docs(release): Prepare changelog for v1.2.3"
                )
                return path

            reviewed = candidate("reviewed", "# Changelog\nreviewed\n")
            git(
                reviewed, "push", "-q", "origin", "HEAD:refs/heads/release/notes-v1.2.3"
            )
            before = git(remote, "rev-parse", "refs/heads/release/notes-v1.2.3")
            environment = {
                "RELEASE_VERSION": "v1.2.3",
                "MAIN_OID": main_oid,
                "BASH_ENV": "",
            }

            same = candidate("same", "# Changelog\nreviewed\n")
            result = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", fragment],
                cwd=same,
                env={**os.environ, **environment},
                capture_output=True,
                text=True,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(
                before, git(remote, "rev-parse", "refs/heads/release/notes-v1.2.3")
            )

            divergent = candidate("divergent", "# Changelog\nchanged without review\n")
            result = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", fragment],
                cwd=divergent,
                env={**os.environ, **environment},
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(0, result.returncode)
            self.assertIn("diverged", result.stdout + result.stderr)
            self.assertEqual(
                before, git(remote, "rev-parse", "refs/heads/release/notes-v1.2.3")
            )

    def test_conflicting_version_tag_fails_before_release_write(self) -> None:
        owner = release_owner()
        with (
            patch.object(owner, "require_checkout"),
            patch.object(owner, "publication_notes", return_value="reviewed notes"),
            patch.object(
                owner, "archive", return_value=("archive.tar.gz", b"archive", b"digest")
            ),
            patch.object(owner, "require_remote_main"),
            patch.object(owner, "tag_target", return_value="b" * 40),
            patch.object(owner, "api") as api,
            patch.dict(
                "os.environ",
                {"GITHUB_REPOSITORY": "owner/repo", "GH_TOKEN": "fixture-token"},
            ),
        ):
            with self.assertRaises(owner.ReleaseError):
                owner.publish("v1.2.3", OID)
            api.assert_not_called()

    def test_exact_published_rerun_has_no_remote_write(self) -> None:
        owner = release_owner()
        asset = b"archive bytes"
        checksum = b"checksum bytes"
        release = {
            "tag_name": "v1.2.3",
            "body": "reviewed notes",
            "prerelease": False,
            "draft": False,
            "name": "v1.2.3",
            "target_commitish": OID,
            "assets": [
                {"name": "archive.tar.gz", "state": "uploaded", "size": len(asset)},
                {"name": "SHA256SUMS", "state": "uploaded", "size": len(checksum)},
            ],
        }
        calls = []

        def api(method, path, token, body=None, **kwargs):
            calls.append((method, path))
            self.assertEqual("GET", method)
            return release

        with (
            patch.object(owner, "require_checkout"),
            patch.object(owner, "require_strict_distribution"),
            patch.object(owner, "publication_notes", return_value="reviewed notes"),
            patch.object(
                owner, "archive", return_value=("archive.tar.gz", asset, checksum)
            ),
            patch.object(owner, "require_remote_main"),
            patch.object(owner, "tag_target", return_value=OID),
            patch.object(
                owner,
                "asset_bytes",
                side_effect=lambda _v, name, _t: {
                    "archive.tar.gz": asset,
                    "SHA256SUMS": checksum,
                }[name],
            ),
            patch.object(owner, "api", side_effect=api),
            patch.dict(
                "os.environ",
                {"GITHUB_REPOSITORY": "owner/repo", "GH_TOKEN": "fixture-token"},
            ),
        ):
            owner.publish("v1.2.3", OID)
        self.assertEqual(
            [("GET", "/repos/owner/repo/releases/tags/v1.2.3")] * 2,
            calls,
        )

    def test_first_publication_creates_one_tag_and_verified_draft_assets(self) -> None:
        owner = release_owner()
        archive = b"archive bytes"
        sums = b"checksum bytes"
        wanted = {"archive.tar.gz": archive, "SHA256SUMS": sums}
        events: list[str] = []
        state = {"tag": None, "release": None, "assets": {}}

        def tag_target(*_args):
            events.append("check tag")
            return state["tag"]

        def api(method, path, _token, body=None, **_kwargs):
            events.append(f"{method} {path}")
            if method == "POST" and path.endswith("/git/refs"):
                self.assertEqual({"ref": "refs/tags/v1.2.3", "sha": OID}, body)
                state["tag"] = OID
                return {"ref": body["ref"]}
            if method == "POST" and path.endswith("/releases"):
                state["release"] = {
                    **body,
                    "id": 7,
                    "draft": True,
                    "upload_url": "https://uploads.github.com/repos/owner/repo/releases/7/assets{?name,label}",
                }
            if method == "PATCH":
                self.assertEqual({"draft": False}, body)
                state["release"]["draft"] = False
            if state["release"] is None:
                return None
            return {
                **state["release"],
                "assets": [
                    {"id": index, "name": name, "state": "uploaded", "size": len(data)}
                    for index, (name, data) in enumerate(state["assets"].items(), 1)
                ],
            }

        def upload(_url, name, content, _token, **_kwargs):
            events.append(f"upload {name}")
            self.assertEqual(wanted[name], content)
            state["assets"][name] = content

        with (
            patch.object(owner, "require_checkout"),
            patch.object(owner, "require_strict_distribution") as strict,
            patch.object(owner, "publication_notes", return_value="reviewed notes"),
            patch.object(
                owner, "archive", return_value=("archive.tar.gz", archive, sums)
            ),
            patch.object(owner, "require_remote_main"),
            patch.object(owner, "tag_target", side_effect=tag_target),
            patch.object(owner, "upload_asset", side_effect=upload),
            patch.object(
                owner, "asset_bytes", side_effect=lambda _v, name, _t: wanted[name]
            ),
            patch.object(owner, "api", side_effect=api),
            patch.dict(
                os.environ,
                {"GITHUB_REPOSITORY": "owner/repo", "GH_TOKEN": "fixture-token"},
            ),
        ):
            owner.publish("v1.2.3", OID)
        strict.assert_called_once_with()
        self.assertEqual(set(wanted), set(state["assets"]))
        self.assertFalse(state["release"]["draft"])
        self.assertEqual(
            1,
            sum(
                event.startswith("POST ") and event.endswith("/git/refs")
                for event in events
            ),
        )
        self.assertEqual(
            1,
            sum(
                event.startswith("POST ") and event.endswith("/releases")
                for event in events
            ),
        )
        self.assertEqual(1, sum(event.startswith("PATCH ") for event in events))

    def test_final_publication_response_drift_is_rejected(self) -> None:
        owner = release_owner()
        asset = b"archive bytes"
        sums = b"checksum bytes"
        draft = {
            "id": 7,
            "tag_name": "v1.2.3",
            "target_commitish": OID,
            "name": "v1.2.3",
            "body": "reviewed notes",
            "draft": True,
            "prerelease": False,
            "assets": [
                {
                    "id": 1,
                    "name": "archive.tar.gz",
                    "state": "uploaded",
                    "size": len(asset),
                },
                {"id": 2, "name": "SHA256SUMS", "state": "uploaded", "size": len(sums)},
            ],
        }
        calls = []

        def api(method, path, token, body=None, **kwargs):
            calls.append(method)
            return (
                {**draft, "draft": False, "body": "altered notes"}
                if method == "PATCH"
                else draft
            )

        with (
            patch.object(owner, "require_checkout"),
            patch.object(owner, "require_strict_distribution"),
            patch.object(owner, "publication_notes", return_value="reviewed notes"),
            patch.object(
                owner, "archive", return_value=("archive.tar.gz", asset, sums)
            ),
            patch.object(owner, "require_remote_main"),
            patch.object(owner, "tag_target", return_value=OID),
            patch.object(
                owner,
                "asset_bytes",
                side_effect=lambda _v, name, _t: {
                    "archive.tar.gz": asset,
                    "SHA256SUMS": sums,
                }[name],
            ),
            patch.object(owner, "api", side_effect=api),
            patch.dict(
                os.environ,
                {"GITHUB_REPOSITORY": "owner/repo", "GH_TOKEN": "fixture-token"},
            ),
        ):
            with self.assertRaises(owner.ReleaseError):
                owner.publish("v1.2.3", OID)
        self.assertEqual(["GET", "GET", "GET", "PATCH"], calls)

    def test_archive_is_deterministic_and_checksum_names_the_asset(self) -> None:
        owner = release_owner()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / "README.md").write_text("release fixture\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=root, check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "-qm",
                    "fixture",
                ],
                cwd=root,
                check=True,
            )
            oid = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip()
            with patch.object(
                owner,
                "run",
                side_effect=lambda *args, **kwargs: subprocess.check_output(
                    args, cwd=root
                ),
            ):
                first = owner.archive(oid, "v1.2.3")
                second = owner.archive(oid, "v1.2.3")
            self.assertEqual(first, second)
            name, body, sums = first
            self.assertEqual(
                f"{hashlib.sha256(body).hexdigest()}  {name}\n".encode(), sums
            )
            with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
                self.assertEqual(
                    ["Project-Template-v1.2.3", "Project-Template-v1.2.3/README.md"],
                    archive.getnames(),
                )

    def test_only_explicit_versioned_dispatch_reaches_release(self) -> None:
        workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        events = workflow.get("on", workflow.get(True))
        self.assertEqual(["workflow_dispatch"], list(events))
        inputs = events["workflow_dispatch"]["inputs"]
        self.assertEqual({"prepare", "publish"}, set(inputs["mode"]["options"]))
        self.assertTrue(inputs["version"]["required"])
        self.assertTrue(inputs["main_oid"]["required"])
        self.assertEqual(["version-release"], list(workflow["jobs"]))
        job = workflow["jobs"]["version-release"]
        self.assertEqual(
            {"contents": "write", "pull-requests": "write"}, job["permissions"]
        )
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("scripts/setup/versioned-release.py", source)
        self.assertNotIn("[skip ci]", source.casefold())
        self.assertNotIn("--force", source)

    def test_invalid_version_and_main_oid_fail_before_external_actions(self) -> None:
        self.assertTrue(HELPER.is_file())
        cases = (
            ("v1.2", "a" * 40),
            ("v01.2.3", "a" * 40),
            ("v1.2.3", "bad-oid"),
            ("main-" + "a" * 40, "a" * 40),
        )
        for version, oid in cases:
            for mode in ("prepare", "publish"):
                with self.subTest(mode=mode, version=version, oid=oid):
                    result = subprocess.run(
                        [
                            sys.executable,
                            str(HELPER),
                            mode,
                            "--version",
                            version,
                            "--main-oid",
                            oid,
                        ],
                        cwd=ROOT,
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=10,
                    )
                    self.assertNotEqual(0, result.returncode)
                    self.assertNotIn("created release", result.stdout.casefold())


if __name__ == "__main__":
    unittest.main()
