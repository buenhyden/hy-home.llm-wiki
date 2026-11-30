"""Read governed Task state, items and named execution evidence."""

from __future__ import annotations

import fnmatch
import json
import re
import subprocess
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

try:
    from .document_projection import _visible_markdown
    from .frontmatter_parsing import parse_frontmatter
    from .lifecycle_types import ACCEPTANCE_ID
    from .task_resolution import (
        historical_regular_blob,
        invocation_history_reader,
        reviewed_supersession,
    )
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_projection import _visible_markdown
    from frontmatter_parsing import parse_frontmatter
    from lifecycle_types import ACCEPTANCE_ID
    from task_resolution import (
        historical_regular_blob,
        invocation_history_reader,
        reviewed_supersession,
    )


STATES = frozenset(
    {"draft", "ready", "in-progress", "blocked", "completed", "cancelled"}
)
ITEM_ID = re.compile(r"ITEM-[0-9]{4}\Z")


@dataclass(frozen=True)
class EffectiveTask:
    state: str
    valid: bool
    complete: bool
    issues: tuple[str, ...]
    item_ids: tuple[str, ...] = ()
    acceptance_ids: tuple[str, ...] = ()
    item_states: tuple[tuple[str, str], ...] = ()
    item_acceptance: tuple[tuple[str, tuple[str, ...]], ...] = ()


def accepted_criterion(text: str, criterion: str, path: Path) -> bool:
    """Require the exact receiving Task criterion to be accepted, not waived."""

    parsed, errors = parse_frontmatter(text, path=path.as_posix())
    if parsed is None or errors:
        return False
    rows, valid = _rows(
        _section(_visible_markdown(parsed.body), "Acceptance Criteria"),
        ("ID", "Criterion", "Acceptance"),
    )
    return valid and any(row[0] == criterion and row[2] == "accepted" for row in rows)


def _section(
    body: str, heading: str, *, include_subsections: bool = True
) -> str | None:
    ending = r"^## " if include_subsections else r"^#{2,} "
    match = re.search(rf"(?ms)^## {re.escape(heading)}\s*\n(.*?)(?={ending}|\Z)", body)
    return match.group(1) if match else None


def _rows(
    section: str | None, columns: tuple[str, ...], *, allow_other_tables: bool = False
) -> tuple[list[list[str]], bool]:
    if section is None:
        return [], False
    runs: list[list[str]] = []
    lines: list[str] = []
    for line in section.splitlines():
        if line.strip().startswith("|"):
            lines.append(line.strip())
        elif lines:
            runs.append(lines)
            lines = []
    if lines:
        runs.append(lines)
    cells = lambda line: [cell.strip() for cell in line.strip().strip("|").split("|")]
    matching = [run for run in runs if run and tuple(cells(run[0])) == columns]
    if len(matching) != 1 or (not allow_other_tables and len(runs) != 1):
        return [], False
    lines = matching[0]
    if len(lines) < 2:
        return [], False
    if (
        tuple(cells(lines[0])) != columns
        or len(cells(lines[1])) != len(columns)
        or not all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells(lines[1]))
    ):
        return [], False
    rows = [cells(line) for line in lines[2:]]
    return rows, all(len(row) == len(columns) and all(row) for row in rows)


def _checks(value: str) -> list[str]:
    return [part.strip() for part in value.split(";") if part.strip()]


def _passed(result: str) -> bool:
    return result.strip() == "PASS"


