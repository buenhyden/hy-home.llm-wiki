#!/usr/bin/env python3
"""Public CLI for governed validation profiles."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from collections.abc import Callable, Sequence

import profiles
from validation_impact import (
    ImpactError,
    prepared_index,
    select_impact,
    verify_prepared_index,
)


def _parse_profile(arguments: Sequence[str]) -> tuple[str | None, str | None]:
    if not arguments:
        return "full", None
    if arguments[0] != "--profile":
        return None, "ERROR: unknown validate argument"
    if len(arguments) == 1 or not arguments[1]:
        return None, "ERROR: --profile requires a profile name"
    if len(arguments) > 2:
        return None, "ERROR: unknown validate argument"
    profile = arguments[1]
    if profile not in profiles.PROFILES:
        return None, "ERROR: unknown validation profile"
    return profile, None


def main(
    arguments: Sequence[str] | None = None,
    *,
    profile_runner: Callable[..., int] = profiles.run_profile,
    prerequisite_checker: Callable[[str], int] = profiles.check_prerequisites,
) -> int:
    """Parse validate arguments, render diagnostics, and return process status."""
    values = list(sys.argv[1:] if arguments is None else arguments)
    if values[:2] == ["--profile", "changed"]:
        return _changed_main(values[2:])
    if values[:2] == ["--profile", "lint-format"]:
        return _lint_format_main(
            values[2:],
            profile_runner=profile_runner,
            prerequisite_checker=prerequisite_checker,
        )
    profile, error = _parse_profile(values)
    if error is not None:
        print(error, file=sys.stderr)
        return 2
    assert profile is not None
    prerequisite_status = prerequisite_checker(profile)
    if prerequisite_status != 0:
        return prerequisite_status

    def render_header(member: str) -> None:
        print(f"=== validation profile: {profile} / {member} ===", flush=True)

    return profile_runner(profile, before_member=render_header)


def _lint_format_main(
    arguments: list[str],
    *,
    profile_runner: Callable[..., int],
    prerequisite_checker: Callable[[str], int],
) -> int:
    """Require an exact committed base for the publication format defense."""
    if (
        len(arguments) != 2
        or arguments[0] != "--base"
        or re.fullmatch(r"[0-9a-f]{40}", arguments[1]) is None
    ):
        print(
            "ERROR: lint-format requires --base with a full commit SHA.",
            file=sys.stderr,
        )
        return 2
    base = arguments[1]
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("GIT_")
    }
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    try:
        result = subprocess.run(
            ("git", "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}"),
            cwd=profiles.ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        result = None
    if result is None or result.returncode != 0 or result.stdout.strip() != base:
        print("ERROR: lint-format --base is not an existing commit.", file=sys.stderr)
        return 1
    prerequisite_status = prerequisite_checker("lint-format")
    if prerequisite_status != 0:
        return prerequisite_status

    def render_header(member: str) -> None:
        print(f"=== validation profile: lint-format / {member} ===", flush=True)

    return profile_runner("lint-format", before_member=render_header, base=base)


def _changed_main(arguments: list[str]) -> int:
    """Handle the exact opt-in impact route and its non-executing plan."""
    base: str | None = None
    format_name = "text"
    format_seen = False
    plan_only = False
    stage = "author"
    stage_seen = False
    index = 0
    while index < len(arguments):
        option = arguments[index]
        if option in {"--base", "--format", "--stage"}:
            if index + 1 >= len(arguments):
                print(f"ERROR: {option} requires a value", file=sys.stderr)
                return 2
            value = arguments[index + 1]
            if option == "--base" and base is None:
                base = value
            elif option == "--format" and not format_seen:
                format_name = value
                format_seen = True
            elif option == "--stage" and not stage_seen:
                stage = value
                stage_seen = True
            else:
                print("ERROR: duplicate validate argument", file=sys.stderr)
                return 2
            index += 2
        elif option == "--plan" and not plan_only:
            plan_only = True
            index += 1
        else:
            print("ERROR: unknown validate argument", file=sys.stderr)
            return 2
    if (
        base is None
        or format_name not in {"text", "json"}
        or stage not in {"author", "commit", "pr"}
    ):
        print(
            "ERROR: changed validation requires --base, --stage author|commit|pr, "
            "and --format text|json",
            file=sys.stderr,
        )
        return 2
    if not base or base.startswith("-") or any(ord(char) < 32 for char in base):
        print("ERROR: --base requires a commit revision", file=sys.stderr)
        return 2
    try:
        if stage == "commit":
            with prepared_index(profiles.ROOT) as prepared:
                selection = select_impact(base, stage=stage, prepared=prepared)
                return _consume_selection(
                    selection, format_name, plan_only, stage, prepared
                )
        selection = (
            select_impact(base, stage=stage) if stage_seen else select_impact(base)
        )
        return _consume_selection(selection, format_name, plan_only, stage, None)
    except ImpactError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


def _consume_selection(selection, format_name, plan_only, stage, prepared) -> int:
    if format_name == "json":
        print(json.dumps(selection.as_dict(), ensure_ascii=True, sort_keys=True))
    else:
        print(
            f"validation input: {selection.input}; base: {selection.base}; stage: {stage}"
        )
        print(f"resolved base: {selection.resolved_base or 'unavailable'}")
        print(f"fallback: {selection.fallback_profile or 'none'}")
        print(f"changed paths: {len(selection.changed_paths)}")
        for path in selection.changed_paths:
            print(f"  {path!r}")
        print(f"selected leaves: {len(selection.members)}")
        for member in selection.members:
            print(f"  {member}")
        for reason in selection.reasons:
            print(f"reason: {reason}")
        for tool in selection.required_tools:
            version = f" {tool.version}" if tool.version is not None else ""
            print(f"tool: {tool.name}{version} ({tool.kind})")
    if plan_only:
        return 0
    if stage == "commit":
        assert prepared is not None
        with _candidate_environment(prepared[1], prepared[0]):
            result = _run_changed_selection(selection, stage, prepared[1])
            verify_prepared_index(prepared[1], prepared[0])
            return result
    return _run_changed_selection(selection, stage, profiles.ROOT)


def _run_changed_selection(selection, stage: str, candidate_root) -> int:
    # Author fallback retains full/release's schema and template prerequisites.
    # The changed route additionally requires every selected observation to be
    # executable, including leaves optional under legacy direct profiles.
    if selection.fallback_profile is not None and stage == "author":
        prerequisite_status = (
            profiles.check_prerequisites(
                selection.fallback_profile, root=candidate_root
            )
            if stage == "commit"
            else profiles.check_prerequisites(selection.fallback_profile)
        )
        if prerequisite_status != 0:
            return prerequisite_status
    prerequisite_status = (
        profiles.check_selected_prerequisites(selection.members, root=candidate_root)
        if stage == "commit"
        else profiles.check_selected_prerequisites(selection.members)
    )
    if prerequisite_status != 0:
        return prerequisite_status

    def render_header(member: str) -> None:
        print(f"=== validation profile: changed / {member} ===", flush=True)

    kwargs = {"before_member": render_header, "base": selection.resolved_base}
    if stage == "commit":
        kwargs["root"] = candidate_root
    return profiles.run_selected_members(selection.members, **kwargs)


@contextmanager
def _candidate_environment(root, candidate):
    """Bind subprocess validators to staged bytes, ignoring ambient Git redirects."""
    previous = {
        key: value for key, value in os.environ.items() if key.startswith("GIT_")
    }
    previous_root = os.environ.get("PROJECT_TEMPLATE_ROOT")
    previous_candidate = os.environ.get("PROJECT_TEMPLATE_PREPARED_TREE")
    for key in previous:
        os.environ.pop(key, None)
    os.environ["GIT_NO_REPLACE_OBJECTS"] = "1"
    os.environ["PROJECT_TEMPLATE_ROOT"] = os.fspath(root)
    os.environ["PROJECT_TEMPLATE_PREPARED_TREE"] = candidate
    try:
        yield
    finally:
        for key in tuple(os.environ):
            if key.startswith("GIT_"):
                os.environ.pop(key, None)
        os.environ.update(previous)
        if previous_root is None:
            os.environ.pop("PROJECT_TEMPLATE_ROOT", None)
        else:
            os.environ["PROJECT_TEMPLATE_ROOT"] = previous_root
        if previous_candidate is None:
            os.environ.pop("PROJECT_TEMPLATE_PREPARED_TREE", None)
        else:
            os.environ["PROJECT_TEMPLATE_PREPARED_TREE"] = previous_candidate


if __name__ == "__main__":
    raise SystemExit(main())
