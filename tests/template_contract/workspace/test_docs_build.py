"""Exercise the docs command with a local executable stub, never a site publish."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts/docs/build-docs.sh"


class DocsBuildTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="docs-build-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project with spaces"
        self.root.mkdir()
        (self.root / "scripts/docs").mkdir(parents=True)
        shutil.copy2(SCRIPT, self.root / "scripts/docs/build-docs.sh")
        shutil.copy2(ROOT / "scripts/ws.sh", self.root / "scripts/ws.sh")
        shutil.copytree(
            ROOT / "scripts/lib",
            self.root / "scripts/lib",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        shutil.copytree(ROOT / "docs/99.templates", self.root / "docs/99.templates")
        for relative in (
            "README.md",
            ".agents/README.md",
            ".agents/governance/README.md",
        ):
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, target)
        (self.root / "mkdocs.yml").write_text(
            "site_name: Test\nsite_dir: _workspace/repo-support/previews/docs-site\n"
            "extra:\n  project_template_root_sources: true\n"
            "nav:\n  - Home: README.md\n  - Governance: .agents/README.md\n"
        )
        subprocess.run(["git", "init", "--quiet", str(self.root)], check=True)
        subprocess.run(
            ["git", "-C", str(self.root), "add", "README.md", "mkdocs.yml"], check=True
        )
        self.bin = Path(self.temp.name) / "bin"
        self.bin.mkdir()
        (self.bin / "python").symlink_to(shutil.which("python3"))
        self.report = Path(self.temp.name) / "report.json"
        stub = self.bin / "mkdocs"
        stub.write_text(
            f"#!{shutil.which('python3')}\n"
            "import json,os,pathlib,sys,yaml\n"
            'path=pathlib.Path(sys.argv[sys.argv.index("--config-file")+1])\n'
            "config=yaml.safe_load(path.read_text())\n"
            'source=pathlib.Path(config.get("docs_dir","docs"))\n'
            "source=source if source.is_absolute() else path.parent/source\n"
            'files=sorted(p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file())\n'
            'pathlib.Path(os.environ["DOCS_TEST_REPORT"]).write_text(json.dumps({"config":str(path),"source":str(source),"files":files,"settings":config,"cwd":os.getcwd()}))\n'
            'sys.exit(int(os.environ.get("DOCS_TEST_EXIT","0")))\n'
        )
        stub.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
            "DOCS_TEST_REPORT": str(self.report),
        }

    def run_docs(
        self, command: str = "build", cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["/bin/bash", str(self.root / "scripts/docs/build-docs.sh"), command],
            cwd=cwd or self.root,
            env=self.env,
            capture_output=True,
            text=True,
        )

    def test_root_layout_includes_governance_and_cleans_temporary_source(self) -> None:
        result = self.run_docs()
        self.assertEqual(0, result.returncode, result.stderr)
        report = json.loads(self.report.read_text())
        self.assertIn(".agents/README.md", report["files"])
        self.assertIn("README.md", report["files"])
        self.assertIn("!.agents/", report["settings"]["exclude_docs"])
        self.assertFalse(Path(report["config"]).exists())
        self.assertFalse(Path(report["source"]).exists())

    def test_private_unregistered_files_are_not_copied(self) -> None:
        for relative in (
            ".claude/settings.local.json",
            "docs/private-notes.md",
            ".agents/private.txt",
        ):
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("Private test content, not a credential.")
        (self.root / ".gitignore").write_text(".claude/settings.local.json\n")
        result = self.run_docs()
        self.assertEqual(0, result.returncode, result.stderr)
        paths = json.loads(self.report.read_text())["files"]
        self.assertFalse(
            any("private" in path or "settings.local" in path for path in paths)
        )

    def test_registered_markdown_is_selected_across_repository_surfaces(self) -> None:
        from scripts.lib.document_contracts import load_registry_structure
        from scripts.lib.document_path_binding import _posix_glob_match

        registry, diagnostics = load_registry_structure(
            ROOT / "docs/99.templates/registry.json"
        )
        self.assertFalse(diagnostics)
        self.assertIsNotNone(registry)
        assert registry is not None
        surfaces = (
            "scripts/README.md",
            ".github/repository-surface.md",
            "tests/README.md",
        )
        for relative in surfaces:
            matches = [
                profile
                for profile in registry.profiles
                if any(
                    _posix_glob_match(pattern, relative) for pattern in profile.targets
                )
            ]
            self.assertEqual(1, len(matches))
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, target)
        result = self.run_docs()
        self.assertEqual(0, result.returncode, result.stderr)
        report = json.loads(self.report.read_text())
        for relative in surfaces:
            self.assertIn(relative, report["files"])
        self.assertIn("!.github/", report["settings"]["exclude_docs"])

    def test_retained_archive_bodies_are_not_site_sources(self) -> None:
        """The Archive catalog is current; the bodies it retains are not.

        Both assertions sit under the same Archive root, which is what makes
        them a discriminator: a rule that excluded the root would drop the
        catalog, and a rule that excluded nothing would keep the retained body.
        The Registry separates them, because only the archive:* profiles target
        the catalog and the route dispositions.

        A Stage 03 copy is deliberately not part of this fixture. A retained
        body keeps the contract that governed it when it was written, so an
        older one fails current document validation at a current path, and
        pinning this rule to whichever package happens to occupy Stage 03 would
        make the fixture fail whenever that stage is empty.
        """

        catalog = "docs/98.archive/README.md"
        retained = "docs/98.archive/completed/0058-owner-key-identity-alignment/spec.md"
        for relative in (catalog, retained):
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, target)

        result = self.run_docs()
        self.assertEqual(0, result.returncode, result.stderr)
        report = json.loads(self.report.read_text())
        self.assertIn(catalog, report["files"])
        self.assertNotIn(retained, report["files"])

    def test_registered_new_surface_keeps_document_validation(self) -> None:
        target = self.root / "scripts/README.md"
        target.write_text("# Missing governed frontmatter\n")
        result = self.run_docs()
        self.assertEqual(1, result.returncode)
        self.assertIn("Documentation contract failed: scripts/README.md", result.stderr)
        self.assertFalse(self.report.exists())

    def test_native_assets_require_tracked_bounded_paths(self) -> None:
        allowed = (
            "DESIGN.md",
            "CONTRIBUTING.md",
            ".github/CODEOWNERS",
            ".github/PULL_REQUEST_TEMPLATE.md",
            ".github/SECURITY.md",
            ".github/zizmor.yml",
            ".github/workflows/check.yml",
            ".github/workflows/scan.yaml",
            ".claude/settings.json",
            ".github/workflows/verify.yml",
        )
        rejected = (
            ".github/private.yml",
            ".github/workflows/private/check.yml",
            ".github/workflows/local.yml",
            ".codex/agents/custom.toml",
        )
        for relative in allowed + rejected:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# Isolated source asset\n")
        subprocess.run(
            ["git", "-C", str(self.root), "add", "--", *allowed, *rejected[:2]],
            check=True,
        )
        result = self.run_docs()
        self.assertEqual(0, result.returncode, result.stderr)
        files = json.loads(self.report.read_text())["files"]
        for relative in allowed:
            self.assertIn(relative, files)
        for relative in rejected:
            self.assertNotIn(relative, files)

    def test_untracked_native_asset_is_not_copied(self) -> None:
        (self.root / "DESIGN.md").write_text("# Untracked local design\n")
        result = self.run_docs()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("DESIGN.md", json.loads(self.report.read_text())["files"])

    def test_new_native_source_symlinks_are_rejected_before_mkdocs(self) -> None:
        for ancestor in (False, True):
            with self.subTest(ancestor=ancestor):
                path = self.root / ".github/workflows/check.yml"
                path.parent.mkdir(parents=True)
                path.write_text("name: Isolated check\n")
                subprocess.run(
                    [
                        "git",
                        "-C",
                        str(self.root),
                        "add",
                        "--",
                        ".github/workflows/check.yml",
                    ],
                    check=True,
                )
                external = Path(self.temp.name) / "external-workflow"
                if ancestor:
                    external.mkdir()
                    (external / "check.yml").write_text("Do not read this target.\n")
                    path.unlink()
                    path.parent.rmdir()
                    path.parent.symlink_to(external, target_is_directory=True)
                else:
                    external.write_text("Do not read this target.\n")
                    path.unlink()
                    path.symlink_to(external)
                result = self.run_docs()
                if ancestor:
                    path.parent.unlink()
                else:
                    path.unlink()
                    path.parent.rmdir()
                if external.is_file():
                    external.unlink()
                self.assertEqual(1, result.returncode)
                self.assertIn("symlink or mount", result.stderr)
                self.assertFalse(self.report.exists())

    def test_nested_cwd_uses_repository_configuration(self) -> None:
        nested = self.root / "docs/nested directory"
        nested.mkdir()
        result = self.run_docs(cwd=nested)
        self.assertEqual(0, result.returncode, result.stderr)
        report = json.loads(self.report.read_text())
        self.assertEqual(str(self.root), report["cwd"])
        self.assertIn(".agents/README.md", report["files"])

    def test_tool_failure_propagates_and_cleans_temporary_source(self) -> None:
        self.env["DOCS_TEST_EXIT"] = "7"
        result = self.run_docs()
        self.assertEqual(7, result.returncode, result.stderr)
        report = json.loads(self.report.read_text())
        self.assertFalse(Path(report["source"]).exists())
        self.assertNotIn("Documentation built", result.stdout)

    def test_custom_docs_dir_preserves_configuration(self) -> None:
        source = self.root / "handbook"
        source.mkdir()
        (source / "index.md").write_text("# Custom handbook\n")
        config = self.root / "mkdocs.yml"
        text = "site_name: Custom\ndocs_dir: handbook\nsite_dir: public-docs\n"
        config.write_text(text)
        result = self.run_docs()
        self.assertEqual(0, result.returncode, result.stderr)
        report = json.loads(self.report.read_text())
        self.assertEqual(str(config), report["config"])
        self.assertEqual(["index.md"], report["files"])
        self.assertEqual(text, config.read_text())

    def test_symlinked_canonical_source_fails_before_mkdocs(self) -> None:
        source = self.root / ".agents/README.md"
        source.unlink()
        outside = Path(self.temp.name) / "outside.md"
        outside.write_text("Do not read this target.\n")
        source.symlink_to(outside)
        result = self.run_docs()
        self.assertEqual(1, result.returncode)
        self.assertIn("symlink or mount", result.stderr)
        self.assertFalse(self.report.exists())

    def test_serve_reports_snapshot_and_cleans_source_after_exit(self) -> None:
        result = self.run_docs("serve")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("snapshot", result.stdout)
        self.assertFalse(Path(json.loads(self.report.read_text())["source"]).exists())

    def test_readthedocs_build_uses_ws_and_transfers_only_built_output(self) -> None:
        import yaml

        config = yaml.safe_load((ROOT / ".readthedocs.yaml").read_text())
        steps = config["build"]["jobs"]["build"]["html"]
        self.assertEqual("bash scripts/ws.sh docs build", steps[0])
        self.assertIn(
            "python -m pip install mkdocs-material",
            config["build"]["jobs"]["post_install"],
        )
        result = subprocess.run(
            ["/bin/bash", "-c", steps[0]],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        built = Path(json.loads(self.report.read_text())["settings"]["site_dir"])
        built.mkdir(parents=True)
        (built / "index.html").write_text("Verified stub output.\n")
        output = Path(self.temp.name) / "readthedocs output"
        self.env["READTHEDOCS_OUTPUT"] = str(output)
        copied = subprocess.run(
            ["/bin/bash", "-c", steps[1]],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, copied.returncode, copied.stderr)
        self.assertEqual(
            "Verified stub output.\n", (output / "html/index.html").read_text()
        )
        self.assertEqual(
            ["index.html"], sorted(path.name for path in (output / "html").iterdir())
        )

    def test_real_repository_navigation_resolves_in_prepared_sources(self) -> None:
        # The executable stub inspects sources only; no MkDocs build or publish runs.
        result = subprocess.run(
            ["/bin/bash", str(SCRIPT), "build"],
            cwd=ROOT / "docs",
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        report = json.loads(self.report.read_text())
        self.assertIn(".agents/README.md", report["files"])
        self.assertIn("docs/02.architecture/README.md", report["files"])
        self.assertFalse(Path(report["source"]).exists())

    def test_root_layout_rejects_output_overlapping_repository_sources(self) -> None:
        config = self.root / "mkdocs.yml"
        baseline = config.read_text()
        for output in (
            ".",
            "scripts",
            ".git",
            ".agents",
            ".codex",
            ".claude",
            "_workspace/diagnostics",
        ):
            with self.subTest(output=output):
                config.write_text(baseline + f'site_dir: "{output}"\n')
                result = self.run_docs()
                self.assertEqual(1, result.returncode)
                self.assertIn("output must remain", result.stderr)
                self.assertFalse(self.report.exists())
                self.assertTrue((self.root / "README.md").is_file())

    def test_configured_missing_tool_is_failure(self) -> None:
        self.env["PATH"] = "/usr/bin:/bin"
        result = self.run_docs()
        self.assertEqual(2, result.returncode)
        self.assertIn("NOT_RUN", result.stdout)
        self.assertFalse(self.report.exists())


if __name__ == "__main__":
    unittest.main()
