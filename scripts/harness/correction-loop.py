#!/usr/bin/env python3
"""Apply the stated correction-loop stopping conditions to the iterations it runs.

`.agents/governance/harness-library.md` states when a correction loop must stop:
on a second identical failure identity, on stagnation, and on cancellation.
This helper observes the iterations that pass through it and also applies a
correction count only when the caller explicitly requests one.

Its reach is exactly the iterations it runs. It starts nothing, schedules
nothing, tracks no other session, and bounds no provider's own agent loop. It
writes only under the ignored support tree; the owning Spec Task remains the
record of the loop's outcome, and this state file is a projection of it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE_ROOT = ROOT / "_workspace/diagnostics/validation/correction-loop"

# Reaching a limit is a recorded outcome, never a lifecycle transition.
EXIT_RESOLVED = 0
EXIT_CONTINUE = 1
EXIT_STOPPED = 2
EXIT_USAGE = 3

# Failure identity is the diagnostic code with its path where the check emits
# one, and otherwise the normalized first error line. Two shapes are recognised
# because the repository's checks emit both.
KEYED_DIAGNOSTIC = re.compile(
    r'code="(?P<code>[A-Z][A-Z0-9_]*)"(?:\s+path="(?P<path>[^"]*)")?'
)
BRACKET_DIAGNOSTIC = re.compile(r"^\s*\[(?P<code>[A-Z][A-Z0-9_]*)\]\s*(?P<rest>.*)$")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _git(args: list[str]) -> str:
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def normalize_line(line: str) -> str:
    """Strip decoration and absolute paths so the same failure compares equal.

    A check may name a file absolutely or relative to the repository root, and
    the same defect must produce one identity either way. Both forms are reduced
    to the bare repository-relative path, including the `./` prefix that would
    otherwise keep them distinct.
    """

    text = ANSI.sub("", line).replace(str(ROOT) + "/", "").replace(str(ROOT), "")
    tokens = [
        token[2:] if token.startswith("./") and len(token) > 2 else token
        for token in text.split()
    ]
    return " ".join(token for token in tokens if token)


def failure_identity(output: str) -> str:
    """Return the identity used to detect that a failure repeated.

    A diagnostic code with its path is preferred because it survives wording
    changes. Falling back to the first error line keeps the identity defined for
    a check that emits no code, which is where an unbounded loop would otherwise
    hide.
    """

    for raw in output.splitlines():
        line = normalize_line(raw)
        if not line:
            continue
        keyed = KEYED_DIAGNOSTIC.search(line)
        if keyed:
            path = keyed.group("path") or ""
            return f"{keyed.group('code')}@{path}"
        bracket = BRACKET_DIAGNOSTIC.match(line)
        if bracket:
            rest = bracket.group("rest")
            path = rest.split(":", 1)[0].strip() if ":" in rest else ""
            return f"{bracket.group('code')}@{path}"
    for raw in output.splitlines():
        line = normalize_line(raw)
        if line:
            return f"line:{line}"
    return "line:<no output>"


def _digest_paths(paths: list[str]) -> str:
    """Hash a path list together with the current content of each path."""

    digest = hashlib.sha256()
    for relative in sorted(paths):
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        candidate = ROOT / relative
        try:
            if candidate.is_file():
                digest.update(hashlib.sha256(candidate.read_bytes()).digest())
            else:
                digest.update(b"<absent-or-directory>")
        except OSError as exc:
            digest.update(f"<unreadable:{exc.errno}>".encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def change_set_digest() -> str:
    """Signature of the working tree's current change set against HEAD."""

    porcelain = _git(["status", "--porcelain=v1", "-uall"])
    paths: list[str] = []
    for line in porcelain.splitlines():
        if len(line) < 4:
            continue
        entry = line[3:]
        # A rename records "old -> new"; the destination is the current content.
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1]
        paths.append(entry.strip().strip('"'))
    return hashlib.sha256(
        (porcelain + "\n" + _digest_paths(paths)).encode("utf-8")
    ).hexdigest()


def guard_digest(guards: list[str]) -> str:
    """Signature of the paths the caller declared as check definitions."""

    if not guards:
        return ""
    tracked: list[str] = []
    for guard in guards:
        listed = _git(["ls-files", "--", guard]).splitlines()
        tracked.extend(entry for entry in listed if entry)
        if not listed:
            tracked.append(guard)
    return _digest_paths(tracked)


