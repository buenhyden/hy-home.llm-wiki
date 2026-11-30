#!/usr/bin/env python3
"""Bind a hosted impact plan to its exact candidate and canonical selector."""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

import profiles
from validation_impact import ImpactError, _git, select_impact


SHA = re.compile(r"[0-9a-f]{40,64}\Z")
INSTALL_TIMEOUT_SECONDS = 600


def _stop_installer_group(process: subprocess.Popen[bytes]) -> None:
    """Reap the installer and all descendants in its isolated process group."""
    for signal_name in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, signal_name)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
    process.wait()


def _run_installer(command: tuple[str, ...], root: Path) -> int:
    process = subprocess.Popen(command, cwd=root, start_new_session=True)
    previous_handler = signal.getsignal(signal.SIGTERM)

    def interrupted(_number: int, _frame: object) -> None:
        raise InterruptedError("selected tool installation cancelled")

    try:
        signal.signal(signal.SIGTERM, interrupted)
        return process.wait(timeout=INSTALL_TIMEOUT_SECONDS)
    except BaseException:
        _stop_installer_group(process)
        raise
    finally:
        signal.signal(signal.SIGTERM, previous_handler)


def _clean_candidate(root: Path, candidate: str) -> bool:
    """Require the hosted worktree bytes to equal its advertised HEAD."""
    head = _git(root, "rev-parse", "--verify", "HEAD^{commit}")
    diff = _git(root, "diff", "--exit-code", "HEAD", "--")
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    return head == (candidate + "\n").encode() and diff == b"" and untracked == b""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--stage", choices=("pr",), required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--github-output", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=profiles.ROOT)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--installer", type=Path)
    args = parser.parse_args(argv)
    if not SHA.fullmatch(args.base) or not SHA.fullmatch(args.candidate):
        print("ERROR: plan requires exact commit identities", file=sys.stderr)
        return 2
    try:
        if args.execute and not _clean_candidate(args.root, args.candidate):
            raise ValueError("hosted candidate differs from clean HEAD")
        if args.execute and args.installer is None:
            raise ValueError("execution requires the selected tool installer")
        selection = select_impact(args.base, root=args.root, stage=args.stage)
        expected = selection.as_dict()
        if args.execute:
            args.plan.write_text(
                json.dumps(expected, ensure_ascii=True, sort_keys=True) + "\n",
                encoding="utf-8",
            )
        supplied = json.loads(args.plan.read_text(encoding="utf-8"))
        if not isinstance(supplied, dict) or supplied != expected:
            raise ValueError("plan differs from canonical candidate selection")
        if (
            supplied["resolved_base"] != args.base
            or supplied["candidate"] != args.candidate
            or supplied["input"] != "worktree"
            or supplied["stage"] != args.stage
            or type(supplied["application_required"]) is not bool
        ):
            raise ValueError("plan candidate or application scope mismatch")
        output = (
            "application_required="
            + str(supplied["application_required"]).lower()
            + "\nrequired_tools_json="
            + json.dumps(supplied["required_tools"], separators=(",", ":"))
            + "\n"
        )
        with args.github_output.open("a", encoding="utf-8") as stream:
            stream.write(output)
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        ImpactError,
        ValueError,
        KeyError,
    ) as exc:
        print(f"ERROR: PR impact plan rejected: {exc}", file=sys.stderr)
        return 1
    if not args.execute:
        return 0
    command = ("bash", str(args.installer), "--plan", str(args.plan))
    if selection.application_required:
        command += ("--application",)
    try:
        installation_status = _run_installer(command, args.root)
    except (OSError, InterruptedError, subprocess.TimeoutExpired):
        print("ERROR: selected tool installation unavailable", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("ERROR: selected tool installation cancelled", file=sys.stderr)
        return 130
    if installation_status != 0:
        print("ERROR: selected tool installation failed", file=sys.stderr)
        return 1
    runner_temp = os.environ.get("RUNNER_TEMP")
    if runner_temp:
        tool_bin = Path(runner_temp) / "bin"
        if tool_bin.is_dir() and not tool_bin.is_symlink():
            os.environ["PATH"] = os.pathsep.join(
                (str(tool_bin), os.environ.get("PATH", ""))
            )
    if not _clean_candidate(args.root, args.candidate):
        print(
            "ERROR: hosted candidate changed during tool installation", file=sys.stderr
        )
        return 1
    if profiles.check_selected_prerequisites(selection.members, root=args.root) != 0:
        return 1

    def render_header(member: str) -> None:
        print(f"=== validation profile: changed / {member} ===", flush=True)

    result = profiles.run_selected_members(
        selection.members,
        root=args.root,
        base=selection.resolved_base,
        before_member=render_header,
    )
    if not _clean_candidate(args.root, args.candidate):
        print("ERROR: hosted candidate changed during validation", file=sys.stderr)
        return 1
    return result


if __name__ == "__main__":
    raise SystemExit(main())
