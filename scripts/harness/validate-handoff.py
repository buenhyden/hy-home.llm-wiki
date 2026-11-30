#!/usr/bin/env python3
"""Create and check a Task-backed, non-authoritative handoff packet."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
from frontmatter_parsing import parse_frontmatter
from task_effective import effective_task, parent_summary
from spec_plan_authority import (
    select_contract_generation,
    package_execution_view,
    ContractSelectionError,
)
from spec_evidence import promotion_findings, stage12_declared_identifiers

SHA = re.compile(r"[0-9a-f]{40,64}\Z")
BASELINE = re.compile(
    r"^\| Baseline Git revision \| `git rev-parse HEAD` \| (?:PASS \| )?`([0-9a-f]{40,64})` \|$",
    re.MULTILINE,
)
TASK_PATH = re.compile(r"docs/03\.specs/\d{4}-[^/]+/tasks/tsk-\d{4}-[^/]+\.md\Z")


class Incomplete(ValueError):
    """A packet cannot be created or accepted from the supplied evidence."""


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=root, text=True, capture_output=True, check=False
    )
    if result.returncode:
        raise Incomplete(f"Git inspection failed: {' '.join(args)}")
    return result.stdout.strip()


def required_text(value: object, field: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or value.strip().lower() == "unknown"
    ):
        raise Incomplete(f"{field} is missing or unknown")
    return value


def safe_path(
    root: Path, value: object, field: str, *, must_exist: bool = True
) -> Path:
    text = required_text(value, field)
    path = Path(text)
    if (
        path.is_absolute()
        or ".." in path.parts
        or "." in path.parts
        or not path.parts
        or path.as_posix() != text
    ):
        raise Incomplete(f"{field} must be a repository-relative path")
    candidate = root / path
    if any(
        item.is_symlink()
        for item in (candidate, *candidate.parents)
        if item != root.parent
    ):
        raise Incomplete(f"{field} contains a symlink")
    target = candidate.resolve()
    if not target.is_relative_to(root.resolve()) or (
        must_exist and not target.is_file()
    ):
        raise Incomplete(f"{field} escapes the repository or is absent")
    if target.is_file() and target.stat().st_nlink > 1:
        raise Incomplete(f"{field} contains a hardlink")
    return target


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def task_assignment(root: Path, task_name: str) -> tuple[dict, str, str, str]:
    if not TASK_PATH.fullmatch(task_name):
        raise Incomplete("task must name one current Spec Task")
    path = safe_path(root, task_name, "task")
    source = path.read_text(encoding="utf-8")
    parsed, errors = parse_frontmatter(source, path=task_name)
    if errors or parsed is None:
        raise Incomplete("Task frontmatter is invalid")
    fields = {key: item.value for key, item in parsed.fields.items()}
    task_id = required_text(fields.get("artifact_id"), "Task artifact_id")
    try:
        task_parents = json.loads(fields.get("parent_ids", ""))
    except json.JSONDecodeError as exc:
        raise Incomplete("Task parent_ids are invalid") from exc
    if not isinstance(task_parents, list) or len(task_parents) != 1:
        raise Incomplete("Task needs exactly one Plan parent")
    try:
        generation = select_contract_generation(root, path)
    except ContractSelectionError as error:
        raise Incomplete(str(error)) from error
    task = effective_task(source, generation=generation, root=root, path=path)
    if not task.valid:
        raise Incomplete("Task effective state or acceptance evidence is unavailable")
    status = task.state
    if status != "in-progress" or (
        task.item_ids and "in-progress" not in dict(task.item_states).values()
    ):
        history = git(root, "log", "--format=%H", "--", task_name).splitlines()
        raise Incomplete(
            f"Task {status}; reconcile its evidence and {len(history)} reachable Task commits before resume"
        )
    parents = {}
    for name, expected_type in (("plan.md", "sdlc/plan"), ("spec.md", "sdlc/spec")):
        parent_name = (path.parent.parent / name).relative_to(root).as_posix()
        parent = safe_path(root, parent_name, name)
        parent_source = parent.read_text(encoding="utf-8")
        parent_parsed, parent_errors = parse_frontmatter(
            parent_source, path=parent_name
        )
        if parent_parsed is None or parent_errors:
            raise Incomplete(f"current {name} frontmatter is unavailable")
        parent_fields = {key: item.value for key, item in parent_parsed.fields.items()}
        if parent_fields.get("type") != expected_type or parent_fields.get(
            "status"
        ) not in (
            {"approved"}
            if generation == "6.0.0"
            else {"approved", "in-progress", "blocked"}
        ):
            raise Incomplete(f"current {name} lacks executable parent authority")
        parents[name] = parent_fields
    plan_id = required_text(parents["plan.md"].get("artifact_id"), "Plan artifact_id")
    spec_id = required_text(parents["spec.md"].get("artifact_id"), "Spec artifact_id")
    try:
        plan_parents = json.loads(parents["plan.md"].get("parent_ids", ""))
    except json.JSONDecodeError as exc:
        raise Incomplete("Plan parent_ids are invalid") from exc
    if (
        task_parents != [plan_id]
        or plan_parents != [spec_id]
        or not task_id.startswith(spec_id + "-TSK-")
        or plan_id != spec_id + "-PLAN-0001"
    ):
        raise Incomplete("Task→Plan→Spec identity chain is inconsistent")
    plan_path = path.parent.parent / "plan.md"
    valid_promotion = not promotion_findings(
        plan_path, stage12_declared_identifiers(root=root), root=root
    )
    if generation == "6.0.0":
        view = package_execution_view(root, path.parent.parent)
        if view.execution_state != "in-progress":
            raise Incomplete("Task-owned execution view is unavailable for handoff")
    else:
        summary, summary_issues = parent_summary(
            root,
            path.parent.parent,
            current=(parents["spec.md"]["status"], parents["plan.md"]["status"]),
            promotion_valid=valid_promotion,
        )
        if (
            summary_issues
            or summary != parents["spec.md"]["status"]
            or summary != parents["plan.md"]["status"]
        ):
            raise Incomplete(
                "Spec/Plan saved summary disagrees with issued Task state or Promotion"
            )
    section = source.split("## Authorization and Inputs\n", 1)
    if len(section) != 2:
        raise Incomplete("Task has no Authorization and Inputs section")
    body = section[1].split("\n## ", 1)[0]
    records = re.findall(r"```json\n(.*?)\n```", body, re.DOTALL)
    assignments = []
    for record in records:
        try:
            value = json.loads(record)
        except json.JSONDecodeError as exc:
            raise Incomplete("Task handoff JSON is malformed") from exc
        if isinstance(value, dict) and "handoff_assignment" in value:
            assignments.append(value["handoff_assignment"])
    if len(assignments) != 1 or not isinstance(assignments[0], dict):
        raise Incomplete("Task needs exactly one handoff_assignment record")
    base_rows = BASELINE.findall(source)
    if len(base_rows) != 1:
        raise Incomplete("Task needs one immutable Baseline Git revision row")
    return assignments[0], task_id, spec_id, base_rows[0]


def exact_keys(value: object, field: str, keys: set[str]) -> dict:
    if not isinstance(value, dict) or set(value) != keys:
        raise Incomplete(f"{field} has missing or unknown fields")
    return value


def checked_list(value: object, field: str, *, nonempty: bool = False) -> list:
    if not isinstance(value, list) or (nonempty and not value):
        raise Incomplete(f"{field} must be an explicit list")
    return value


def check_facts(root: Path, paths: list) -> dict[str, str]:
    hashes = {}
    for name in paths:
        if name not in {
            ".agents/knowledge/project-map.md",
            ".agents/knowledge/glossary.md",
        }:
            raise Incomplete(
                "selected fact must be a registered common knowledge entry"
            )
        path = safe_path(root, name, "selected fact")
        source_text = path.read_text(encoding="utf-8")
        entries = source_text.split("## Entries\n", 1)
        if len(entries) != 2:
            raise Incomplete("selected fact is outside knowledge Entries")
        entry_body = entries[1].split("\n## ", 1)[0]
        records = re.findall(r"```json\n(.*?)\n```", entry_body, re.DOTALL)
        facts = []
        for record in records:
            try:
                parsed = json.loads(record)
            except json.JSONDecodeError as exc:
                raise Incomplete("selected fact JSON is malformed") from exc
            if isinstance(parsed, dict) and "current_fact" in parsed:
                facts.append(parsed["current_fact"])
        if len(facts) != 1 or not isinstance(facts[0], dict):
            raise Incomplete("selected fact must contain one current_fact record")
        fact = facts[0]
        for field in (
            "fact",
            "owner",
            "scope",
            "source",
            "source_sha256",
            "observed_at",
            "verified_at",
            "expires_at",
            "invalidated_by",
            "sensitivity",
            "current_consumer",
            "correction_route",
            "erasure_route",
        ):
            required_text(fact.get(field), f"fact.{field}")
        for field in ("observed_at", "verified_at", "expires_at"):
            try:
                date.fromisoformat(fact[field])
            except (ValueError, TypeError) as exc:
                raise Incomplete(f"fact.{field} must be an ISO date") from exc
        if not (
            date.fromisoformat(fact["observed_at"])
            <= date.fromisoformat(fact["verified_at"])
            <= datetime.now(UTC).date()
            <= date.fromisoformat(fact["expires_at"])
        ):
            raise Incomplete("selected fact dates are stale or out of order")
        if (
            fact.get("review_status") != "reviewed"
            or fact.get("invalidation_status") != "clear"
            or fact.get("erased") is not False
        ):
            raise Incomplete(
                "selected fact is unreviewed, invalidated, erased or expired"
            )
        source = safe_path(root, fact["source"], "fact.source")
        safe_path(root, fact["current_consumer"], "fact.current_consumer")
        if file_hash(source) != fact["source_sha256"]:
            raise Incomplete("selected fact source changed")
        hashes[name] = file_hash(path)
    return hashes


def check_assignment(root: Path, assignment: dict) -> dict[str, str]:
    allowed = {
        "goal",
        "non_goals",
        "role",
        "writer",
        "read_paths",
        "write_paths",
        "changed_paths",
        "success_criteria",
        "next_action",
        "approval",
        "redaction",
        "verification",
        "blockers",
        "not_run",
        "partial_result",
        "local_assignments",
        "selected_facts",
    }
    # Older Task receipts may still carry an attempt count. Decode their
    # shape for compatibility, but it is no longer an execution gate.
    if set(assignment) not in (allowed, allowed | {"budget"}):
        raise Incomplete("handoff assignment has missing or unknown fields")
    for field in (
        "goal",
        "role",
        "writer",
        "success_criteria",
        "next_action",
        "partial_result",
    ):
        required_text(assignment.get(field), field)
    role = assignment["role"]
    if (
        not re.fullmatch(r"[a-z][a-z0-9-]*", role)
        or not (root / ".agents/roles" / f"{role}.md").is_file()
    ):
        raise Incomplete("role is not a canonical repository role")
    checked_list(assignment.get("non_goals"), "non_goals", nonempty=True)
    for item in assignment["non_goals"]:
        required_text(item, "non_goal")
    read_paths = checked_list(assignment.get("read_paths"), "read_paths", nonempty=True)
    write_paths = checked_list(assignment.get("write_paths"), "write_paths")
    changed = checked_list(assignment.get("changed_paths"), "changed_paths")
    for field, paths in (
        ("read_paths", read_paths),
        ("write_paths", write_paths),
        ("changed_paths", changed),
    ):
        for name in paths:
            safe_path(root, name, field)
    if len(set(read_paths)) != len(read_paths) or len(set(write_paths)) != len(
        write_paths
    ):
        raise Incomplete("path scope contains duplicates")
    if not set(changed).issubset(write_paths):
        raise Incomplete("changed path exceeds write scope")
    observed = {
        name
        for name in write_paths
        if git(root, "status", "--porcelain=v1", "-uall", "--", name)
    }
    if set(changed) != observed:
        raise Incomplete("changed_paths does not match dirty files in the write scope")
    approval = exact_keys(
        assignment.get("approval"), "approval", {"reference", "date", "action", "scope"}
    )
    for field in ("reference", "date", "action"):
        required_text(approval.get(field), f"approval.{field}")
    try:
        approval_date = date.fromisoformat(approval["date"])
    except ValueError as exc:
        raise Incomplete("approval.date must be an ISO date") from exc
    if approval_date > datetime.now(UTC).date():
        raise Incomplete("approval.date cannot be in the future")
    scope = checked_list(approval.get("scope"), "approval.scope", nonempty=True)
    for name in scope:
        safe_path(root, name, "approval.scope")
    if not set(write_paths).issubset(scope):
        raise Incomplete("write scope exceeds Task approval receipt")
    redaction = exact_keys(
        assignment.get("redaction"), "redaction", {"attested", "attestor"}
    )
    if redaction.get("attested") is not True:
        raise Incomplete("sender redaction attestation is required")
    required_text(redaction.get("attestor"), "redaction.attestor")
    if "budget" in assignment:
        budget = exact_keys(
            assignment["budget"], "budget", {"remaining_iterations", "retry_limit"}
        )
        if any(
            type(budget.get(key)) is not int or budget[key] < 0
            for key in ("remaining_iterations", "retry_limit")
        ):
            raise Incomplete("legacy attempt count must contain nonnegative integers")
    verification = checked_list(
        assignment.get("verification"), "verification", nonempty=True
    )
    for result in verification:
        exact_keys(
            result,
            "verification",
            {"command", "revision", "exit_code", "attested_current"}
            if isinstance(result, dict) and result.get("revision") == "HEAD"
            else {"command", "revision", "exit_code"},
        )
        required_text(result.get("command"), "verification.command")
        if (
            result.get("revision") not in {"BASE", "HEAD"}
            or type(result.get("exit_code")) is not int
        ):
            raise Incomplete("verification needs BASE/HEAD revision and integer exit")
        # ponytail: HEAD has no historical identity in the Task; attest a fresh run or mark it not_run.
        if result["revision"] == "HEAD" and result.get("attested_current") is not True:
            raise Incomplete(
                "HEAD verification requires sender attestation of a fresh run"
            )
    for field in ("blockers", "not_run", "selected_facts", "local_assignments"):
        checked_list(assignment.get(field), field)
    for result in assignment["not_run"]:
        exact_keys(result, "not_run", {"check", "owner", "resume_condition"})
        for field in ("check", "owner", "resume_condition"):
            required_text(result.get(field), f"not_run.{field}")
    for result in assignment["blockers"]:
        exact_keys(result, "blockers", {"issue", "owner", "resume_condition"})
        for field in ("issue", "owner", "resume_condition"):
            required_text(result.get(field), f"blockers.{field}")
    for result in assignment["local_assignments"]:
        exact_keys(result, "local_assignments", {"writer", "paths"})
        writer = required_text(result.get("writer"), "local_assignments.writer")
        for name in checked_list(
            result.get("paths"), "local_assignments.paths", nonempty=True
        ):
            safe_path(root, name, "local_assignments.paths")
            if writer != assignment["writer"] and name in write_paths:
                raise Incomplete("named local writer conflict; return to integrator")
    return {name: file_hash(safe_path(root, name, "changed path")) for name in changed}


def snapshot(root: Path, task_name: str, assignment_file: Path) -> dict:
    task, task_id, spec_id, base = task_assignment(root, task_name)
    try:
        supplied = json.loads(assignment_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Incomplete("supplied assignment is unreadable or malformed") from exc
    if supplied != task:
        raise Incomplete("supplied assignment differs from the current Task")
    head = git(root, "rev-parse", "HEAD")
    if not SHA.fullmatch(head) or not SHA.fullmatch(base):
        raise Incomplete("base or HEAD is not a full commit identity")
    git(root, "merge-base", "--is-ancestor", base, head)
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    branch = git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    hashes = check_assignment(root, task)
    facts = check_facts(root, task["selected_facts"])
    return {
        "format": 1,
        "repository": str(Path(common).resolve()),
        "worktree": str(root.resolve()),
        "branch": branch,
        "base_commit": base,
        "head": head,
        "spec_id": spec_id,
        "task_id": task_id,
        "task_path": task_name,
        "task_sha256": file_hash(root / task_name),
        "assignment": task,
        "changed_sha256": hashes,
        "fact_sha256": facts,
        "verification_revisions": [
            base if item["revision"] == "BASE" else head
            for item in task["verification"]
        ],
    }


def write_packet(root: Path, output: Path, packet: dict) -> None:
    output = output.absolute()
    allowed = root / "_workspace/repo-support/dispatch"
    if not output.is_relative_to(allowed) or ".." in output.parts:
        raise Incomplete("output must be a new ignored dispatch packet")
    relative = output.relative_to(root)
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in relative.parts[:-1]:
            try:
                os.mkdir(part, mode=0o700, dir_fd=directory)
            except FileExistsError:
                pass
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
            )
            os.close(directory)
            directory = child
        descriptor = os.open(
            relative.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=directory,
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(packet, indent=2, sort_keys=True) + "\n")
    finally:
        os.close(directory)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("create", "accept"):
        command = commands.add_parser(name)
        command.add_argument("--task", required=True)
        command.add_argument("--assignment", type=Path, required=True)
        command.add_argument(
            "--output" if name == "create" else "--packet", type=Path, required=True
        )
        if name == "accept":
            command.add_argument("--confirm-authorization")
    args = parser.parse_args()
    try:
        root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel")).resolve()
        current = snapshot(root, args.task, args.assignment)
        if args.command == "create":
            write_packet(root, args.output, current)
            print(
                "Task-backed packet created; ignored workspace packet is not authority"
            )
        else:
            try:
                packet = json.loads(args.packet.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise Incomplete("packet is unreadable or malformed") from exc
            if packet != current:
                raise Incomplete(
                    "handoff is stale or differs from current Task, Git, path or fact state"
                )
            if (
                args.confirm_authorization
                != current["assignment"]["approval"]["reference"]
            ):
                raise Incomplete(
                    "receiver must attest comparison with current human instruction"
                )
            print(
                "Structurally valid; receiver attested manual comparison with current human instruction. Scanner cannot prove secret-free content or authorization."
            )
        return 0
    except (Incomplete, OSError, UnicodeError) as exc:
        print(f"handoff incomplete: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
