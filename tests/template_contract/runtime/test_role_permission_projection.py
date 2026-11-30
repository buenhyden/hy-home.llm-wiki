#!/usr/bin/env python3
"""Static contract tests for canonical role projection permission metadata.

Every canonical role declares a Claude `tools` allowlist, because omitting it
grants every tool available to subagents. The two providers restrict
differently and are not each other's parity. Claude's allowlist is tool-level:
it removes what a role's contract does not name, and cannot narrow `Bash` to
specific commands, so it never enforces path ownership. Codex's `sandbox_mode`
denies filesystem writes for the whole agent, so it stays scoped to a role whose
`Allowed Changes` section declares that it changes nothing.

A role that owns a write path therefore declares an allowlist that includes the
write tools. Restricting it there would stop it doing the work its contract
assigns, which is the failure these tests guard against in both directions.

They assert the rendered projection only. Native discovery, invocation and
permission enforcement remain separate runtime evidence.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CANONICAL_ROLES = ROOT / ".agents/roles"
CLAUDE_AGENTS = ROOT / ".claude/agents"
CODEX_AGENTS = ROOT / ".codex/agents"

# Tools that can change tracked repository content. A role that declares no
# allowed change must not receive one of these through inheritance.
WRITE_TOOLS = ("Write", "Edit", "NotebookEdit")

# Tools that reach outside the repository. Evidence gathered from outside is
# Researcher's disjoint responsibility under role-activation.md rule 3, so a
# role that owns a write path does not also carry them.
EXTERNAL_TOOLS = frozenset({"WebFetch", "WebSearch"})

# The phrases a canonical role uses to declare that it owns no change. They are
# matched against the role's own `Allowed Changes` section, never against a
# summary, so a description edit cannot silently widen a role's permissions.
NO_CHANGE_DECLARATIONS = (
    "none. this role is read-only.",
    "none. this role generates messages only.",
)


def allowed_changes(role_path: Path) -> str:
    """Return the role's `Allowed Changes` section body."""

    text = role_path.read_text(encoding="utf-8")
    match = re.search(
        r"^## Allowed Changes\n(.*?)^## ",
        text,
        flags=re.MULTILINE | re.DOTALL,
    )
    if match is None:
        raise AssertionError(f"{role_path.name} has no Allowed Changes section")
    return match.group(1).strip()


def declares_no_change(role_path: Path) -> bool:
    """Report whether the role declares that it changes nothing at all."""

    body = allowed_changes(role_path)
    entries = [
        line.lstrip("- ").strip().lower() for line in body.splitlines() if line.strip()
    ]
    return len(entries) == 1 and entries[0] in NO_CHANGE_DECLARATIONS


def claude_frontmatter(path: Path) -> dict[str, str]:
    """Parse the flat scalar frontmatter of a rendered Claude adapter."""

    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise AssertionError(f"{path.name} has no frontmatter")
    _, header, _ = text.split("---\n", 2)
    fields: dict[str, str] = {}
    for line in header.splitlines():
        if not line.strip():
            continue
        key, separator, value = line.partition(":")
        if not separator:
            raise AssertionError(f"{path.name} has a non-scalar frontmatter line")
        fields[key.strip()] = value.strip()
    return fields


def granted_tools(adapter_path: Path) -> set[str]:
    """Return the tool names a rendered Claude adapter grants."""

    raw = claude_frontmatter(adapter_path).get("tools", "")
    return {entry.strip() for entry in raw.split(",") if entry.strip()}


def codex_fields(path: Path) -> dict[str, str]:
    """Parse the top-level single-line assignments of a Codex adapter."""

    fields: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r'([a-z_]+) = "(.*)"', line)
        if match:
            fields[match.group(1)] = match.group(2)
    return fields


def canonical_role_ids() -> list[str]:
    return sorted(
        path.stem for path in CANONICAL_ROLES.glob("*.md") if path.name != "README.md"
    )


