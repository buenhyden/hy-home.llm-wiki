"""P07 boundaries between common intent, native choices, and derived intake."""

from __future__ import annotations

import json
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import yaml

from tests.template_contract.runtime.test_runtime_projections import load_renderer
from tests.template_contract.support.runtime_support import (
    ROOT,
    RUNTIME_CONTRACTS,
    RUNTIME_SCAN,
)
from tests.template_contract.support.workspace_support import copy_workspace


class ProviderNeutralBoundaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "fixture"
        copy_workspace(self.root)
        for relative in (
            ".codex/role-projections.json",
            ".claude/role-projections.json",
        ):
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, destination)
        self.renderer = load_renderer()

    def load(self):
        return self.renderer.load_projection_manifests(self.root)

    def test_native_choice_is_the_only_source_of_rendered_model(self) -> None:
        common, providers = self.load()
        self.assertEqual(
            {"role_id", "canonical_role", "description", "model_class"},
            set(common["roles"][0]),
        )
        baseline = self.renderer.render_all(self.root, common, providers)
        path = self.root / ".codex/agents/code-reviewer.toml"
        self.assertIn('model = "gpt-6-astra"', baseline[path])

        native = self.root / ".codex/role-projections.json"
        changed = json.loads(native.read_text(encoding="utf-8"))
        changed["classes"]["reasoning"]["model"] = "gpt-5.6-sol"
        native.write_text(json.dumps(changed), encoding="utf-8")
        common, providers = self.load()
        updated = self.renderer.render_all(self.root, common, providers)
        self.assertIn('model = "gpt-5.6-sol"', updated[path])
        self.assertNotEqual(baseline[path], updated[path])

    def test_intake_omits_upstream_model_and_effort_but_keeps_permissions(self) -> None:
        common, providers = self.load()
        configured = self.renderer.render_all(self.root, common, providers)
        codex = self.root / ".codex/role-projections.json"
        claude = self.root / ".claude/role-projections.json"
        for path in (codex, claude):
            data = json.loads(path.read_text(encoding="utf-8"))
            data["model_selection"] = "intake"
            data["classes"] = {
                key: {}
                for key in ("reasoning", "operations", "implementation", "bounded")
            }
            data["model_policy"] = {}
            path.write_text(json.dumps(data), encoding="utf-8")
        common, providers = self.load()
        intake = self.renderer.render_all(self.root, common, providers)
        codex_role = self.root / ".codex/agents/code-reviewer.toml"
        claude_role = self.root / ".claude/agents/code-reviewer.md"
        for path in (codex_role, claude_role):
            self.assertNotIn("model =", intake[path])
            self.assertNotIn("model:", intake[path])
            self.assertNotIn("reasoning_effort", intake[path])
            self.assertNotIn("effort:", intake[path])
            self.assertNotEqual(configured[path], intake[path])
        self.assertIn('sandbox_mode = "read-only"', intake[codex_role])
        self.assertIn("tools:", intake[claude_role])
        self.assertIn("Canonical role:", intake[claude_role])
        skill_paths = [path for path in configured if "/skills/" in str(path)]
        self.assertTrue(skill_paths)
        self.assertEqual(
            {path: configured[path] for path in skill_paths},
            {path: intake[path] for path in skill_paths},
        )

    def test_invalid_native_inputs_fail_before_render(self) -> None:
        cases = (
            ("provider", lambda data: data.__setitem__("provider", "claude")),
            (
                "extra-role",
                lambda data: data["role_overrides"].__setitem__("ghost", {}),
            ),
            (
                "unsafe-template",
                lambda data: data["templates"].__setitem__(
                    "role", "../../outside.toml"
                ),
            ),
            ("unknown-key", lambda data: data.__setitem__("unexpected", True)),
            (
                "implicit-skill-invocation",
                lambda data: data["skill_policy"].__setitem__(
                    "allow_implicit_invocation", True
                ),
            ),
            (
                "numeric-codex-skill-policy",
                lambda data: data["skill_policy"].__setitem__(
                    "allow_implicit_invocation", 0
                ),
            ),
            (
                "null-codex-sandbox",
                lambda data: data["role_overrides"]["code-reviewer"].__setitem__(
                    "sandbox_mode", None
                ),
            ),
        )
        path = self.root / ".codex/role-projections.json"
        original = path.read_text(encoding="utf-8")
        for label, change in cases:
            with self.subTest(case=label):
                data = json.loads(original)
                change(data)
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.load()
        path.write_text(original, encoding="utf-8")
        path.unlink()
        with self.assertRaises((ValueError, FileNotFoundError)):
            self.load()

    def test_numeric_claude_skill_policy_fails_closed(self) -> None:
        path = self.root / ".claude/role-projections.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["skill_policy"]["disable_model_invocation"] = 1
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.load()

    def test_common_role_identity_and_class_fail_closed(self) -> None:
        path = self.root / ".agents/roles/role-projections.json"
        original = path.read_text(encoding="utf-8")
        cases = (
            (
                "canonical-role",
                lambda role: role.__setitem__("canonical_role", "README.md"),
            ),
            ("model-class", lambda role: role.__setitem__("model_class", "foreign")),
            ("role-id", lambda role: role.__setitem__("role_id", "Invalid ID")),
        )
        for label, change in cases:
            with self.subTest(case=label):
                data = json.loads(original)
                change(data["roles"][0])
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.load()

    def test_native_schema_cannot_be_opened(self) -> None:
        schema = (
            self.root / "docs/99.templates/contracts/codex-role-projections.schema.json"
        )
        data = json.loads(schema.read_text(encoding="utf-8"))
        data["additionalProperties"] = True
        schema.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "schema must be closed"):
            self.load()

    def test_claude_model_cannot_inject_frontmatter_permission(self) -> None:
        path = self.root / ".claude/role-projections.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["classes"]["reasoning"]["model"] = (
            "fable\npermissionMode: bypassPermissions"
        )
        path.write_text(json.dumps(data), encoding="utf-8")
        try:
            common, providers = self.load()
            rendered = self.renderer.render_all(self.root, common, providers)
        except ValueError:
            return
        role = self.root / ".claude/agents/code-reviewer.md"
        header = yaml.safe_load(rendered[role].split("---", 2)[1])
        self.assertNotIn("permissionMode", header)
        self.assertEqual(data["classes"]["reasoning"]["model"], header["model"])

    def test_common_description_cannot_inject_frontmatter_permission(self) -> None:
        path = self.root / ".agents/roles/role-projections.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        description = "Review evidence.\npermissionMode: bypassPermissions"
        data["roles"][0]["description"] = description
        path.write_text(json.dumps(data), encoding="utf-8")
        try:
            common, providers = self.load()
            rendered = self.renderer.render_all(self.root, common, providers)
        except ValueError:
            return
        role = self.root / ".claude/agents/agent-evaluator.md"
        header = yaml.safe_load(rendered[role].split("---", 2)[1])
        self.assertNotIn("permissionMode", header)
        self.assertEqual(description, header["description"])

    def test_codex_model_fields_reject_control_characters(self) -> None:
        path = self.root / ".codex/role-projections.json"
        original = path.read_text(encoding="utf-8")
        for field in ("model", "reasoning_effort"):
            with self.subTest(field=field):
                data = json.loads(original)
                data["classes"]["reasoning"][field] = "unsafe\rnewline"
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    common, providers = self.load()
                    self.renderer.render_all(self.root, common, providers)

    def test_native_model_rejects_trailing_line_break(self) -> None:
        for provider in ("claude", "codex"):
            with self.subTest(provider=provider):
                path = self.root / f".{provider}/role-projections.json"
                original = path.read_text(encoding="utf-8")
                data = json.loads(original)
                data["classes"]["reasoning"]["model"] += "\n"
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.load()
                path.write_text(original, encoding="utf-8")

    def test_claude_opaque_model_id_remains_a_yaml_string(self) -> None:
        path = self.root / ".claude/role-projections.json"
        original = path.read_text(encoding="utf-8")
        for model in ("true", "null", "123"):
            with self.subTest(model=model):
                data = json.loads(original)
                data["classes"]["reasoning"]["model"] = model
                path.write_text(json.dumps(data), encoding="utf-8")
                common, providers = self.load()
                rendered = self.renderer.render_all(self.root, common, providers)
                role = self.root / ".claude/agents/code-reviewer.md"
                header = yaml.safe_load(rendered[role].split("---", 2)[1])
                self.assertIsInstance(header["model"], str)
                self.assertEqual(model, header["model"])

    def test_description_preserves_yaml_and_toml_scalar_meaning(self) -> None:
        path = self.root / ".agents/roles/role-projections.json"
        original = path.read_text(encoding="utf-8")
        descriptions = (
            "true",
            "#",
            "a: b",
            "line\nnext",
            "line\rnext",
            "line\u007fnext",
            "line\u0085next",
            "line\u2028next",
            "😀: note",
        )
        for description in descriptions:
            with self.subTest(description=description):
                data = json.loads(original)
                data["roles"][0]["description"] = description
                path.write_text(json.dumps(data), encoding="utf-8")
                common, providers = self.load()
                rendered = self.renderer.render_all(self.root, common, providers)
                claude = self.root / ".claude/agents/agent-evaluator.md"
                codex = self.root / ".codex/agents/agent-evaluator.toml"
                header = yaml.safe_load(rendered[claude].split("---", 2)[1])
                self.assertEqual(description, header["description"])
                self.assertNotIn("permissionMode", header)
                self.assertEqual("sonnet", header["model"])
                self.assertEqual(
                    description, tomllib.loads(rendered[codex])["description"]
                )

    def test_codex_description_del_round_trips(self) -> None:
        path = self.root / ".agents/roles/role-projections.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        description = "line\u007fnext"
        data["roles"][0]["description"] = description
        path.write_text(json.dumps(data), encoding="utf-8")
        common, providers = self.load()
        rendered = self.renderer.render_all(self.root, common, providers)
        codex = self.root / ".codex/agents/agent-evaluator.toml"
        self.assertEqual(description, tomllib.loads(rendered[codex])["description"])

    def test_literal_description_token_is_never_expanded(self) -> None:
        description = "Literal __CLAUDE_MODEL_LINE__ stays literal"
        try:
            rendered = self.renderer._replace_tokens(
                "description: __ROLE_SUMMARY__\n__CLAUDE_MODEL_LINE__",
                {
                    "__ROLE_SUMMARY__": description,
                    "__CLAUDE_MODEL_LINE__": "model: fable\n",
                },
                "claude-probe",
            )
        except ValueError:
            return
        self.assertIn(f"description: {description}\n", rendered)

    def test_runtime_contracts_accept_rendered_intake(self) -> None:
        for provider in ("codex", "claude"):
            path = self.root / f".{provider}/role-projections.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["model_selection"] = "intake"
            data["classes"] = {
                key: {}
                for key in ("reasoning", "operations", "implementation", "bounded")
            }
            data["model_policy"] = {}
            path.write_text(json.dumps(data), encoding="utf-8")
        common, providers = self.load()
        rendered = self.renderer.render_all(self.root, common, providers)
        self.renderer.write_projections(self.root, rendered)
        errors: list[str] = []
        with mock.patch.object(RUNTIME_SCAN, "ROOT", self.root):
            RUNTIME_CONTRACTS.validate_runtime_role_contracts(errors)
        self.assertEqual([], errors)

    def test_each_provider_can_choose_intake_independently(self) -> None:
        for intake_provider in ("codex", "claude"):
            with self.subTest(intake_provider=intake_provider):
                path = self.root / f".{intake_provider}/role-projections.json"
                original = path.read_text(encoding="utf-8")
                data = json.loads(original)
                data["model_selection"] = "intake"
                data["classes"] = {
                    key: {}
                    for key in ("reasoning", "operations", "implementation", "bounded")
                }
                data["model_policy"] = {}
                path.write_text(json.dumps(data), encoding="utf-8")
                try:
                    common, providers = self.load()
                    rendered = self.renderer.render_all(self.root, common, providers)
                    self.renderer.write_projections(self.root, rendered)
                    suffix = ".toml" if intake_provider == "codex" else ".md"
                    selected = rendered[
                        self.root / f".{intake_provider}/agents/code-reviewer{suffix}"
                    ]
                    self.assertNotIn("model =", selected)
                    self.assertNotIn("model:", selected)
                    errors: list[str] = []
                    with mock.patch.object(RUNTIME_SCAN, "ROOT", self.root):
                        RUNTIME_CONTRACTS.validate_runtime_role_contracts(errors)
                    self.assertEqual([], errors)
                finally:
                    path.write_text(original, encoding="utf-8")

    def test_intake_derivation_is_idempotent_after_mixed_mode(self) -> None:
        import shutil

        preview = (
            Path(self.temporary.name)
            / "_workspace/repo-support/previews/release-template"
        )
        copy_workspace(preview)
        shutil.rmtree(preview / ".git")
        for provider in ("codex", "claude"):
            native = preview / f".{provider}/role-projections.json"
            shutil.copy2(ROOT / f".{provider}/role-projections.json", native)
        codex = preview / ".codex/role-projections.json"
        data = json.loads(codex.read_text(encoding="utf-8"))
        data["model_selection"] = "intake"
        data["classes"] = {
            key: {} for key in ("reasoning", "operations", "implementation", "bounded")
        }
        data["model_policy"] = {}
        codex.write_text(json.dumps(data), encoding="utf-8")
        self.renderer.derive_intake(preview)
        first = {
            provider: (preview / f".{provider}/role-projections.json").read_bytes()
            for provider in ("codex", "claude")
        }
        self.renderer.derive_intake(preview)
        self.assertEqual(
            first,
            {
                provider: (preview / f".{provider}/role-projections.json").read_bytes()
                for provider in ("codex", "claude")
            },
        )

    def test_intake_derivation_writes_prettier_layout(self) -> None:
        preview = (
            Path(self.temporary.name)
            / "_workspace/repo-support/previews/release-template"
        )
        copy_workspace(preview)
        shutil.rmtree(preview / ".git")
        self.renderer.derive_intake(preview)
        text = (preview / ".claude/role-projections.json").read_text(encoding="utf-8")
        # Prettier keeps a scalar array that fits printWidth 100 on one line.
        self.assertNotIn('"tools": [\n', text)
        self.assertIn('"tools": ["Read", "Grep", "Glob", "Bash"', text)
        self.assertTrue(all(len(line) <= 100 for line in text.splitlines()))

    def test_unexpected_native_projection_is_reported_as_drift(self) -> None:
        common, providers = self.load()
        rendered = self.renderer.render_all(self.root, common, providers)
        extra = self.root / ".codex/agents/ghost.toml"
        extra.write_text('model = "foreign"\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unexpected provider output"):
            self.renderer.check_projections(self.root, rendered)

    def test_symlinked_native_source_is_rejected_before_read(self) -> None:
        native = self.root / ".claude/role-projections.json"
        native.unlink()
        native.symlink_to("/outside/secret.json")
        original_read = Path.read_text

        def guarded_read(path: Path, *args, **kwargs):
            if path == native:
                raise AssertionError("symlink target was read")
            return original_read(path, *args, **kwargs)

        with mock.patch.object(Path, "read_text", guarded_read):
            with self.assertRaisesRegex(ValueError, "symlink"):
                self.load()


if __name__ == "__main__":
    unittest.main()
