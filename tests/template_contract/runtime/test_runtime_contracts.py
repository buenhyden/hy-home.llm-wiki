#!/usr/bin/env python3
"""Verify runtime ownership, provider boundaries, and Claude frontmatter."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import os
import io
import re
import shutil
import subprocess
import unittest

from tests.template_contract.support.runtime_support import *  # noqa: F401,F403
from tests.template_contract.support.runtime_support import RUNTIME_BOUNDARIES
from tests.template_contract.support.workspace_support import copy_workspace, run
from scripts.validation import workspace_inventory


EXPECTED_NAMESPACES = {
    "contracts": {"RUNTIME"},
    "harness-contract": {"HARNESS"},
    "skill-quality": {"SKILL"},
    "doc-governance": {"ROUTER"},
}


def diagnostic_namespaces(output: str) -> set[str]:
    """Return owner prefixes from machine-identifiable diagnostic lines."""

    return set(re.findall(r"(?m)^\[([A-Z]+)_[A-Z0-9_]+\]", output))


class RuntimeOwnershipTests(unittest.TestCase):
    def test_direct_command_reader_uses_h2_or_h3_section_only(self) -> None:
        for heading in ("##", "###"):
            with self.subTest(heading=heading):
                readme = (
                    f"{heading} Direct Commands\n"
                    "`bash scripts/ws.sh`\n"
                    "`python3 scripts/validation/runtime.py contracts`\n"
                    "### Other Commands\n"
                    "`bash scripts/unrelated.sh`\n"
                )
                self.assertEqual(
                    {"ws.sh", "validation/runtime.py"},
                    workspace_inventory._direct_command_scripts(readme),
                )

    def test_runtime_members_have_one_owner_and_direct_dispatch(
        self,
    ) -> None:
        owner = ROOT / "scripts/validation/runtime.py"
        self.assertTrue(owner.is_file(), "runtime.py must own runtime validation")
        self.assertEqual(owner, VALIDATOR_PATH)

        dispatches = {
            "runtime-contracts": "contracts",
            "harness-contract": "harness-contract",
            "skill-quality": "skill-quality",
            "doc-governance": "doc-governance",
        }
        for member, command in dispatches.items():
            with self.subTest(member=member):
                self.assertEqual(
                    ("python3", "scripts/validation/runtime.py", command),
                    PROFILES.LEAVES[member].argv,
                )

    def test_harness_library_names_the_runtime_owner(self) -> None:
        library = (ROOT / ".agents/governance/harness-library.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("scripts/validation/runtime.py", library)

    def test_each_seeded_defect_has_one_public_command_owner(self) -> None:
        def provider_route(root: Path) -> None:
            adapter = root / ".claude/agents/backend-engineer.md"
            source = adapter.read_text(encoding="utf-8")
            current = ".agents/roles/backend-engineer.md"
            self.assertIn(current, source)
            adapter.write_text(
                source.replace(
                    current,
                    ".agents/roles/seeded-missing.md",
                    1,
                ),
                encoding="utf-8",
            )

        def retired_harness_surface(root: Path) -> None:
            (root / ".agent").mkdir(parents=True)

        def malformed_skill(root: Path) -> None:
            skill = root / ".agents/skills/spec-driven-sdlc/SKILL.md"
            skill.write_text(
                skill.read_text(encoding="utf-8").replace(
                    "## Purpose", "## Missing Purpose", 1
                ),
                encoding="utf-8",
            )

        def root_router(root: Path) -> None:
            router = root / "AGENTS.md"
            source = router.read_text(encoding="utf-8")
            current = ".agents/governance/bootstrap.md"
            self.assertIn(current, source)
            router.write_text(
                source.replace(
                    current,
                    ".agents/governance/seeded-missing.md",
                    1,
                ),
                encoding="utf-8",
            )

        cases = {
            "provider-route": (provider_route, "contracts"),
            "retired-harness-surface": (
                retired_harness_surface,
                "harness-contract",
            ),
            "malformed-skill": (malformed_skill, "skill-quality"),
            "root-router": (root_router, "doc-governance"),
        }
        for label, (mutate, expected_owner) in cases.items():
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                copy_workspace(root)
                mutate(root)
                observed: dict[str, set[str]] = {}
                for command in EXPECTED_NAMESPACES:
                    result = run(
                        [
                            sys.executable,
                            "scripts/validation/runtime.py",
                            command,
                        ],
                        cwd=root,
                    )
                    namespaces = diagnostic_namespaces(result.stdout + result.stderr)
                    if namespaces:
                        observed[command] = namespaces

                self.assertEqual(
                    {expected_owner: EXPECTED_NAMESPACES[expected_owner]},
                    observed,
                )

    def test_cli_preserves_handler_and_invalid_argument_exit_boundaries(self) -> None:
        for status in (0, 1, 2):
            with self.subTest(status=status):
                handler = mock.Mock(return_value=status)
                with mock.patch.dict(RUNTIME.COMMANDS, {"probe": handler}):
                    self.assertEqual(status, RUNTIME.main(["probe"]))
                handler.assert_called_once_with()

        for arguments in ([], ["unknown"], ["contracts", "extra"]):
            with self.subTest(arguments=arguments):
                stderr = io.StringIO()
                with mock.patch("sys.stderr", stderr):
                    self.assertEqual(2, RUNTIME.main(arguments))
                self.assertTrue(stderr.getvalue())


class NativeProviderBoundaryTests(unittest.TestCase):
    def test_forbidden_entry_inspection_error_fails_closed(self) -> None:
        path = Path("uninspectable-provider-surface")
        with mock.patch.object(
            Path,
            "lstat",
            side_effect=PermissionError("locked provider mount"),
        ):
            self.assertTrue(RUNTIME_SCAN.filesystem_entry_exists(path))

    def test_runtime_rejects_broken_root_provider_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "GEMINI.md").symlink_to("missing-target")
            git_result = mock.Mock(returncode=0, stdout="", stderr="")
            errors: list[str] = []
            with (
                mock.patch.object(RUNTIME_SCAN, "ROOT", root),
                mock.patch.object(
                    RUNTIME_SCAN.subprocess, "run", return_value=git_result
                ),
            ):
                RUNTIME_BOUNDARIES.validate_forbidden_surfaces(errors)

        self.assertTrue(any("GEMINI.md" in error for error in errors), errors)

    def test_harness_rejects_broken_retired_provider_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            provider = root / "docs/00.agent-governance/providers/gemini.md"
            provider.parent.mkdir(parents=True)
            provider.symlink_to("missing-target")
            errors: list[str] = []

            with mock.patch.object(RUNTIME_SCAN, "ROOT", root):
                RUNTIME_BOUNDARIES.validate_forbidden_surfaces(errors)

        self.assertTrue(
            any("docs/00.agent-governance" in error for error in errors), errors
        )

    def test_codex_surface_rejects_unlisted_directories_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / ".codex/agents").mkdir(parents=True)
            shutil.copy2(ROOT / ".codex/config.toml", root / ".codex/config.toml")
            (root / ".codex/hooks").mkdir()
            (root / ".codex/agents/nested").mkdir()
            (root / ".codex/link").symlink_to("missing-target")
            (root / ".codex/agents/linked.toml").symlink_to("missing-target")
            errors: list[str] = []
            with mock.patch.object(RUNTIME_SCAN, "ROOT", root):
                RUNTIME_CONTRACTS.validate_codex_runtime_surface(errors)

        rejected = {error.split(":", 1)[0] for error in errors}
        self.assertEqual(
            {
                ".codex/hooks",
                ".codex/agents/nested",
                ".codex/link",
                ".codex/agents/linked.toml",
            },
            rejected,
        )

    def test_each_retired_root_is_rejected_as_any_entry_type(self) -> None:
        makers = {
            "file": lambda path: path.write_text("", encoding="utf-8"),
            "directory": lambda path: path.mkdir(),
            "symlink": lambda path: path.symlink_to("missing-target"),
        }
        for relative in RUNTIME_SCAN.RETIRED_ROOTS:
            for kind, make in makers.items():
                with (
                    self.subTest(root=relative, kind=kind),
                    tempfile.TemporaryDirectory() as temp_dir,
                ):
                    root = Path(temp_dir)
                    path = root / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    make(path)
                    errors: list[str] = []
                    with mock.patch.object(RUNTIME_SCAN, "ROOT", root):
                        RUNTIME_BOUNDARIES.validate_forbidden_surfaces(errors)
                    self.assertTrue(any(relative in error for error in errors), errors)

    def test_runtime_uses_only_native_provider_surfaces(self) -> None:
        errors: list[str] = []
        RUNTIME_SCAN.validate_common_authority(errors)
        self.assertEqual([], errors)

    def test_tracked_agent_inventory_is_not_hidden_by_filesystem_overlay(self) -> None:
        result = mock.Mock(returncode=0, stdout=".agents/agents/role.md\0")
        errors: list[str] = []
        with mock.patch.object(RUNTIME_SCAN.subprocess, "run", return_value=result):
            self.assertEqual(
                [".agents/agents/role.md"],
                RUNTIME_SCAN.tracked_paths_under(".agents", errors),
            )
        self.assertEqual([], errors)

    def test_tracked_agent_inventory_fails_closed_when_git_inspection_fails(
        self,
    ) -> None:
        result = mock.Mock(returncode=128, stdout="", stderr="fatal: probe")
        errors: list[str] = []
        with mock.patch.object(RUNTIME_SCAN.subprocess, "run", return_value=result):
            self.assertEqual([], RUNTIME_SCAN.tracked_paths_under(".agents", errors))
        self.assertTrue(any("git ls-files" in error for error in errors), errors)

    def test_git_failure_fails_harness_inventory_check_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / ".agents").mkdir()
            git_failure = mock.Mock(returncode=128, stdout="", stderr="fatal: probe")
            output = io.StringIO()
            with (
                mock.patch.object(RUNTIME_SCAN, "ROOT", root),
                mock.patch.object(
                    RUNTIME_SCAN.subprocess, "run", return_value=git_failure
                ),
                mock.patch("sys.stdout", output),
            ):
                status = RUNTIME_BOUNDARIES.validate_harness_contract()
        self.assertEqual(1, status)
        self.assertIn("git ls-files", output.getvalue())

    def test_common_root_rejects_unregistered_entry_types_in_harness_contract(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            agents_root = root / ".agents"
            agents_root.mkdir()
            nested = agents_root / "nested"
            nested.mkdir()
            (nested / "untracked.md").write_text("retired\n", encoding="utf-8")
            regular_file = agents_root / "untracked.md"
            regular_file.write_text("retired\n", encoding="utf-8")
            symlink = agents_root / "untracked-link"
            symlink.symlink_to("missing-target")
            git_result = mock.Mock(returncode=0, stdout="", stderr="")
            errors: list[str] = []
            with (
                mock.patch.object(RUNTIME_SCAN, "ROOT", root),
                mock.patch.object(
                    RUNTIME_SCAN.subprocess, "run", return_value=git_result
                ),
            ):
                RUNTIME_BOUNDARIES.validate_forbidden_surfaces(errors)

        self.assertTrue(
            any(".agents/nested" in error for error in errors),
            errors,
        )
        self.assertTrue(
            any(".agents/untracked.md" in error for error in errors),
            errors,
        )
        self.assertTrue(
            any(".agents/untracked-link" in error for error in errors),
            errors,
        )

    def test_common_root_inspection_error_fails_harness_contract_closed(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / ".agents").mkdir()
            git_result = mock.Mock(returncode=0, stdout="", stderr="")
            errors: list[str] = []
            with (
                mock.patch.object(RUNTIME_SCAN, "ROOT", root),
                mock.patch.object(
                    RUNTIME_SCAN.subprocess, "run", return_value=git_result
                ),
                mock.patch.object(
                    Path,
                    "iterdir",
                    side_effect=PermissionError("locked provider mount"),
                ),
            ):
                RUNTIME_BOUNDARIES.validate_forbidden_surfaces(errors)

        self.assertTrue(
            any(
                "unable to inspect common authority .agents" in error
                for error in errors
            ),
            errors,
        )

    def test_empty_common_root_is_rejected_by_harness_contract(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / ".agents").mkdir()
            git_result = mock.Mock(returncode=0, stdout="", stderr="")
            errors: list[str] = []
            with (
                mock.patch.object(RUNTIME_SCAN, "ROOT", root),
                mock.patch.object(
                    RUNTIME_SCAN.subprocess, "run", return_value=git_result
                ),
            ):
                RUNTIME_BOUNDARIES.validate_forbidden_surfaces(errors)

        self.assertTrue(any(".agents" in error for error in errors), errors)

    def test_claude_hooks_are_advisory_and_provider_local(self) -> None:
        settings = json.loads(
            (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
        )
        self.assertEqual({"SessionStart"}, set(settings["hooks"]))
        self.assertEqual("*", settings["hooks"]["SessionStart"][0]["matcher"])
        self.assertEqual(
            15,
            settings["hooks"]["SessionStart"][0]["hooks"][0]["timeout"],
        )
        commands = RUNTIME_CONTRACTS.event_commands(settings["hooks"], "SessionStart")
        self.assertEqual(1, len(commands))
        self.assertIn(".claude/hooks/session-start.sh", commands[0])
        self.assertEqual([], settings["permissions"]["allow"])

    def test_codex_runtime_requires_memory_off_project_config(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / ".codex/agents").mkdir(parents=True)
            errors: list[str] = []
            with mock.patch.object(RUNTIME_SCAN, "ROOT", root):
                RUNTIME_CONTRACTS.validate_codex_runtime_surface(errors)
            self.assertTrue(any("must exist" in error for error in errors), errors)

            shutil.copy2(ROOT / ".codex/config.toml", root / ".codex/config.toml")
            errors = []
            with mock.patch.object(RUNTIME_SCAN, "ROOT", root):
                RUNTIME_CONTRACTS.validate_codex_runtime_surface(errors)
            self.assertEqual([], errors)

        output = io.StringIO()
        with mock.patch("sys.stdout", output):
            result = RUNTIME_CONTRACTS.validate_runtime_contracts()
        self.assertEqual(0, result, output.getvalue())

    def test_claude_settings_rejects_removed_destructive_deny(self) -> None:
        settings = json.loads(
            (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
        )
        settings["permissions"]["deny"].pop()
        errors: list[str] = []

        RUNTIME_CONTRACTS.validate_claude_settings(settings, errors)

        self.assertTrue(any("permissions.deny" in error for error in errors), errors)

    def test_claude_settings_denies_secrets_and_asks_before_protected_actions(
        self,
    ) -> None:
        settings = json.loads(
            (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
        )
        permissions = settings["permissions"]
        for rule in ("Read(.env)", "Read(~/.ssh/**)", "Edit(.env)"):
            self.assertIn(rule, permissions["deny"])
        for rule in ("Bash(git push:*)", "Bash(gh pr merge:*)"):
            self.assertIn(rule, permissions["ask"])
        self.assertEqual("disable", permissions["disableBypassPermissionsMode"])
        mutations = {
            "secret-deny": lambda p: p["deny"].remove("Read(.env)"),
            "protected-ask": lambda p: p["ask"].remove("Bash(git push:*)"),
            "ask-to-allow": lambda p: p["allow"].append("Bash(git push:*)"),
            "bypass-mode": lambda p: p.__setitem__(
                "disableBypassPermissionsMode", "enable"
            ),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                changed = json.loads(json.dumps(settings))
                mutate(changed["permissions"])
                errors: list[str] = []
                RUNTIME_CONTRACTS.validate_claude_settings(changed, errors)
                self.assertTrue(any("permissions" in error for error in errors), errors)

    def test_claude_settings_requires_native_auto_memory_off(self) -> None:
        settings = json.loads(
            (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
        )
        for value in (True, None):
            with self.subTest(value=value):
                changed = dict(settings)
                if value is None:
                    changed.pop("autoMemoryEnabled")
                else:
                    changed["autoMemoryEnabled"] = value
                errors: list[str] = []
                RUNTIME_CONTRACTS.validate_claude_settings(changed, errors)
                self.assertTrue(
                    any("autoMemoryEnabled" in error for error in errors), errors
                )

    def test_claude_settings_rejects_session_suffix_and_unapproved_keys(
        self,
    ) -> None:
        baseline = json.loads(
            (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
        )
        mutations = {
            "command-suffix": lambda settings: settings["hooks"]["SessionStart"][0][
                "hooks"
            ][0].__setitem__(
                "command",
                "bash $CLAUDE_PROJECT_DIR/.claude/hooks/session-start.sh && true",
            ),
            "command-line-feed": lambda settings: settings["hooks"]["SessionStart"][0][
                "hooks"
            ][0].__setitem__(
                "command",
                "bash $CLAUDE_PROJECT_DIR/.claude/hooks/session-start.sh\ntrue",
            ),
            "command-carriage-return": lambda settings: settings["hooks"][
                "SessionStart"
            ][0]["hooks"][0].__setitem__(
                "command",
                "bash $CLAUDE_PROJECT_DIR/.claude/hooks/session-start.sh\rtrue",
            ),
            "matcher": lambda settings: settings["hooks"]["SessionStart"][
                0
            ].__setitem__("matcher", "startup"),
            "timeout": lambda settings: settings["hooks"]["SessionStart"][0]["hooks"][
                0
            ].__setitem__("timeout", 30),
            "top-level-key": lambda settings: settings.__setitem__("env", {}),
            "permissions-key": lambda settings: settings["permissions"].__setitem__(
                "ask", []
            ),
            "entry-key": lambda settings: settings["hooks"]["SessionStart"][
                0
            ].__setitem__("blocking", False),
            "hook-key": lambda settings: settings["hooks"]["SessionStart"][0]["hooks"][
                0
            ].__setitem__("statusMessage", "probe"),
            "extra-event": lambda settings: settings["hooks"].__setitem__(
                "PreToolUse", copy.deepcopy(settings["hooks"]["SessionStart"])
            ),
            "extra-command": lambda settings: settings["hooks"]["SessionStart"][0][
                "hooks"
            ].append(copy.deepcopy(settings["hooks"]["SessionStart"][0]["hooks"][0])),
        }
        for label, mutate in mutations.items():
            with self.subTest(label=label):
                settings = copy.deepcopy(baseline)
                mutate(settings)
                errors: list[str] = []
                RUNTIME_CONTRACTS.validate_claude_settings(settings, errors)
                self.assertTrue(errors)

    def test_claude_session_command_accepts_only_normalized_native_command(
        self,
    ) -> None:
        settings = json.loads(
            (ROOT / ".claude/settings.json").read_text(encoding="utf-8")
        )
        settings["hooks"]["SessionStart"][0]["hooks"][0]["command"] = (
            '\t bash  \t"$CLAUDE_PROJECT_DIR/.claude/hooks/session-start.sh" \t'
        )
        errors: list[str] = []

        RUNTIME_CONTRACTS.validate_claude_settings(settings, errors)

        self.assertEqual([], errors)

    def test_codex_runtime_rejects_project_config_beyond_memory_off(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / ".codex/agents").mkdir(parents=True)
            (root / ".codex/config.toml").write_text(
                (ROOT / ".codex/config.toml").read_text(encoding="utf-8")
                + 'model = "gpt-6-astra"\n',
                encoding="utf-8",
            )
            errors: list[str] = []
            with mock.patch.object(RUNTIME_SCAN, "ROOT", root):
                RUNTIME_CONTRACTS.validate_codex_runtime_surface(errors)
        self.assertTrue(any(".codex/config.toml" in error for error in errors), errors)

    def test_claude_adapter_refuses_the_deprecated_skill_tool(self) -> None:
        errors: list[str] = []
        RUNTIME_CONTRACTS.validate_claude_tools(
            ".claude/agents/probe.md", {"tools": "Read, Skill"}, errors
        )
        self.assertEqual(1, len(errors))
        self.assertIn("Skill", errors[0])

        clean: list[str] = []
        for path in sorted((ROOT / ".claude/agents").glob("*.md")):
            fields, _body = RUNTIME_CONTRACTS.parse_claude_frontmatter(path, clean)
            RUNTIME_CONTRACTS.validate_claude_tools(path.name, fields, clean)
        self.assertEqual([], clean)


class NativeModelBoundaryTests(unittest.TestCase):
    def test_markdown_model_defaults_are_not_a_runtime_parser(self) -> None:
        self.assertFalse(hasattr(RUNTIME_CONTRACTS, "policy_default_models"))
        self.assertTrue(callable(RUNTIME_CONTRACTS.validate_codex_runtime_surface))


class ClaudeFrontmatterTests(unittest.TestCase):
    def parse(self, frontmatter: str) -> tuple[dict[str, str], list[str]]:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "backend-engineer.md"
            path.write_text(
                f"---\n{frontmatter}---\n# backend-engineer\n", encoding="utf-8"
            )
            errors: list[str] = []
            fields, _body = RUNTIME_CONTRACTS.parse_claude_frontmatter(path, errors)
        return fields, errors

    def test_accepts_exact_three_key_contract(self) -> None:
        fields, errors = self.parse(
            "name: backend-engineer\n"
            "description: Backend implementation specialist.\n"
            "model: sonnet\n"
        )
        self.assertEqual([], errors)
        self.assertEqual(
            {
                "name": "backend-engineer",
                "description": "Backend implementation specialist.",
                "model": "sonnet",
            },
            fields,
        )

    def test_rejects_unmatched_quote(self) -> None:
        _fields, errors = self.parse(
            "name: backend-engineer\n"
            "description: Backend implementation specialist.\n"
            'model: "sonnet\n'
        )
        self.assertTrue(any("model" in error and "scalar" in error for error in errors))

    def test_rejects_mapping_like_colon_scalar(self) -> None:
        _fields, errors = self.parse(
            "name: backend-engineer\n"
            "description: role: backend implementation\n"
            "model: sonnet\n"
        )
        self.assertTrue(
            any("description" in error and "scalar" in error for error in errors)
        )

    def test_rejects_duplicate_or_extra_keys(self) -> None:
        for invalid in (
            "name: backend-engineer\n"
            "description: Backend implementation specialist.\n"
            "model: sonnet\n"
            "model: opus\n",
            "name: backend-engineer\n"
            "description: Backend implementation specialist.\n"
            "model: sonnet\n"
            "disallowedtools: Write\n",
            "name: backend-engineer\n"
            "description: Backend implementation specialist.\n"
            "model: sonnet\n"
            "tools: Read\n"
            "tools: Grep\n",
        ):
            with self.subTest(invalid=invalid):
                _fields, errors = self.parse(invalid)
                self.assertTrue(errors)

    def test_rejects_an_out_of_order_permission_field(self) -> None:
        """`tools` is optional, but it still has one position in the order."""

        _fields, errors = self.parse(
            "name: backend-engineer\n"
            "tools: Read\n"
            "description: Backend implementation specialist.\n"
            "model: sonnet\n"
        )
        self.assertTrue(any("exactly ordered" in error for error in errors))

    def test_accepts_the_optional_permission_field_in_position(self) -> None:
        fields, errors = self.parse(
            "name: backend-engineer\n"
            "description: Backend implementation specialist.\n"
            "model: sonnet\n"
            "tools: Read, Grep, Glob, Bash\n"
        )
        self.assertEqual([], errors)
        self.assertEqual("Read, Grep, Glob, Bash", fields["tools"])

    def test_rejects_missing_closing_delimiter(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "backend-engineer.md"
            path.write_text(
                "---\nname: backend-engineer\n"
                "description: Backend implementation specialist.\n"
                "model: sonnet\n",
                encoding="utf-8",
            )
            errors: list[str] = []
            RUNTIME_CONTRACTS.parse_claude_frontmatter(path, errors)
        self.assertTrue(any("unterminated" in error for error in errors))


class CanonicalRoleInventoryTests(unittest.TestCase):
    def test_role_contracts_derive_from_canonical_role_files(self) -> None:
        errors: list[str] = []
        contracts = RUNTIME_CONTRACTS.load_role_contracts(errors)
        self.assertEqual([], errors)
        expected = {
            path.stem
            for path in (ROOT / ".agents/roles").glob("*.md")
            if path.name != "README.md"
        }
        self.assertEqual(expected, set(contracts))
        for role_id, contract in contracts.items():
            self.assertEqual(
                f".agents/roles/{role_id}.md",
                contract["canonical_role"],
            )

    def test_runtime_role_owner_reports_generated_projection_drift(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_workspace(root)
            target = root / ".claude/agents/backend-engineer.md"
            target.write_text(
                target.read_text(encoding="utf-8") + "x", encoding="utf-8"
            )
            errors: list[str] = []
            with mock.patch.object(RUNTIME_SCAN, "ROOT", root):
                RUNTIME_CONTRACTS.validate_runtime_role_contracts(errors)

        self.assertEqual(
            [
                ".claude/agents/backend-engineer.md does not match its "
                "rendered provider projection"
            ],
            errors,
        )


class ClaudeSessionHookTests(unittest.TestCase):
    def fixture(self, directory: str) -> tuple[Path, dict[str, str]]:
        root = Path(directory) / "project with spaces"
        hook = root / ".claude/hooks/session-start.sh"
        hook.parent.mkdir(parents=True)
        shutil.copy2(ROOT / ".claude/hooks/session-start.sh", hook)
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "add", ".claude"], check=True)
        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("GIT_")
        }
        environment["CLAUDE_PROJECT_DIR"] = str(root)
        return root, environment

    def test_registered_command_handles_spaces_without_disclosing_paths(self) -> None:
        settings = json.loads((ROOT / ".claude/settings.json").read_text())
        command = settings["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        with tempfile.TemporaryDirectory() as directory:
            root, environment = self.fixture(directory)
            (root / "private\nfilename").write_text("test\n")
            result = subprocess.run(
                ["bash", "-c", command],
                cwd=directory,
                env=environment,
                capture_output=True,
                text=True,
                timeout=5,
            )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("Changed files: 2\n", result.stdout)
        self.assertNotIn("private", result.stdout + result.stderr)

    def test_repeated_subdirectory_calls_ignore_untrusted_event_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, environment = self.fixture(directory)
            nested = root / "nested"
            nested.mkdir()
            before = (root / ".git/index").read_bytes()
            results = [
                subprocess.run(
                    ["bash", str(root / ".claude/hooks/session-start.sh")],
                    cwd=nested,
                    env=environment,
                    input=payload,
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                for payload in ("", "{malformed", '{"event":"private-event"}')
            ]
            self.assertEqual(before, (root / ".git/index").read_bytes())
        self.assertTrue(all(result.returncode == 0 for result in results))
        self.assertEqual(1, len({result.stdout for result in results}))
        self.assertNotIn("private-event", "".join(r.stdout + r.stderr for r in results))

    def test_caller_timeout_bounds_a_stalled_hook_command(self) -> None:
        # This proves a caller deadline, not native provider timeout delivery.
        with tempfile.TemporaryDirectory() as directory:
            root, environment = self.fixture(directory)
            fake_bin = Path(directory) / "bin"
            fake_bin.mkdir()
            git = fake_bin / "git"
            git.write_text("#!/bin/sh\nexec sleep 2\n")
            git.chmod(0o755)
            with self.assertRaises(subprocess.TimeoutExpired):
                subprocess.run(
                    ["bash", str(root / ".claude/hooks/session-start.sh")],
                    env={
                        **environment,
                        "PATH": str(fake_bin) + os.pathsep + environment["PATH"],
                    },
                    capture_output=True,
                    text=True,
                    timeout=0.1,
                )

    def test_invalid_or_foreign_project_root_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, environment = self.fixture(directory)
            foreign = Path(directory) / "foreign"
            subprocess.run(["git", "init", "-q", str(foreign)], check=True)
            for target in (str(Path(directory) / "missing"), str(foreign)):
                with self.subTest(target=target):
                    result = subprocess.run(
                        ["bash", str(root / ".claude/hooks/session-start.sh")],
                        env={**environment, "CLAUDE_PROJECT_DIR": target},
                        capture_output=True,
                        text=True,
                        timeout=5,
                    )
                    self.assertEqual(
                        1, result.returncode, result.stdout + result.stderr
                    )
                    self.assertNotIn("Authority:", result.stdout)

    def test_git_failure_is_not_reported_as_zero_changes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, environment = self.fixture(directory)
            fake_bin = Path(directory) / "bin"
            fake_bin.mkdir()
            git = fake_bin / "git"
            git.write_text("#!/bin/sh\nexit 73\n")
            git.chmod(0o755)
            result = subprocess.run(
                ["bash", str(root / ".claude/hooks/session-start.sh")],
                env={
                    **environment,
                    "PATH": str(fake_bin) + os.pathsep + environment["PATH"],
                },
                capture_output=True,
                text=True,
                timeout=5,
            )
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertNotIn("Changed files:", result.stdout)


if __name__ == "__main__":
    unittest.main()