class ReadOnlyRoleProjectionTests(unittest.TestCase):
    """A role that declares no allowed change receives a restricted runtime."""

    def test_at_least_one_role_declares_no_change(self) -> None:
        """Guard the corpus: an empty selection would pass every test below."""

        declaring = [
            role_id
            for role_id in canonical_role_ids()
            if declares_no_change(CANONICAL_ROLES / f"{role_id}.md")
        ]
        self.assertTrue(
            declaring,
            "no canonical role declares an empty Allowed Changes section; "
            "the permission projection tests would be vacuous",
        )

    def test_claude_adapter_declares_a_tool_allowlist(self) -> None:
        """Omitting `tools` grants every tool available to subagents."""

        offenders: list[str] = []
        for role_id in canonical_role_ids():
            adapter = CLAUDE_AGENTS / f"{role_id}.md"
            fields = claude_frontmatter(adapter)
            if "tools" not in fields:
                offenders.append(f"{adapter.name}: inherits every subagent tool")
        self.assertEqual([], offenders)

    def test_claude_allowlist_excludes_write_tools(self) -> None:
        offenders: list[str] = []
        for role_id in canonical_role_ids():
            if not declares_no_change(CANONICAL_ROLES / f"{role_id}.md"):
                continue
            adapter = CLAUDE_AGENTS / f"{role_id}.md"
            granted = {
                entry.strip()
                for entry in claude_frontmatter(adapter).get("tools", "").split(",")
                if entry.strip()
            }
            for tool in WRITE_TOOLS:
                if tool in granted:
                    offenders.append(f"{adapter.name}: grants {tool}")
        self.assertEqual([], offenders)

    def test_codex_adapter_declares_a_read_only_sandbox(self) -> None:
        """Omitting `sandbox_mode` inherits the parent session's sandbox."""

        offenders: list[str] = []
        for role_id in canonical_role_ids():
            if not declares_no_change(CANONICAL_ROLES / f"{role_id}.md"):
                continue
            adapter = CODEX_AGENTS / f"{role_id}.toml"
            sandbox = codex_fields(adapter).get("sandbox_mode")
            if sandbox != "read-only":
                offenders.append(f"{adapter.name}: sandbox_mode={sandbox!r}")
        self.assertEqual([], offenders)

    def test_a_changing_role_declares_a_write_capable_allowlist(self) -> None:
        """A role that owns a write path must keep the tools it writes with."""

        offenders: list[str] = []
        for role_id in canonical_role_ids():
            if declares_no_change(CANONICAL_ROLES / f"{role_id}.md"):
                continue
            granted = granted_tools(CLAUDE_AGENTS / f"{role_id}.md")
            missing = [tool for tool in ("Write", "Edit") if tool not in granted]
            if missing:
                offenders.append(f"{role_id}: allowlist withholds {missing}")
        self.assertEqual([], offenders)

    def test_a_changing_role_keeps_its_inherited_codex_sandbox(self) -> None:
        """`sandbox_mode` denies writes agent-wide, so it stays read-only only."""

        offenders: list[str] = []
        for role_id in canonical_role_ids():
            if declares_no_change(CANONICAL_ROLES / f"{role_id}.md"):
                continue
            codex = codex_fields(CODEX_AGENTS / f"{role_id}.toml")
            if "sandbox_mode" in codex:
                offenders.append(f"{role_id}: Codex sandbox on a changing role")
        self.assertEqual([], offenders)

    def test_external_retrieval_is_limited_to_read_only_roles(self) -> None:
        """A role that owns a write path does not also reach outside the repo."""

        offenders: list[str] = []
        for role_id in canonical_role_ids():
            if declares_no_change(CANONICAL_ROLES / f"{role_id}.md"):
                continue
            granted = granted_tools(CLAUDE_AGENTS / f"{role_id}.md")
            reaching = sorted(granted & EXTERNAL_TOOLS)
            if reaching:
                offenders.append(f"{role_id}: grants {reaching}")
        self.assertEqual([], offenders)


class ActivationBoundaryTests(unittest.TestCase):
    """Provider availability does not activate an unchosen application stack."""

    def test_backend_and_frontend_require_intake_stack_and_owned_paths(self) -> None:
        for role_id in ("backend-engineer", "frontend-engineer"):
            with self.subTest(role=role_id):
                text = (CANONICAL_ROLES / f"{role_id}.md").read_text()
                hard_stops = text.split("## Hard Stops", 1)[1].split("## Handoffs", 1)[
                    0
                ]
                self.assertRegex(hard_stops, r"(?i)intake")
                self.assertRegex(hard_stops, r"(?i)stack")
                self.assertRegex(hard_stops, r"(?i)owned.*paths|paths.*owned")

    def test_git_commit_role_remains_message_only(self) -> None:
        role = CANONICAL_ROLES / "git-commit.md"
        text = role.read_text()
        self.assertIn("None. This role generates messages only.", allowed_changes(role))
        prohibited = text.split("## Prohibited Changes", 1)[1].split(
            "## Hard Stops", 1
        )[0]
        self.assertRegex(prohibited, r"(?i)staging.*committing")
        self.assertNotIn("without separate authorization", prohibited)


class PermissionManifestFailClosedTests(unittest.TestCase):
    """A malformed permission field stops rendering instead of widening it."""

    @classmethod
    def setUpClass(cls) -> None:
        import importlib.util

        renderer_path = ROOT / "scripts/harness/render-provider-projections.py"
        spec = importlib.util.spec_from_file_location(
            "provider_projection_renderer_permissions", renderer_path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        cls.renderer = module
        cls.schema = {
            "properties": {
                "tools": {"items": {"pattern": "^[A-Za-z][A-Za-z0-9_]*$"}},
                "sandbox_mode": {"enum": ["read-only"]},
            }
        }

    def assert_rejected(self, projection: dict[str, object], reason: str) -> None:
        with self.assertRaises(ValueError, msg=reason):
            self.renderer._validate_permission_fields(
                projection, self.schema, "roles[0].claude"
            )

    def test_rejects_a_non_array_or_empty_allowlist(self) -> None:
        self.assert_rejected({"tools": "Read"}, "a bare string is not an allowlist")
        self.assert_rejected({"tools": []}, "an empty allowlist grants nothing")

    def test_rejects_a_malformed_or_repeated_tool_entry(self) -> None:
        self.assert_rejected({"tools": ["Read", ""]}, "an empty entry")
        self.assert_rejected({"tools": ["Read", "Bash(rm)"]}, "a command expression")
        self.assert_rejected({"tools": ["Read", "Read"]}, "a repeated entry")

    def test_rejects_an_unlisted_sandbox_mode(self) -> None:
        self.assert_rejected(
            {"sandbox_mode": "workspace-write"},
            "only a restricting sandbox may be projected",
        )

    def test_accepts_an_omitted_or_well_formed_field(self) -> None:
        for projection in (
            {},
            {"tools": ["Read", "Grep"]},
            {"sandbox_mode": "read-only"},
        ):
            with self.subTest(projection=projection):
                self.renderer._validate_permission_fields(
                    projection, self.schema, "roles[0].claude"
                )


if __name__ == "__main__":
    unittest.main()