def _retained_check_commit(
    root: Path,
    path: Path,
    check: str,
    result: str,
    current_row: tuple[str, ...],
    horizon: str,
) -> str | None:
    """Find the first retained observation matching the current exact row."""
    relative = path.relative_to(root).as_posix()
    history = subprocess.run(
        ["git", "rev-list", "--reverse", horizon, "--", relative],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if history.returncode:
        return None
    for commit in history.stdout.splitlines():
        if not historical_regular_blob(root, commit, relative):
            return None
        source = subprocess.run(
            ["git", "show", f"{commit}:{relative}"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        if source.returncode:
            return None
        parsed, errors = parse_frontmatter(source.stdout, path=relative)
        if parsed is None or errors:
            return None
        rows, valid = _rows(
            _section(_visible_markdown(parsed.body), "Verification Evidence"),
            ("Check", "Command or review", "Result", "Evidence"),
        )
        if valid and any(
            tuple(row) == current_row and row[0] == check and row[2] == result
            for row in rows
        ):
            return commit
    return None


def _retained_failures_preserved(
    root: Path,
    path: Path,
    current_rows: list[list[str]],
    revision: str | None,
) -> bool:
    """A first completion cannot erase a required observed FAIL row."""
    relative = path.relative_to(root).as_posix()
    history = subprocess.run(
        ["git", "rev-list", revision or "HEAD", "--", relative],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if history.returncode:
        return False
    retained: set[tuple[str, ...]] = set()
    for commit in history.stdout.splitlines():
        if not historical_regular_blob(root, commit, relative):
            return False
        source = subprocess.run(
            ["git", "show", f"{commit}:{relative}"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        if source.returncode:
            return False
        parsed, errors = parse_frontmatter(source.stdout, path=relative)
        if parsed is None or errors:
            return False
        rows, valid = _rows(
            _section(_visible_markdown(parsed.body), "Verification Evidence"),
            ("Check", "Command or review", "Result", "Evidence"),
        )
        if valid:
            retained.update(tuple(row) for row in rows if row[2] == "FAIL")
    return retained.issubset({tuple(row) for row in current_rows})


def _qualified_resolution(
    root: Path,
    task_path: Path,
    reference: str,
    *,
    revision: str | None = None,
    targets: tuple[str, ...] = (),
    seen: frozenset[str] = frozenset(),
    failed_check: str | None = None,
    failed_row: tuple[str, ...] | None = None,
    source_criterion: tuple[str, str] | None = None,
    generation: str = "4.0.0",
) -> bool:
    match = re.fullmatch(r"(SPEC-[0-9]{4}-TSK-([0-9]{4}))::(.+)", reference)
    if match is None:
        return False
    if match.group(1) in seen:
        return False
    package = task_path.parent.parent
    if (
        package.parent.name != "03.specs"
        or package.parent.parent.name != "docs"
        or not package.is_relative_to(root)
        or (
            revision is None
            and any(
                parent.is_symlink()
                for parent in (package, package.parent, task_path.parent)
            )
        )
    ):
        return False
    package_match = re.fullmatch(r"([0-9]{4})-[^/]+", package.name)
    if (
        package_match is None
        or match.group(1) != f"SPEC-{package_match.group(1)}-TSK-{match.group(2)}"
    ):
        return False

    def read_source(path: Path) -> str | None:
        relative = path.relative_to(root).as_posix()
        if revision is None:
            return (
                path.read_text(encoding="utf-8")
                if path.is_file() and not path.is_symlink()
                else None
            )
        if not historical_regular_blob(root, revision, relative):
            return None
        blob = subprocess.run(
            ["git", "show", f"{revision}:{relative}"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        return blob.stdout if blob.returncode == 0 else None

    spec_source, plan_source = (
        read_source(package / "spec.md"),
        read_source(package / "plan.md"),
    )
    if spec_source is None or plan_source is None:
        return False
    spec, spec_errors = parse_frontmatter(spec_source, path="spec.md")
    plan, plan_errors = parse_frontmatter(plan_source, path="plan.md")
    if spec is None or plan is None or spec_errors or plan_errors:
        return False
    spec_id = f"SPEC-{package_match.group(1)}"
    plan_id = f"{spec_id}-PLAN-0001"
    try:
        plan_parents = json.loads(plan.fields["parent_ids"].value)
    except (KeyError, ValueError):
        return False
    if (
        spec.fields.get("type") is None
        or spec.fields["type"].value != "sdlc/spec"
        or spec.fields.get("artifact_id") is None
        or spec.fields["artifact_id"].value != spec_id
        or plan.fields.get("type") is None
        or plan.fields["type"].value != "sdlc/plan"
        or plan.fields.get("artifact_id") is None
        or plan.fields["artifact_id"].value != plan_id
        or plan_parents != [spec_id]
    ):
        return False
    candidates = []
    if revision is None:
        paths = list((package / "tasks").glob("tsk-*.md"))
    else:
        listing = subprocess.run(
            [
                "git",
                "ls-tree",
                "-r",
                "--name-only",
                revision,
                "--",
                (package / "tasks").relative_to(root).as_posix(),
            ],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        if listing.returncode:
            return False
        paths = [root / entry for entry in listing.stdout.splitlines()]
    for path in paths:
        if (
            path.parent != task_path.parent
            or not re.fullmatch(r"tsk-[0-9]{4}-[^/]+\.md", path.name)
            or (revision is None and (path.is_symlink() or not path.is_file()))
        ):
            continue
        relative = path.relative_to(root).as_posix()
        if targets and not any(
            fnmatch.fnmatchcase(relative, target) for target in targets
        ):
            continue
        source = read_source(path)
        if source is None:
            return False
        parsed, errors = parse_frontmatter(source, path=relative)
        if (
            parsed is not None
            and not errors
            and parsed.fields.get("artifact_id")
            and parsed.fields["artifact_id"].value == match.group(1)
        ):
            candidates.append((parsed, source, path))
    if len(candidates) != 1:
        return False
    parsed, source, source_path = candidates[0]
    try:
        source_parents = json.loads(parsed.fields["parent_ids"].value)
    except (KeyError, ValueError):
        return False
    if (
        parsed.fields.get("type") is None
        or parsed.fields["type"].value != "sdlc/task"
        or source_parents != [plan_id]
        or source_path.name[:8] != f"tsk-{match.group(2)}"
        or not effective_task(
            source,
            generation=generation,
            root=root,
            path=source_path,
            revision=revision,
            task_targets=targets,
            _seen=seen | {match.group(1)},
        ).valid
    ):
        return False
    body = _visible_markdown(parsed.body)
    mappings, mapping_valid = _rows(
        _section(body, "Acceptance Evidence"), ("Acceptance", "Checks")
    )
    if generation == "6.0.0":
        try:
            from .task_proof import matching_accepted_criterion
        except ImportError:
            from task_proof import matching_accepted_criterion
        if not matching_accepted_criterion(body, source_criterion):
            return False
    if not mapping_valid or not any(
        match.group(3) in _checks(row[1])
        and (generation != "6.0.0" or row[0] == source_criterion[0])
        for row in mappings
        if len(row) == 2
    ):
        return False
    checks, valid = _rows(
        _section(body, "Verification Evidence"),
        ("Check", "Command or review", "Result", "Evidence"),
    )
    matching = [row for row in checks if len(row) == 4 and row[0] == match.group(3)]
    if not (valid and len(matching) == 1 and matching[0][2] == "PASS"):
        return False
    if generation == "6.0.0":
        try:
            from .task_proof import retained_later_resolution
        except ImportError:
            from task_proof import retained_later_resolution
        return bool(
            failed_check
            and failed_row
            and retained_later_resolution(
                root, task_path, source_path, failed_row, tuple(matching[0]), revision
            )
        )
    return True


def effective_task(
    text: str,
    *,
    generation: str | None = None,
    root: Path | None = None,
    path: Path | None = None,
    revision: str | None = None,
    task_targets: tuple[str, ...] = (),
    _seen: frozenset[str] = frozenset(),
    shape_only: bool = False,
) -> EffectiveTask:
    """Derive state; retained format checks cannot establish completion."""

    if generation is None:
        if root is None or path is None:
            generation = "4.0.0"
        else:
            try:
                from .spec_plan_authority import select_contract_generation
            except ImportError:
                from spec_plan_authority import select_contract_generation
            try:
                generation = select_contract_generation(root, path, revision)
            except ValueError as error:
                return EffectiveTask("unavailable", False, False, (str(error),))

    parsed, errors = parse_frontmatter(text, path="<Task>")
    if parsed is None or errors:
        return EffectiveTask("unavailable", False, False, ("invalid Task frontmatter",))
    fields = {key: scalar.value for key, scalar in parsed.fields.items()}
    status = fields.get("status", "")
    if generation not in {"4.0.0", "6.0.0"}:
        valid = status in STATES
        return EffectiveTask(
            status if valid else "unavailable",
            valid,
            False,
            () if valid else ("missing or invalid Task status",),
        )

    issues: list[str] = []
    body = _visible_markdown(parsed.body)
    for heading in (
        "Execution Items",
        "Acceptance Criteria",
        "Acceptance Evidence",
        "Verification Evidence",
        "Review and Completion",
    ):
        if len(re.findall(rf"(?m)^## {re.escape(heading)}\s*$", body)) > 1:
            issues.append(f"duplicate {heading} section")
    item_section = _section(body, "Execution Items")
    item_ids: list[str] = []
    item_states: list[str] = []
    items, items_ok = _rows(
        item_section, ("Item", "Work", "State", "Acceptance", "Evidence")
    )
    if item_section is not None:
        item_lines = item_section.splitlines()
        table_lines = [
            index
            for index, line in enumerate(item_lines)
            if line.strip().startswith("|")
        ]
        if table_lines and any(
            any(
                not line.strip().startswith("|")
                for line in item_lines[left + 1 : right]
            )
            for left, right in pairwise(table_lines)
        ):
            issues.append("Execution Items contain interrupted or trailing table rows")
    if item_section is None:
        if status not in STATES:
            issues.append("single Task requires a valid frontmatter status")
        state = status
    else:
        if "status" in fields:
            issues.append("Execution Items forbid frontmatter status")
        if not items_ok or len(items) < 2:
            issues.append("Execution Items require at least two complete rows")
        for row in items:
            if len(row) != 5:
                continue
            item_id, _, item_state, _, _ = row
            item_ids.append(item_id)
            item_states.append(item_state)
            if ITEM_ID.fullmatch(item_id) is None or item_state not in STATES:
                issues.append(f"invalid Execution Item {item_id}")
        if len(item_ids) != len(set(item_ids)):
            issues.append("duplicate Execution Item ID")
        if "blocked" in item_states:
            state = "blocked"
        elif "in-progress" in item_states:
            state = "in-progress"
        elif "draft" in item_states:
            state = "draft"
        elif "ready" in item_states:
            state = "ready"
        elif item_states and all(value == "cancelled" for value in item_states):
            state = "cancelled"
        elif item_states and all(
            value in {"completed", "cancelled"} for value in item_states
        ):
            state = "completed"
        else:
            state = "unavailable"

    criteria_section = _section(body, "Acceptance Criteria") or ""
    criteria, criteria_ok = _rows(criteria_section, ("ID", "Criterion", "Acceptance"))
    if not criteria_ok:
        issues.append("Acceptance Criteria table is malformed")
    acceptance_ids = [row[0] for row in criteria if len(row) == 3]
    for row in criteria:
        if (
            len(row) != 3
            or ACCEPTANCE_ID.fullmatch(row[0]) is None
            or row[2] not in {"pending", "accepted", "rejected", "not-required"}
        ):
            issues.append("Acceptance Criteria has invalid ID or decision")
    if re.search(r"(?m)^\s*[-*]\s+\[[ xX]\]", criteria_section):
        issues.append("Acceptance Criteria contain unsupported checkbox row")
    if not acceptance_ids or len(acceptance_ids) != len(set(acceptance_ids)):
        issues.append("Acceptance Criteria require unique local AC IDs")
    mapping, mapping_ok = _rows(
        _section(body, "Acceptance Evidence"), ("Acceptance", "Checks")
    )
    evidence, evidence_ok = _rows(
        _section(body, "Verification Evidence"),
        ("Check", "Command or review", "Result", "Evidence"),
    )
    resolutions, resolution_ok = _rows(
        _section(body, "Review and Completion"),
        ("Failed Check", "Resolution Check", "Input/Scope"),
        allow_other_tables=True,
    )
    if not mapping_ok or not evidence_ok:
        issues.append("Acceptance or Verification Evidence table is malformed")
    check_rows: dict[str, str] = {}
    evidence_rows: dict[str, tuple[str, ...]] = {}
    check_observations: dict[str, tuple[int, str]] = {}
    for ordinal, row in enumerate(evidence):
        if len(row) != 4:
            continue
        check, _, result, _ = row
        if result not in {"NOT_RUN", "PASS", "FAIL", "DEFER", "NOT_APPLICABLE"}:
            issues.append(f"invalid Result for Check {check}")
        if check in check_rows:
            issues.append(f"duplicate Verification Evidence Check {check}")
        check_rows[check] = result
        evidence_rows[check] = tuple(row)
        check_observations[check] = (ordinal, row[1])
    resolution_rows: dict[str, tuple[str, str]] = {}
    history_reader = invocation_history_reader()
    if resolutions and not resolution_ok:
        issues.append("failure-resolution table is malformed")
    for row in resolutions:
        if len(row) != 3 or row[0] in resolution_rows:
            issues.append("duplicate or malformed failure-resolution row")
            continue
        resolution_rows[row[0]] = (row[1], row[2])
    mapped: dict[str, list[str]] = {}
    for row in mapping:
        if len(row) != 2:
            continue
        acceptance, checks = row
        if ACCEPTANCE_ID.fullmatch(acceptance) is None or acceptance in mapped:
            issues.append(f"invalid or duplicate Acceptance Evidence ID {acceptance}")
        mapped[acceptance] = _checks(checks)
        if not mapped[acceptance] or len(mapped[acceptance]) != len(
            set(mapped[acceptance])
        ):
            issues.append(f"invalid Check mapping for {acceptance}")
        for check in mapped[acceptance]:
            if check not in check_rows:
                issues.append(f"{acceptance} references missing Check {check}")
    if set(mapped) != set(acceptance_ids):
        issues.append("Acceptance Evidence must cover each required AC exactly once")

    def resolved_failure(check: str, acceptance: str | None = None) -> bool:
        resolution = resolution_rows.get(check)
        if not resolution:
            return False
        if generation == "6.0.0" and resolution[1].lstrip().startswith("{"):
            return reviewed_supersession(
                resolution[1],
                check,
                resolution[0],
                acceptance,
                evidence_rows,
                check_observations,
                mapped,
                {row[0] for row in criteria if len(row) == 3 and row[2] == "accepted"},
                root,
                path,
                revision,
                history_reader=history_reader,
            )
        if check_rows.get(check) != "FAIL":
            return False
        scope = re.fullmatch(r"(\S+)\s*[:—-]\s*(\S.*)", resolution[1])
        if (
            scope is None
            or ACCEPTANCE_ID.fullmatch(scope.group(1)) is None
            or scope.group(1) not in mapped
            or (acceptance is not None and scope.group(1) != acceptance)
        ):
            return False
        local = (
            resolution[0] in mapped[scope.group(1)]
            and check_rows.get(resolution[0]) == "PASS"
            and resolution[0] != check
            and (
                generation == "4.0.0"
                or (
                    check_observations[resolution[0]][0] > check_observations[check][0]
                    and check_observations[resolution[0]][1]
                    == check_observations[check][1]
                )
            )
        )
        external = bool(
            root is not None
            and path is not None
            and _qualified_resolution(
                root,
                path,
                resolution[0],
                revision=revision,
                targets=task_targets,
                seen=_seen,
                failed_check=check,
                failed_row=evidence_rows.get(check),
                source_criterion=next(
                    (
                        tuple(row[:2])
                        for row in criteria
                        if len(row) == 3 and row[0] == scope.group(1)
                    ),
                    None,
                ),
                generation=generation,
            )
        )
        return local or external

    def check_satisfied(check: str, acceptance: str | None = None) -> bool:
        return _passed(check_rows.get(check, "")) or resolved_failure(check, acceptance)

    for row in items:
        if len(row) != 5:
            continue
        item_acceptance = _checks(row[3])
        item_evidence = _checks(row[4])
        if not item_acceptance or not item_evidence:
            issues.append(f"{row[0]} needs Acceptance and Evidence references")
        for acceptance in item_acceptance:
            if acceptance not in acceptance_ids:
                issues.append(f"{row[0]} references missing {acceptance}")
        for check in item_evidence:
            if check not in check_rows:
                issues.append(f"{row[0]} references missing Check {check}")
        if (
            not shape_only
            and row[2] == "completed"
            and any(
                not check_satisfied(check, acceptance)
                for acceptance in item_acceptance
                for check in mapped.get(acceptance, ())
            )
        ):
            issues.append(f"{row[0]} completed without successful Acceptance Checks")
        if (
            not shape_only
            and row[2] == "completed"
            and any(not check_satisfied(check) for check in item_evidence)
        ):
            issues.append(f"{row[0]} completed without successful Evidence")
    cancelled = [row for row in items if len(row) == 5 and row[2] == "cancelled"]
    if cancelled or state == "cancelled":
        try:
            cancellation = json.loads(fields.get("cancellation", ""))
        except json.JSONDecodeError:
            cancellation = {}
        disposition = (
            cancellation.get("criteria_disposition", "")
            if isinstance(cancellation, dict)
            else ""
        )
        if (
            not isinstance(cancellation, dict)
            or set(cancellation)
            != {"reason", "authorization_ref", "criteria_disposition"}
            or not all(
                isinstance(value, str) and value.strip()
                for value in cancellation.values()
            )
        ):
            issues.append("cancelled Execution Items require Task cancellation receipt")
        for row in cancelled:
            if row[0] not in disposition or any(
                ac not in disposition for ac in _checks(row[3])
            ):
                issues.append(
                    f"{row[0]} cancellation disposition misses affected acceptance"
                )
        if not cancelled and any(ac not in disposition for ac in acceptance_ids):
            issues.append("cancelled Task disposition misses affected acceptance")
    if issues:
        return EffectiveTask(
            "unavailable",
            False,
            False,
            tuple(issues),
            tuple(item_ids),
            tuple(acceptance_ids),
            tuple(zip(item_ids, item_states)),
            tuple((row[0], tuple(_checks(row[3]))) for row in items if len(row) == 5),
        )

    completion_issues: list[str] = []
    if not shape_only and state == "completed":
        if (
            generation == "6.0.0"
            and root is not None
            and path is not None
            and not _retained_failures_preserved(root, path, evidence, revision)
        ):
            completion_issues.append(
                "retained required FAIL observation was removed or rewritten"
            )
        cancelled_acceptance = {
            acceptance
            for item, values in (
                (row[0], _checks(row[3])) for row in items if len(row) == 5
            )
            if item in {row[0] for row in cancelled}
            for acceptance in values
        }
        waived = {
            row[0]
            for row in criteria
            if row[2] == "not-required"
            and row[0] in cancelled_acceptance
            and row[0] in disposition
        }
        for row in criteria:
            if len(row) == 3 and row[2] != "accepted" and row[0] not in waived:
                completion_issues.append(f"{row[0]} acceptance is not accepted")
        for acceptance, checks in mapped.items():
            if acceptance in waived:
                continue
            for check in checks:
                if not check_satisfied(check, acceptance):
                    completion_issues.append(f"required Check {check} is unresolved")
        mapped_checks = {check for checks in mapped.values() for check in checks}
        for check, _command, result, detail in evidence:
            if (
                result == "NOT_APPLICABLE"
                and detail.strip()
                and all(
                    acceptance in waived
                    for acceptance, checks in mapped.items()
                    if check in checks
                )
            ):
                continue
            if (
                result == "NOT_APPLICABLE"
                and check not in mapped_checks
                and detail.strip()
            ):
                continue
            if result != "PASS" and not resolved_failure(check):
                completion_issues.append(f"required Check {check} is unresolved")
    return EffectiveTask(
        state,
        True,
        not shape_only and state == "completed" and not completion_issues,
        tuple(sorted(set(completion_issues))),
        tuple(item_ids),
        tuple(acceptance_ids),
        tuple(zip(item_ids, item_states)),
        tuple((row[0], tuple(_checks(row[3]))) for row in items if len(row) == 5),
    )


try:
    from .task_history import had_retained_execution_start
except ImportError:
    from task_history import had_retained_execution_start  # noqa: F401