def state_path(loop: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", loop):
        raise ValueError(f"loop name is not a safe single segment: {loop!r}")
    return STATE_ROOT / f"{loop}.json"


def load_state(loop: str) -> dict | None:
    path = state_path(loop)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(state: dict) -> None:
    path = state_path(state["loop"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def new_state(
    loop: str, task: str, check: str, guards: list[str], maximum: int | None
) -> dict:
    return {
        "loop": loop,
        "task": task,
        "check": check,
        "guards": guards,
        "max_corrections": maximum,
        "limit_source": "explicit" if maximum is not None else "none",
        "created": _now(),
        "guard_digest": guard_digest(guards),
        "iterations": [],
        "resets": [],
        "stopped": None,
    }


def stop(state: dict, reason: str, detail: str) -> dict:
    state["stopped"] = {"reason": reason, "detail": detail, "at": _now()}
    return state


def report(state: dict, decision: str, reason: str, detail: str) -> None:
    """Print the decision the caller acts on, and where its record belongs."""

    print(f"loop={state['loop']} task={state['task']}")
    print(f"decision={decision} reason={reason}")
    print(f"detail={detail}")
    print(
        f"corrections_used={len(state['iterations'])} "
        f"max_corrections={state['max_corrections']}"
    )
    if not state["guards"]:
        print(
            "guards=none; no check-definition path is protected in this loop, "
            "so a weakened check would not be detected here"
        )
    else:
        print(f"guards={','.join(state['guards'])}")
    if state["resets"]:
        print(f"resets={len(state['resets'])} (a reset is recorded, never silent)")
    if decision == "stop":
        print(
            "Record this outcome in the owning Spec Task with the last failure "
            "and the next action; this state file is a projection, not the record."
        )


def observe(args: argparse.Namespace) -> int:
    state = load_state(args.loop)
    if state is None:
        state = new_state(
            args.loop, args.task, args.check, args.guard, args.max_corrections
        )
    elif state["check"] != args.check:
        # Changing what is being observed starts a different loop. Continuing the
        # old count under a new check would let a narrowed check inherit budget.
        stop(state, "check-changed", f"recorded check was {state['check']!r}")
        save_state(state)
        report(
            state, "stop", "check-changed", "the observed check is not the recorded one"
        )
        return EXIT_STOPPED

    if state["stopped"]:
        stopped = state["stopped"]
        report(
            state,
            "stop",
            "already-stopped",
            f"loop stopped at {stopped['at']} for {stopped['reason']}: {stopped['detail']}",
        )
        return EXIT_STOPPED

    # Old state did not distinguish its default of three from a caller's
    # chosen limit. Preserve the recorded observations, but do not turn that
    # historical default into a current authorization boundary. An already
    # stopped loop still needs an explicit, recorded reset above.
    if "limit_source" not in state:
        state["limit_source"] = (
            "legacy-default" if state["max_corrections"] == 3 else "explicit"
        )
    if args.max_corrections is not None:
        if state["limit_source"] == "explicit" and (
            state["max_corrections"] != args.max_corrections
        ):
            raise ValueError("the recorded explicit correction limit changed")
        state["max_corrections"] = args.max_corrections
        state["limit_source"] = "explicit"
    elif state["limit_source"] == "legacy-default":
        state["max_corrections"] = None
        state["limit_source"] = "none"

    if state["guards"]:
        current_guard = guard_digest(state["guards"])
        if current_guard != state["guard_digest"]:
            stop(
                state,
                "guarded-path-changed",
                "a declared check-definition path changed during the loop",
            )
            save_state(state)
            report(
                state,
                "stop",
                "guarded-path-changed",
                "a weakened or edited check is not progress; route it to a "
                "separate contract-change Task",
            )
            return EXIT_STOPPED

    try:
        # nosec B602 - `--check` is the command the operator asks this helper
        # to run, so a shell is the interface, not an escalation: the caller
        # could run the same string directly. The executed value is always the
        # current argument. The recorded copy in state is compared only, and a
        # mismatch stops the loop rather than running the recorded string, so a
        # tampered state file cannot inject a command here.
        completed = subprocess.run(  # nosec B602
            args.check,
            shell=True,
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except KeyboardInterrupt:
        stop(state, "cancelled", "interrupted while running the check")
        save_state(state)
        report(state, "stop", "cancelled", "interrupted while running the check")
        return EXIT_STOPPED

    output = completed.stdout + completed.stderr
    if completed.returncode == 0:
        stop(state, "resolved", "the check passed")
        save_state(state)
        report(state, "stop", "resolved", "the check passed")
        return EXIT_RESOLVED

    identity = failure_identity(output)
    digest = change_set_digest()
    previous = state["iterations"][-1] if state["iterations"] else None
    state["iterations"].append(
        {
            "n": len(state["iterations"]) + 1,
            "at": _now(),
            "exit": completed.returncode,
            "failure_identity": identity,
            "change_set": digest,
        }
    )

    if previous and previous["failure_identity"] == identity:
        stop(state, "repeated-failure", f"identity {identity} occurred twice")
        save_state(state)
        report(
            state,
            "stop",
            "repeated-failure",
            f"the same failure twice means the change addressed something else: {identity}",
        )
        return EXIT_STOPPED

    if previous and previous["change_set"] == digest:
        stop(state, "stagnation", "the change set did not move between iterations")
        save_state(state)
        report(
            state,
            "stop",
            "stagnation",
            "an iteration whose change set is empty or identical to the previous one",
        )
        return EXIT_STOPPED

    if (
        state["max_corrections"] is not None
        and len(state["iterations"]) >= state["max_corrections"]
    ):
        stop(
            state,
            "iteration-limit",
            f"{state['max_corrections']} corrections attempted; last failure {identity}",
        )
        save_state(state)
        report(
            state,
            "stop",
            "iteration-limit",
            f"caller-selected correction limit reached; last failure {identity}",
        )
        return EXIT_STOPPED

    save_state(state)
    report(state, "continue", "failing", f"last failure {identity}")
    return EXIT_CONTINUE


def cancel(args: argparse.Namespace) -> int:
    state = load_state(args.loop)
    if state is None:
        print(f"no loop state for {args.loop}", file=sys.stderr)
        return EXIT_USAGE
    if not state["stopped"]:
        stop(state, "cancelled", args.reason)
        save_state(state)
    report(state, "stop", state["stopped"]["reason"], state["stopped"]["detail"])
    return EXIT_STOPPED


def reset(args: argparse.Namespace) -> int:
    state = load_state(args.loop)
    if state is None:
        print(f"no loop state for {args.loop}", file=sys.stderr)
        return EXIT_USAGE
    state["resets"].append(
        {
            "at": _now(),
            "reason": args.reason,
            "cleared": state["stopped"],
            "corrections_used": len(state["iterations"]),
        }
    )
    state["iterations"] = []
    state["stopped"] = None
    state["guard_digest"] = guard_digest(state["guards"])
    save_state(state)
    report(state, "continue", "reset", args.reason)
    return EXIT_CONTINUE


def status(args: argparse.Namespace) -> int:
    state = load_state(args.loop)
    if state is None:
        print(f"no loop state for {args.loop}", file=sys.stderr)
        return EXIT_USAGE
    if state["stopped"]:
        report(state, "stop", state["stopped"]["reason"], state["stopped"]["detail"])
        return EXIT_STOPPED
    last = (
        state["iterations"][-1]["failure_identity"] if state["iterations"] else "none"
    )
    report(state, "continue", "open", f"last failure {last}")
    return EXIT_CONTINUE


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser(
        "observe", help="run the named check and decide continue or stop"
    )
    run.add_argument("--check", required=True, help="the check command to run")
    run.add_argument(
        "--task", required=True, help="the owning Spec Task that records the outcome"
    )
    run.add_argument(
        "--loop", default="default", help="loop name; one state file per loop"
    )
    run.add_argument(
        "--guard",
        action="append",
        default=[],
        help="a path whose change ends the loop; declare the check's own definition here",
    )
    run.add_argument(
        "--max-corrections",
        type=int,
        help="optional caller-selected correction limit; no count limit by default",
    )
    run.set_defaults(handler=observe)

    for name, handler, needs_reason in (
        ("cancel", cancel, True),
        ("reset", reset, True),
        ("status", status, False),
    ):
        node = sub.add_parser(name)
        node.add_argument("--loop", default="default")
        if needs_reason:
            node.add_argument("--reason", required=True)
        node.set_defaults(handler=handler)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    maximum = getattr(args, "max_corrections", None)
    if maximum is not None and maximum < 1:
        print("max-corrections must be at least 1", file=sys.stderr)
        return EXIT_USAGE
    try:
        return args.handler(args)
    except (ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
