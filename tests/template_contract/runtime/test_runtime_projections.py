#!/usr/bin/env python3
"""Verify the provider projection bodies and their registered forms."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.runtime_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import copy_workspace


MANIFEST_PATH = ROOT / ".agents/roles/role-projections.json"
SCHEMA_PATH = ROOT / "docs/99.templates/contracts/provider-role-projections.schema.json"
RENDERER_PATH = ROOT / "scripts/harness/render-provider-projections.py"


def load_renderer():
    if not RENDERER_PATH.is_file():
        raise AssertionError(f"renderer is missing: {RENDERER_PATH}")
    spec = importlib.util.spec_from_file_location(
        "provider_projection_renderer", RENDERER_PATH
    )
    if spec is None or spec.loader is None:
        raise AssertionError(f"renderer cannot be loaded: {RENDERER_PATH}")
    module = importlib.util.module_from_spec(spec)
    _sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class ProjectionBodyTests(unittest.TestCase):
    contract = {
        "canonical_role": ".agents/roles/backend-engineer.md",
    }

    def test_rejects_comment_only_routes(self) -> None:
        errors: list[str] = []
        RUNTIME_CONTRACTS.validate_role_route(
            ".claude/agents/backend-engineer.md",
            "<!--\n"
            "Canonical role: [backend-engineer](../../.agents/roles/backend-engineer.md)\n"
            "-->",
            self.contract,
            errors,
            projection="claude",
        )
        self.assertTrue(errors)

    def test_rejects_prose_only_route_substrings(self) -> None:
        errors: list[str] = []
        RUNTIME_CONTRACTS.validate_role_route(
            ".claude/agents/backend-engineer.md",
            ".agents/roles/backend-engineer.md",
            self.contract,
            errors,
            projection="claude",
        )
        self.assertTrue(errors)

    def test_rejects_inline_code_and_escaped_role_links(self) -> None:
        role_link = "[backend-engineer](../../.agents/roles/backend-engineer.md)"
        for projection in ("claude",):
            for fake_link in (f"`{role_link}`", f"\\{role_link}"):
                with self.subTest(projection=projection, fake_link=fake_link):
                    errors: list[str] = []
                    RUNTIME_CONTRACTS.validate_role_route(
                        f"probe-{projection}",
                        f"Canonical role: {fake_link}",
                        self.contract,
                        errors,
                        projection=projection,
                    )
                    self.assertTrue(errors)

    def test_accepts_active_claude_route(self) -> None:
        samples = {
            "claude": "Canonical role: [backend-engineer](../../.agents/roles/backend-engineer.md)",
        }
        for projection, text in samples.items():
            with self.subTest(projection=projection):
                errors: list[str] = []
                RUNTIME_CONTRACTS.validate_role_route(
                    f"probe-{projection}",
                    text,
                    self.contract,
                    errors,
                    projection=projection,
                )
                self.assertEqual([], errors)

    def test_shared_role_projection_is_not_a_compatibility_surface(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown role projection"):
            RUNTIME_CONTRACTS.validate_role_route(
                "probe-shared",
                "Canonical role: [backend-engineer](../../.agents/roles/backend-engineer.md)",
                self.contract,
                [],
                projection="shared",
            )

    def test_rejects_duplicate_role_routes(self) -> None:
        # A retired persona or scope route is the stale-reference scan's.
        route = "Canonical role: [backend-engineer](../../.agents/roles/backend-engineer.md)"
        errors: list[str] = []
        RUNTIME_CONTRACTS.validate_role_route(
            "probe-claude",
            f"{route}\n{route}",
            self.contract,
            errors,
            projection="claude",
        )
        self.assertTrue(errors)

    def test_policy_headings_are_case_insensitive(self) -> None:
        errors: list[str] = []
        RUNTIME_CONTRACTS.validate_no_duplicated_role_policy(
            "probe.md", "## procedure\n\nCopied policy.", errors
        )
        self.assertTrue(errors)

    def test_policy_headings_ignore_comments_and_fenced_examples(self) -> None:
        text = "<!-- ## Procedure -->\n\n```markdown\n## Constraints\n```\n"
        errors: list[str] = []
        RUNTIME_CONTRACTS.validate_no_duplicated_role_policy("probe.md", text, errors)
        self.assertEqual([], errors)

    def test_non_closing_info_line_does_not_end_backtick_fence(self) -> None:
        text = "```markdown\n```not-a-closing-fence\n## Procedure\n```\n"
        errors: list[str] = []
        RUNTIME_CONTRACTS.validate_no_duplicated_role_policy("probe.md", text, errors)
        self.assertEqual([], errors)

    def test_commonmark_fence_marker_and_length_rules(self) -> None:
        fenced_examples = (
            "~~~markdown\n## Procedure\n~~~\n",
            "```markdown\n## Procedure\n````\n",
            "````markdown\n```\n## Procedure\n````\n",
            "   ```markdown\n## Procedure\n   ```   \n",
            "    ```markdown\n    ## Procedure\n    ```\n",
        )
        for text in fenced_examples:
            with self.subTest(text=text):
                errors: list[str] = []
                RUNTIME_CONTRACTS.validate_no_duplicated_role_policy(
                    "probe.md", text, errors
                )
                self.assertEqual([], errors)

    def test_four_space_fence_is_not_an_opener(self) -> None:
        text = "    ```markdown\n## Procedure\n```\n"
        errors: list[str] = []
        RUNTIME_CONTRACTS.validate_no_duplicated_role_policy("probe.md", text, errors)
        self.assertTrue(errors)


class RuntimeProjectionFormTests(unittest.TestCase):
    """SPEC-0059: both provider projections are registered Stage 99 forms."""

    @classmethod
    def setUpClass(cls) -> None:
        import sys

        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from scripts.lib import document_contracts as contracts

        cls.contracts = contracts
        registry, diagnostics = contracts.load_registry(
            ROOT / "docs/99.templates/registry.json", repo_root=ROOT
        )
        assert registry is not None and not diagnostics
        cls.registry = registry

    def test_each_projection_resolves_one_native_profile(self) -> None:
        cases = {
            ".claude/agents": ("*.md", "governance:claude-agent"),
            ".codex/agents": ("*.toml", "governance:codex-agent"),
            ".claude/skills": ("*/SKILL.md", "governance:claude-skill"),
            ".agents/skills": ("*/agents/openai.yaml", "governance:codex-skill"),
        }
        for directory, (pattern, profile_id) in cases.items():
            files = sorted((ROOT / directory).glob(pattern))
            self.assertTrue(files, directory)
            for path in files:
                relative = path.relative_to(ROOT).as_posix()
                matches = [
                    profile.id
                    for profile in self.registry.profiles
                    if any(
                        self.contracts._posix_glob_match(target, relative)
                        for target in profile.targets
                    )
                ]
                with self.subTest(path=relative):
                    self.assertEqual([profile_id], matches)

    def test_every_projection_keeps_its_provider_binding(self) -> None:
        offenders: list[str] = []
        for directory, pattern in (
            (".claude/agents", "*.md"),
            (".codex/agents", "*.toml"),
            (".claude/skills", "*/SKILL.md"),
            (".agents/skills", "*/agents/openai.yaml"),
        ):
            for path in sorted((ROOT / directory).glob(pattern)):
                relative = path.relative_to(ROOT).as_posix()
                diagnostics = self.contracts.validate_document(
                    self.registry,
                    path=relative,
                    text=path.read_text(encoding="utf-8"),
                )
                offenders.extend(f"{relative}: {item.code}" for item in diagnostics)
        self.assertEqual([], offenders)

    def test_a_missing_provider_binding_fails_closed(self) -> None:
        cases = {
            ".claude/agents/probe.md": "---\nmodel: sonnet\n---\n\n# probe\n",
            ".codex/agents/probe.toml": 'model = "gpt"\n',
            ".claude/skills/probe/SKILL.md": "---\nname: probe\n---\nRead common skill.\n",
            ".agents/skills/probe/agents/openai.yaml": "policy: {}\n",
        }
        for path, text in cases.items():
            with self.subTest(path=path):
                diagnostics = self.contracts.validate_document(
                    self.registry, path=path, text=text
                )
                self.assertEqual(
                    ["DOC_NATIVE_HEADER"], [item.code for item in diagnostics]
                )

    def test_a_guided_key_in_a_projection_fails_closed(self) -> None:
        """The projections are provider-owned, so governed metadata stays out.

        `forbidden_keys` on a native-format profile used to be a declaration
        no validator read. It is now checked against the file's own header.
        """

        text = (
            "---\nname: probe\ndescription: Probe adapter.\n"
            "status: active\ntype: governance/role\nmodel: sonnet\n---\n\n# probe\n"
        )
        diagnostics = self.contracts.validate_document(
            self.registry, path=".claude/agents/probe.md", text=text
        )

        self.assertEqual(
            ["DOC_NATIVE_FORBIDDEN_KEY"], [item.code for item in diagnostics]
        )
        self.assertEqual(["status", "type"], diagnostics[0].actual)

    def test_both_forms_are_registered_and_copy_ready(self) -> None:
        for profile_id, template in (
            (
                "governance:claude-agent",
                "docs/99.templates/templates/runtime/claude-agent.template.md",
            ),
            (
                "governance:codex-agent",
                "docs/99.templates/templates/runtime/codex-agent.template.toml",
            ),
        ):
            profile = next(
                item for item in self.registry.profiles if item.id == profile_id
            )
            with self.subTest(profile=profile_id):
                self.assertEqual(template, profile.template)
                self.assertEqual("native-format", profile.exception_class)
                self.assertEqual(
                    ["title", "version", "owner", "layer", "status", "updated", "type"],
                    list(profile.forbidden_keys),
                )
                self.assertEqual(
                    [],
                    self.contracts.validate_template_asset(
                        self.registry,
                        path=template,
                        text=(ROOT / template).read_text(encoding="utf-8"),
                    ),
                )


class NativeSkillHeaderTests(unittest.TestCase):
    def test_native_skill_headers_parse_both_formats(self) -> None:
        from scripts.lib.document_content import _native_skill_headers

        self.assertEqual(
            [],
            _native_skill_headers(
                "claude-skill",
                '---\nname: sample\ndescription: "Read: evidence."\n'
                "disable-model-invocation: true\n---\nRead common instructions.\n",
            ),
        )
        self.assertEqual(
            [],
            _native_skill_headers(
                "codex-skill", "policy:\n  allow_implicit_invocation: false\n"
            ),
        )

    def test_native_skill_headers_reject_permissions_and_invalid_yaml(self) -> None:
        from scripts.lib.document_content import _native_skill_headers

        claude = "---\nname: sample\ndescription: Read evidence.\ndisable-model-invocation: true\n"
        cases = [
            ("claude-skill", claude + "allowed-tools: Bash\n---\n"),
            ("claude-skill", claude + "disable-model-invocation: false\n---\n"),
            ("claude-skill", claude.replace("true", '"true"') + "---\n"),
            ("codex-skill", "policy:\n  allow_implicit_invocation: true\n"),
            (
                "codex-skill",
                "policy:\n  allow_implicit_invocation: false\n  allow_implicit_invocation: false\n",
            ),
            ("codex-skill", "policy: [\n"),
        ]
        for kind, text in cases:
            with self.subTest(kind=kind, text=text):
                self.assertTrue(_native_skill_headers(kind, text))


class SkillProjectionTests(unittest.TestCase):
    def providers(self) -> dict[str, dict]:
        return {
            name: json.loads(
                (ROOT / f".{name}/role-projections.json").read_text(encoding="utf-8")
            )
            for name in ("claude", "codex")
        }

    def make_skill(self, root: Path, name: str = "sample") -> None:
        import shutil

        templates = root / "docs/99.templates/templates/runtime"
        shutil.copytree(ROOT / "docs/99.templates/templates/runtime", templates)
        skill = root / ".agents/skills" / name / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text(
            f'---\nname: "{name}"\ndescription: "Read: bounded evidence."\n'
            'metadata:\n  governance.status: "active"\n---\n\nCommon body.\n'
        )

    def test_skill_projection_is_explicit_only_and_has_one_common_body(self) -> None:
        import yaml

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_skill(root)
            rendered = load_renderer().render_skills(
                root,
                self.providers(),
            )
            claude = root / ".claude/skills/sample/SKILL.md"
            codex = root / ".agents/skills/sample/agents/openai.yaml"
            self.assertEqual({claude, codex}, set(rendered))
            header = yaml.safe_load(rendered[claude].split("---", 2)[1])
            self.assertIs(header["disable-model-invocation"], True)
            self.assertNotIn("allowed-tools", header)
            self.assertIn("../../../.agents/skills/sample/SKILL.md", rendered[claude])
            self.assertNotIn("Common body.", rendered[claude])
            self.assertEqual(
                {"policy": {"allow_implicit_invocation": False}},
                yaml.safe_load(rendered[codex]),
            )

    def test_skill_description_can_contain_frontmatter_marker_text(self) -> None:
        import yaml

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_skill(root)
            path = root / ".agents/skills/sample/SKILL.md"
            description = "Explain before --- after"
            path.write_text(
                path.read_text().replace("Read: bounded evidence.", description)
            )
            rendered = load_renderer().render_skills(
                root,
                self.providers(),
            )
            output = rendered[root / ".claude/skills/sample/SKILL.md"]
            header = yaml.safe_load(output.split("\n---\n", 1)[0].removeprefix("---\n"))
            self.assertEqual(description, header["description"])
            self.assertIs(header["disable-model-invocation"], True)

    def test_skill_unicode_description_round_trips_in_native_adapter(self) -> None:
        import yaml

        for description in (
            "line\u0085next",
            "line\u2028next",
            "😀: note",
            "line\u007fnext",
        ):
            with self.subTest(description=description):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    self.make_skill(root)
                    source = root / ".agents/skills/sample/SKILL.md"
                    header = yaml.safe_dump(
                        {
                            "name": "sample",
                            "description": description,
                            "metadata": {"governance.status": "active"},
                        },
                        allow_unicode=False,
                        sort_keys=False,
                    )
                    source.write_text(f"---\n{header}---\n\nCommon body.\n")
                    rendered = load_renderer().render_skills(root, self.providers())
                    claude = root / ".claude/skills/sample/SKILL.md"
                    codex = root / ".agents/skills/sample/agents/openai.yaml"
                    native = yaml.safe_load(rendered[claude].split("---", 2)[1])
                    self.assertEqual(description, native["description"])
                    self.assertIs(native["disable-model-invocation"], True)
                    self.assertEqual(
                        {"policy": {"allow_implicit_invocation": False}},
                        yaml.safe_load(rendered[codex]),
                    )

    def test_mounted_skill_root_is_rejected_before_read(self) -> None:
        from unittest import mock

        renderer = load_renderer()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_skill(root)
            providers = self.providers()
            with (
                mock.patch.object(
                    Path,
                    "is_mount",
                    autospec=True,
                    side_effect=lambda path: path == root / ".agents",
                ),
                mock.patch.object(Path, "read_text") as read,
                self.assertRaisesRegex(ValueError, "mount"),
            ):
                renderer.render_skills(
                    root,
                    providers,
                )
            read.assert_not_called()

    def test_mounted_output_root_is_rejected_before_read_or_write(self) -> None:
        from unittest import mock

        renderer = load_renderer()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".claude/agents").mkdir(parents=True)
            with (
                mock.patch.object(
                    Path,
                    "is_mount",
                    autospec=True,
                    side_effect=lambda path: path == root / ".claude",
                ),
                mock.patch.object(Path, "read_text") as read_text,
                mock.patch.object(Path, "read_bytes") as read_bytes,
                mock.patch.object(Path, "write_bytes") as write,
                self.assertRaisesRegex(ValueError, "mount"),
            ):
                renderer.write_projections(
                    root, {root / ".claude/agents/sample.md": "Do not write.\n"}
                )
            read_text.assert_not_called()
            read_bytes.assert_not_called()
            write.assert_not_called()

    def test_skill_metadata_mismatch_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_skill(root)
            path = root / ".agents/skills/sample/SKILL.md"
            path.write_text(path.read_text().replace('name: "sample"', 'name: "other"'))
            with self.assertRaisesRegex(ValueError, "name must match"):
                load_renderer().render_skills(
                    root,
                    self.providers(),
                )

    def test_skill_symlink_is_rejected_before_reading_target(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_skill(root)
            path = root / ".agents/skills/sample/SKILL.md"
            path.unlink()
            path.symlink_to("/outside/SKILL.md")
            with self.assertRaisesRegex(ValueError, "symlink"):
                load_renderer().render_skills(
                    root,
                    self.providers(),
                )


class ProjectionManifestTests(unittest.TestCase):
    """Common intent, native source, and generated adapter contract."""

    def fixture(self, directory: str) -> Path:
        import shutil

        root = Path(directory)
        copy_workspace(root)
        for relative in (
            ".claude/role-projections.json",
            ".codex/role-projections.json",
        ):
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, target)
        return root

    def load(self, root: Path = ROOT):
        return load_renderer().load_projection_manifests(root)

    def test_common_manifest_is_closed_and_matches_canonical_roles(self) -> None:
        common, providers = self.load()
        role_ids = [entry["role_id"] for entry in common["roles"]]
        canonical = sorted(
            path.stem
            for path in (ROOT / ".agents/roles").glob("*.md")
            if path.name != "README.md"
        )
        self.assertEqual(canonical, role_ids)
        self.assertEqual(len(role_ids), len(set(role_ids)))
        self.assertEqual({"$schema", "schema_version", "roles"}, set(common))
        self.assertTrue(
            all(
                set(entry)
                == {"role_id", "canonical_role", "description", "model_class"}
                for entry in common["roles"]
            )
        )
        self.assertEqual({"claude", "codex"}, set(providers))
        for provider in providers.values():
            self.assertEqual(set(role_ids), set(provider["role_overrides"]))

    def test_common_and_native_schema_close_nested_objects(self) -> None:
        paths = (
            SCHEMA_PATH,
            ROOT / "docs/99.templates/contracts/claude-role-projections.schema.json",
            ROOT / "docs/99.templates/contracts/codex-role-projections.schema.json",
        )
        for path in paths:
            with self.subTest(path=path):
                schema = json.loads(path.read_text(encoding="utf-8"))
                self.assertFalse(schema["additionalProperties"])
                for name, definition in schema.get("$defs", {}).items():
                    if definition.get("type") == "object":
                        self.assertFalse(
                            definition.get("additionalProperties", True),
                            f"{path}:{name}",
                        )

    def test_rendered_bytes_match_every_tracked_adapter(self) -> None:
        renderer = load_renderer()
        common, providers = self.load()
        rendered = renderer.render_all(ROOT, common, providers)
        expected = {
            *(ROOT / ".claude/agents").glob("*.md"),
            *(ROOT / ".codex/agents").glob("*.toml"),
            *(ROOT / ".claude/skills").glob("*/SKILL.md"),
            *(ROOT / ".agents/skills").glob("*/agents/openai.yaml"),
        }
        self.assertEqual(expected, set(rendered))
        for path, contents in rendered.items():
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertEqual(path.read_text(encoding="utf-8"), contents)

    def test_check_reports_one_byte_drift_without_writing(self) -> None:
        renderer = load_renderer()
        with tempfile.TemporaryDirectory() as directory:
            root = self.fixture(directory)
            common, providers = self.load(root)
            rendered = renderer.render_all(root, common, providers)
            target = root / ".claude/agents/backend-engineer.md"
            target.write_text(target.read_text(encoding="utf-8") + "x")
            before = target.read_bytes()
            self.assertEqual(
                (".claude/agents/backend-engineer.md",),
                renderer.check_projections(root, rendered),
            )
            self.assertEqual(before, target.read_bytes())
            self.assertEqual(
                (ROOT / ".codex/config.toml").read_bytes(),
                (root / ".codex/config.toml").read_bytes(),
            )

    def test_write_updates_only_drifted_registered_adapter(self) -> None:
        renderer = load_renderer()
        with tempfile.TemporaryDirectory() as directory:
            root = self.fixture(directory)
            common, providers = self.load(root)
            rendered = renderer.render_all(root, common, providers)
            target = root / ".codex/agents/backend-engineer.toml"
            target.write_text("drift\n")
            self.assertEqual(
                (".codex/agents/backend-engineer.toml",),
                renderer.write_projections(root, rendered),
            )
            self.assertEqual(rendered[target], target.read_text(encoding="utf-8"))
            self.assertEqual(
                (ROOT / ".codex/config.toml").read_bytes(),
                (root / ".codex/config.toml").read_bytes(),
            )

    def test_write_rejects_an_unregistered_adapter(self) -> None:
        renderer = load_renderer()
        with tempfile.TemporaryDirectory() as directory:
            root = self.fixture(directory)
            common, providers = self.load(root)
            rendered = renderer.render_all(root, common, providers)
            unregistered = root / ".claude/agents/unregistered.md"
            rendered[unregistered] = "unregistered\n"
            with self.assertRaisesRegex(ValueError, "output set"):
                renderer.write_projections(root, rendered)
            self.assertFalse(unregistered.exists())

    def test_unexpected_skill_output_is_not_deleted_or_overwritten(self) -> None:
        renderer = load_renderer()
        with tempfile.TemporaryDirectory() as directory:
            root = self.fixture(directory)
            common, providers = self.load(root)
            rendered = renderer.render_all(root, common, providers)
            unknown = root / ".claude/skills/unexpected/notes.txt"
            unknown.parent.mkdir(parents=True)
            unknown.write_text("User-owned evidence.\n")
            with self.assertRaisesRegex(ValueError, "unexpected provider output"):
                renderer.write_projections(root, rendered)
            self.assertEqual("User-owned evidence.\n", unknown.read_text())

    def test_symlinked_output_is_rejected_without_modifying_target(self) -> None:
        renderer = load_renderer()
        with tempfile.TemporaryDirectory() as directory:
            root = self.fixture(directory)
            common, providers = self.load(root)
            rendered = renderer.render_all(root, common, providers)
            output = root / ".claude/agents/backend-engineer.md"
            evidence = root / "user-evidence.txt"
            evidence.write_text("Do not replace.\n")
            output.unlink()
            output.symlink_to(evidence)
            with self.assertRaisesRegex(ValueError, "symlink"):
                renderer.write_projections(root, rendered)
            self.assertEqual("Do not replace.\n", evidence.read_text())

    def test_write_reaches_a_fixed_point(self) -> None:
        renderer = load_renderer()
        with tempfile.TemporaryDirectory() as directory:
            root = self.fixture(directory)
            common, providers = self.load(root)
            rendered = renderer.render_all(root, common, providers)
            target = next(path for path in rendered if path.name == "openai.yaml")
            target.write_text("drift\n")
            self.assertEqual(
                (target.relative_to(root).as_posix(),),
                renderer.write_projections(root, rendered),
            )
            self.assertEqual((), renderer.write_projections(root, rendered))
            self.assertEqual((), renderer.check_projections(root, rendered))

    def test_cli_modes_are_mutually_exclusive(self) -> None:
        renderer = load_renderer()
        with (
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as raised,
        ):
            renderer.main(["--check", "--write"])
        self.assertEqual(2, raised.exception.code)


if __name__ == "__main__":
    unittest.main()
