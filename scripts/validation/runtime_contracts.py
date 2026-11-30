#!/usr/bin/env python3
"""Validate native provider runtime settings and adapter contracts."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import json
import re
import subprocess
import sys
import tomllib
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime_scan  # noqa: E402
from runtime_scan import (  # noqa: E402
    display_path,
    strip_nonsemantic_markdown,
)

SETTINGS = runtime_scan.ROOT / ".claude/settings.json"


CLAUDE_SETTINGS_KEYS = frozenset({"autoMemoryEnabled", "permissions", "hooks"})


CLAUDE_PERMISSION_KEYS = frozenset(
    {"allow", "ask", "deny", "disableBypassPermissionsMode"}
)


# Secret rules follow the gitignored secret paths, so the tracked
# `.env.example` stays readable; an allow rule cannot carve out of a deny.
CLAUDE_DENY_BASELINE = (
    "Bash(rm -rf:*)",
    "Bash(curl -X DELETE:*)",
    "Bash(rtk rm -rf:*)",
    "Bash(rtk curl -X DELETE:*)",
    "Bash(rm -fr:*)",
    "Bash(rtk rm -fr:*)",
    "Read(.env)",
    "Read(.env.local)",
    "Read(.env.production)",
    "Read(secrets/**)",
    "Read(**/*.pem)",
    "Read(**/*.key)",
    "Read(~/.ssh/**)",
    "Read(~/.aws/**)",
    "Read(~/.config/gh/hosts.yml)",
    "Read(~/.codex/auth.json)",
    "Edit(.env)",
    "Edit(.env.local)",
    "Edit(.env.production)",
    "Edit(secrets/**)",
)


# Protected Git and GitHub actions prompt instead of being denied, so an
# action the user approved can still run. The rtk forms match the command
# rewriting some maintainers use.
CLAUDE_ASK_BASELINE = tuple(
    f"Bash({prefix}{command}:*)"
    for command in (
        "git commit",
        "git push",
        "git tag",
        "git remote",
        "git reset --hard",
        "git clean",
        "gh pr create",
        "gh pr merge",
        "gh release",
        "gh repo edit",
    )
    for prefix in ("", "rtk ")
)


CLAUDE_HOOK_ENTRY_KEYS = frozenset({"matcher", "hooks"})


CLAUDE_COMMAND_HOOK_KEYS = frozenset({"type", "command", "timeout"})


CLAUDE_SESSION_START_COMMAND = (
    'bash "$CLAUDE_PROJECT_DIR/.claude/hooks/session-start.sh"'
)


CLAUDE_FRONTMATTER_FIELD_ORDER = ("name", "description", "model")
# A permission field is optional because omitting it is a distinct runtime
# meaning: Claude grants every subagent tool when `tools` is absent. Every
# canonical role declares one, so an absent allowlist is a defect the routing
# control reports rather than a shape this contract refuses. `effort` is
# optional because a model without effort control takes no effort line.
CLAUDE_FRONTMATTER_OPTIONAL_FIELDS = ("effort", "tools")
CLAUDE_FRONTMATTER_KEY_ORDER = (
    CLAUDE_FRONTMATTER_FIELD_ORDER + CLAUDE_FRONTMATTER_OPTIONAL_FIELDS
)


FORBIDDEN_ROLE_POLICY_HEADINGS = (
    "## Role definition",
    "## Procedure",
    "## Constraints",
    "## File references",
)


FORBIDDEN_ROLE_POLICY_BLOCKS = (
    "this wrapper adds no behavior of its own",
    "follow the canonical role's procedure",
    "stay within the imported governance role",
)


LOCAL_PATH_PATTERNS = [
    re.compile(r"\$CLAUDE_PROJECT_DIR/([A-Za-z0-9_./-]+)"),
    re.compile(r"\bbash\s+(scripts/[A-Za-z0-9_./-]+)"),
    re.compile(r"\bpython3\s+(scripts/[A-Za-z0-9_./-]+)"),
]


def frontmatter_value(path: Path, key: str) -> str | None:
    """Return one scalar from simple document frontmatter."""

    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    if not text.startswith("---\n"):
        return None
    for line in text.split("---", 2)[1].splitlines():
        if line.startswith(f"{key}:"):
            return line.split(":", 1)[1].strip().strip('"').strip("'")
    return None


def load_projection_contracts(
    errors: list[str],
) -> tuple[ModuleType | None, dict | None, dict | None, dict[str, dict[str, str]]]:
    """Load the renderer, common intent, native metadata, and role contracts."""

    renderer_path = runtime_scan.ROOT / "scripts/harness/render-provider-projections.py"
    spec = importlib.util.spec_from_file_location(
        "provider_projection_renderer_runtime", renderer_path
    )
    if spec is None or spec.loader is None:
        errors.append("provider projection renderer cannot be loaded")
        return None, None, None, {}
    renderer = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(renderer)
        common, providers = renderer.load_projection_manifests(runtime_scan.ROOT)
    except (OSError, UnicodeError, ValueError) as exc:
        errors.append(f"provider projection manifests cannot be loaded: {exc}")
        return None, None, None, {}

    contracts = {
        role["role_id"]: {"canonical_role": role["canonical_role"]}
        for role in common["roles"]
    }
    return renderer, common, providers, contracts


def load_role_contracts(errors: list[str]) -> dict[str, dict[str, str]]:
    """Load runtime projection contracts from the closed provider manifest."""

    _renderer, _common, _providers, contracts = load_projection_contracts(errors)
    return contracts


def parse_claude_scalar(
    raw_value: str, rel_path: str, field: str, errors: list[str]
) -> str | None:
    if raw_value != raw_value.strip() or not raw_value:
        errors.append(f"{rel_path} field {field} has an invalid YAML scalar")
        return None
    if raw_value.startswith('"'):
        try:
            value = json.loads(raw_value)
        except json.JSONDecodeError as exc:
            errors.append(
                f"{rel_path} field {field} has an invalid quoted YAML scalar: {exc.msg}"
            )
            return None
        if not isinstance(value, str) or not value:
            errors.append(f"{rel_path} field {field} must be a non-empty string scalar")
            return None
        return value
    if raw_value.startswith("'"):
        if len(raw_value) < 2 or not raw_value.endswith("'"):
            errors.append(f"{rel_path} field {field} has an invalid quoted YAML scalar")
            return None
        inner = raw_value[1:-1]
        if not inner or "'" in inner.replace("''", ""):
            errors.append(f"{rel_path} field {field} has an invalid quoted YAML scalar")
            return None
        return inner.replace("''", "'")
    if raw_value[0] in "[{|>&*!%@`" or re.search(r":(?:\s|$)|\s#", raw_value):
        errors.append(f"{rel_path} field {field} has an invalid plain YAML scalar")
        return None
    return raw_value


def parse_claude_frontmatter(
    path: Path, errors: list[str]
) -> tuple[dict[str, str], str]:
    rel_path = display_path(path)
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        errors.append(f"{rel_path} must start with YAML frontmatter")
        return {}, text
    try:
        closing_index = lines.index("---", 1)
    except ValueError:
        errors.append(f"{rel_path} has unterminated YAML frontmatter")
        return {}, text

    fields: dict[str, str] = {}
    seen_keys: list[str] = []
    for line_number, line in enumerate(lines[1:closing_index], start=2):
        match = re.fullmatch(r"([a-z][a-z0-9_-]*):[ \t]+(.+)", line)
        if not match:
            errors.append(
                f"{rel_path} has invalid flat YAML frontmatter at line "
                f"{line_number}: {line}"
            )
            continue
        key, raw_value = match.groups()
        seen_keys.append(key)
        if key not in CLAUDE_FRONTMATTER_KEY_ORDER:
            errors.append(f"{rel_path} has unsupported Claude frontmatter key {key}")
            continue
        if key in fields:
            errors.append(f"{rel_path} duplicates frontmatter key {key}")
            continue
        parsed_value = parse_claude_scalar(raw_value, rel_path, key, errors)
        if parsed_value is not None:
            fields[key] = parsed_value
    present = set(seen_keys)
    expected_keys = [key for key in CLAUDE_FRONTMATTER_KEY_ORDER if key in present]
    if seen_keys != expected_keys:
        errors.append(
            f"{rel_path} frontmatter keys must be exactly ordered as {expected_keys}"
        )
    return fields, "\n".join(lines[closing_index + 1 :])


def validate_role_route(
    rel_path: str,
    text: str,
    contract: dict[str, str],
    errors: list[str],
    *,
    projection: str,
) -> None:
    active_text = strip_nonsemantic_markdown(text)
    role_path = contract["canonical_role"]
    role_id = Path(role_path).stem
    if projection == "claude":
        role_destination = f"../../{role_path}"
        role_pattern = re.compile(
            rf"(?m)^Canonical role: \[{re.escape(role_id)}\]"
            rf"\({re.escape(role_destination)}\)$"
        )
    elif projection == "codex":
        role_pattern = re.compile(rf"(?m)^Canonical role: {re.escape(role_path)}$")
    else:
        raise ValueError(f"unknown role projection: {projection}")
    route_count = len(role_pattern.findall(active_text))
    if route_count != 1:
        errors.append(
            f"{rel_path} must contain exactly one active route to {role_path}; "
            f"found {route_count}"
        )


def validate_no_duplicated_role_policy(
    rel_path: str, text: str, errors: list[str]
) -> None:
    active_text = strip_nonsemantic_markdown(text)
    heading_names = tuple(
        heading.removeprefix("## ") for heading in FORBIDDEN_ROLE_POLICY_HEADINGS
    )
    heading_pattern = re.compile(
        rf"(?mi)^[ \t]{{0,3}}#{{2,6}}[ \t]+"
        rf"({'|'.join(re.escape(name) for name in heading_names)})"
        r"[ \t]*#*[ \t]*$"
    )
    for match in heading_pattern.finditer(active_text):
        errors.append(
            f"{rel_path} duplicates Stage 00 policy heading `## {match.group(1)}`"
        )
    lowered = " ".join(active_text.lower().split())
    for block in FORBIDDEN_ROLE_POLICY_BLOCKS:
        if block in lowered:
            errors.append(f"{rel_path} duplicates Stage 00 policy text `{block}`")


def validate_role_inventories(
    contracts: dict[str, dict[str, str]], errors: list[str]
) -> None:
    expected = set(contracts)
    surfaces = {
        ".claude/agents": {
            path.stem for path in (runtime_scan.ROOT / ".claude/agents").glob("*.md")
        },
        ".codex/agents": {
            path.stem for path in (runtime_scan.ROOT / ".codex/agents").glob("*.toml")
        },
    }
    for rel_dir, actual in surfaces.items():
        if actual != expected:
            errors.append(
                f"{rel_dir} must match canonical roles; "
                f"missing={sorted(expected - actual)}, "
                f"unexpected={sorted(actual - expected)}"
            )


def validate_claude_role(
    role_id: str, contract: dict[str, str], errors: list[str], *, model_selection: str
) -> dict[str, str]:
    path = runtime_scan.ROOT / f".claude/agents/{role_id}.md"
    if not path.is_file():
        return {}
    fields, body = parse_claude_frontmatter(path, errors)
    rel_path = str(path.relative_to(runtime_scan.ROOT))
    required = (
        ("name", "description", "model")
        if model_selection == "configured"
        else ("name", "description")
    )
    for field in required:
        if not fields.get(field):
            errors.append(f"{rel_path} is missing required Claude field {field}")
    if fields.get("name") != role_id:
        errors.append(f"{rel_path} name must equal its filename role ID")
    validate_claude_tools(rel_path, fields, errors)
    validate_role_route(rel_path, body, contract, errors, projection="claude")
    validate_no_duplicated_role_policy(rel_path, body, errors)
    return fields


def validate_claude_tools(
    rel_path: str, fields: dict[str, str], errors: list[str]
) -> None:
    """Refuse the `Skill` tool, which Claude Code deprecates in `tools`."""

    tools = [tool.strip() for tool in fields.get("tools", "").split(",")]
    if "Skill" in tools:
        errors.append(
            f"{rel_path} lists the deprecated Skill tool; roles read SKILL.md "
            "through the bootstrap route"
        )


def validate_codex_role(
    role_id: str,
    contract: dict[str, str],
    errors: list[str],
    *,
    model_selection: str,
) -> None:
    path = runtime_scan.ROOT / f".codex/agents/{role_id}.toml"
    if not path.is_file():
        return
    rel_path = str(path.relative_to(runtime_scan.ROOT))
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        errors.append(f"{rel_path} is invalid TOML: {exc}")
        return
    for field in (
        "name",
        "description",
        "developer_instructions",
    ):
        if not isinstance(data.get(field), str) or not data[field].strip():
            errors.append(f"{rel_path} is missing required Codex field {field}")
    if data.get("name") != role_id:
        errors.append(f"{rel_path} name must equal its filename role ID")
    for field in ("model", "model_reasoning_effort"):
        value = data.get(field)
        if model_selection == "configured" and (
            not isinstance(value, str) or not value
        ):
            errors.append(f"{rel_path} is missing required Codex field {field}")
        if model_selection == "intake" and field in data:
            errors.append(f"{rel_path} intake adapter must omit {field}")
    instructions = data.get("developer_instructions", "")
    validate_role_route(rel_path, instructions, contract, errors, projection="codex")
    validate_no_duplicated_role_policy(rel_path, instructions, errors)


def validate_runtime_role_contracts(errors: list[str]) -> None:
    renderer, common, providers, contracts = load_projection_contracts(errors)
    if not contracts:
        return
    assert renderer is not None and common is not None and providers is not None
    try:
        rendered = renderer.render_all(runtime_scan.ROOT, common, providers)
        drift = renderer.check_projections(runtime_scan.ROOT, rendered)
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
        errors.append(f"provider projections cannot be rendered: {exc}")
        drift = ()
    for rel_path in drift:
        errors.append(f"{rel_path} does not match its rendered provider projection")

    validate_role_inventories(contracts, errors)
    for role_id, contract in sorted(contracts.items()):
        canonical_path = runtime_scan.ROOT / contract["canonical_role"]
        if frontmatter_value(canonical_path, "model") is not None:
            errors.append(
                f"{contract['canonical_role']} canonical role must be provider-neutral; "
                "move model projection to provider adapters"
            )
        fields = validate_claude_role(
            role_id,
            contract,
            errors,
            model_selection=providers["claude"]["model_selection"],
        )
        if providers["claude"]["model_selection"] == "intake":
            for field in ("model", "effort"):
                if field in fields:
                    errors.append(
                        f".claude/agents/{role_id}.md intake adapter must omit {field}"
                    )
        validate_codex_role(
            role_id,
            contract,
            errors,
            model_selection=providers["codex"]["model_selection"],
        )


def load_settings(errors: list[str]) -> dict:
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.append(".claude/settings.json is missing")
        return {}
    except json.JSONDecodeError as exc:
        errors.append(f".claude/settings.json is invalid JSON: {exc}")
        return {}

    if not isinstance(data, dict):
        errors.append(".claude/settings.json must contain a JSON object")
        return {}
    return data


def validate_exact_keys(
    value: dict, expected: frozenset[str], location: str, errors: list[str]
) -> None:
    actual = set(value)
    if actual != expected:
        errors.append(
            f"{location} keys must be exactly {sorted(expected)}; "
            f"missing={sorted(expected - actual)}, "
            f"unexpected={sorted(actual - expected)}"
        )


def validate_permissions(settings: dict, errors: list[str]) -> None:
    permissions = settings.get("permissions")
    if not isinstance(permissions, dict):
        errors.append("permissions must be an object")
        return

    validate_exact_keys(permissions, CLAUDE_PERMISSION_KEYS, "permissions", errors)

    for key in ("allow", "ask", "deny"):
        values = permissions.get(key)
        if not isinstance(values, list) or not all(
            isinstance(value, str) and value for value in values
        ):
            errors.append(f"permissions.{key} must be a list of non-empty strings")
    if permissions.get("allow") != []:
        errors.append("permissions.allow must be empty for the tracked baseline")
    if permissions.get("ask") != list(CLAUDE_ASK_BASELINE):
        errors.append(
            "permissions.ask must exactly match the protected Git and GitHub baseline"
        )
    if permissions.get("deny") != list(CLAUDE_DENY_BASELINE):
        errors.append(
            "permissions.deny must exactly match the destructive and secret baseline"
        )
    if permissions.get("disableBypassPermissionsMode") != "disable":
        errors.append('permissions.disableBypassPermissionsMode must be "disable"')


def referenced_local_paths(command: str) -> set[Path]:
    paths: set[Path] = set()
    for pattern in LOCAL_PATH_PATTERNS:
        for match in pattern.findall(command):
            paths.add(runtime_scan.ROOT / match)
    return paths


def event_commands(hooks: dict, event: str) -> list[str]:
    commands: list[str] = []
    entries = hooks.get(event)
    if not isinstance(entries, list):
        return commands

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        entry_hooks = entry.get("hooks")
        if not isinstance(entry_hooks, list):
            continue
        for hook in entry_hooks:
            if not isinstance(hook, dict):
                continue
            command = hook.get("command")
            if isinstance(command, str) and command:
                commands.append(command)
    return commands


def normalized_shell_command(command: str) -> str | None:
    if "\r" in command or "\n" in command:
        return None
    return re.sub(r"[ \t]+", " ", command).strip(" \t")


def validate_hooks(settings: dict, errors: list[str]) -> None:
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        errors.append("hooks must be an object")
        return

    configured_events = set(hooks)
    if configured_events != {"SessionStart"}:
        errors.append("hooks must configure only advisory SessionStart")

    for event, entries in hooks.items():
        if not isinstance(entries, list) or not entries:
            errors.append(f"hooks.{event} must be a non-empty list")
            continue

        for entry_index, entry in enumerate(entries):
            location = f"hooks.{event}[{entry_index}]"
            if not isinstance(entry, dict):
                errors.append(f"{location} must be an object")
                continue

            validate_exact_keys(entry, CLAUDE_HOOK_ENTRY_KEYS, location, errors)

            matcher = entry.get("matcher")
            if matcher != "*":
                errors.append(f"{location}.matcher must be exactly '*'")

            entry_hooks = entry.get("hooks")
            if not isinstance(entry_hooks, list) or not entry_hooks:
                errors.append(f"{location}.hooks must be a non-empty list")
                continue

            for hook_index, hook in enumerate(entry_hooks):
                hook_location = f"{location}.hooks[{hook_index}]"
                if not isinstance(hook, dict):
                    errors.append(f"{hook_location} must be an object")
                    continue

                validate_exact_keys(
                    hook, CLAUDE_COMMAND_HOOK_KEYS, hook_location, errors
                )

                if hook.get("type") != "command":
                    errors.append(f"{hook_location}.type must be 'command'")

                command = hook.get("command")
                if not isinstance(command, str) or not command:
                    errors.append(f"{hook_location}.command must be a non-empty string")
                    continue

                timeout = hook.get("timeout")
                if type(timeout) is not int or timeout != 15:
                    errors.append(f"{hook_location}.timeout must be exactly 15")

                for local_path in sorted(referenced_local_paths(command)):
                    if not local_path.exists():
                        rel = local_path.relative_to(runtime_scan.ROOT)
                        errors.append(
                            f"{hook_location}.command references missing {rel}"
                        )

    commands = event_commands(hooks, "SessionStart")
    if len(commands) != 1:
        errors.append("hooks.SessionStart must configure exactly one command")
    elif normalized_shell_command(commands[0]) != CLAUDE_SESSION_START_COMMAND:
        errors.append(
            "hooks.SessionStart command must be exactly the provider-local "
            "session script"
        )


def validate_claude_settings(settings: dict, errors: list[str]) -> None:
    validate_exact_keys(settings, CLAUDE_SETTINGS_KEYS, "settings", errors)
    # Provider memory is non-authoritative; the project never enables native
    # auto memory as a second, provider-private context store.
    if settings.get("autoMemoryEnabled") is not False:
        errors.append("settings autoMemoryEnabled must be false")
    validate_permissions(settings, errors)
    validate_hooks(settings, errors)


def validate_forbidden_artifact_names(errors: list[str]) -> None:
    result = subprocess.run(
        [
            "git",
            "-C",
            str(runtime_scan.ROOT),
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        errors.append("unable to inspect repository file names for transient artifacts")
        return

    for rel_path in result.stdout.split("\0"):
        if not rel_path:
            continue
        basename = Path(rel_path).name
        if basename.startswith("temp_") or any(
            marker in basename for marker in ("_new", "_old", "_backup")
        ):
            errors.append(
                f"forbidden temporary/comparison/backup artifact name exists: {rel_path}"
            )


def validate_local_settings_separation(errors: list[str]) -> None:
    result = subprocess.run(
        [
            "git",
            "-C",
            str(runtime_scan.ROOT),
            "ls-files",
            "--error-unmatch",
            ".claude/settings.local.json",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    if result.returncode == 0:
        errors.append(".claude/settings.local.json must not be tracked")


def validate_codex_runtime_surface(errors: list[str]) -> None:
    """Allow only the adopted Codex index, native source, and role adapters."""

    codex_root = runtime_scan.ROOT / ".codex"
    if not codex_root.is_dir() or codex_root.is_symlink():
        return
    validate_codex_config(codex_root / "config.toml", errors)
    for path in codex_root.rglob("*"):
        rel_path = path.relative_to(runtime_scan.ROOT).as_posix()
        if path.is_symlink():
            pass
        elif path.is_dir() and rel_path == ".codex/agents":
            continue
        elif path.is_file() and rel_path in {
            ".codex/README.md",
            ".codex/config.toml",
            ".codex/role-projections.json",
        }:
            continue
        elif (
            path.is_file()
            and rel_path.startswith(".codex/agents/")
            and rel_path.count("/") == 2
            and rel_path.endswith(".toml")
        ):
            continue
        errors.append(
            f"{rel_path}: .codex may contain only README.md, config.toml, "
            "role-projections.json, and Codex runtime agent files"
        )


CODEX_CONFIG = {"memories": {"generate_memories": False, "use_memories": False}}


def validate_codex_config(path: Path, errors: list[str]) -> None:
    """The project config only turns native Codex memory off; nothing else."""

    if not path.is_file() or path.is_symlink():
        errors.append(".codex/config.toml must exist and disable native memories")
        return
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as error:
        errors.append(f".codex/config.toml cannot be parsed: {error}")
        return
    if config != CODEX_CONFIG:
        errors.append(
            ".codex/config.toml must contain exactly [memories] "
            "generate_memories = false and use_memories = false"
        )


def validate_runtime_contracts() -> int:
    errors: list[str] = []
    validate_runtime_role_contracts(errors)
    settings = load_settings(errors)
    validate_claude_settings(settings, errors)
    validate_forbidden_artifact_names(errors)
    validate_local_settings_separation(errors)
    validate_codex_runtime_surface(errors)

    if errors:
        print("Runtime contract validation failed:")
        for error in errors:
            print(f"[RUNTIME_CONTRACT] {error}")
        return 1

    print("Runtime contract validation passed.")
    return 0
