#!/usr/bin/env python3
"""Validate Stage 03 package completeness, traceability, and TDD evidence."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from pathlib import PurePosixPath
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from document_identity import check_identity as check_identity  # noqa: E402
from document_contracts import (  # noqa: E402
    _profile_path_binding,
    _normalized_repo_path,
    load_registry,
    parse_frontmatter,
    resolve_profile,
)
from docs_scan import (  # noqa: E402
    DOCUMENT_CONTRACT_REGISTRY,
    ROOT,
    split_markdown_row,
)
from lifecycle_types import ACCEPTANCE_ID  # noqa: E402
from document_projection import _markdown_section, _normalized_task_cell  # noqa: E402
from task_effective import _rows, effective_task, effective_package  # noqa: E402
from document_path_binding import (  # noqa: E402
    _package_structure,
    bound_work_unit_acceptance,
    bound_work_unit_task,
    current_completion_candidate,
    current_execution_spec,
)

VALID_CHANGE_KINDS = frozenset({"behavior", "documentation", "mechanical"})


PENDING_TASK_STATUSES = frozenset({"draft", "ready", "in-progress", "blocked"})


MEANINGLESS_TASK_CELLS = {
    "",
    "-",
    "—",
    "n/a",
    "not run",
    "pending",
    "todo",
    "[action]",
}


def meaningful_task_cell(value: str) -> bool:
    stripped = value.strip().strip("`").strip().casefold()
    if stripped in MEANINGLESS_TASK_CELLS:
        return False
    return bool(re.search(r"[a-z0-9가-힣]", stripped))


def meaningful_evidence_cell(value: str) -> bool:
    normalized = _normalized_task_cell(value)
    unavailable = (
        "n/a",
        "not applicable",
        "not run",
        "pending",
        "skipped",
        "unavailable",
    )
    return meaningful_task_cell(value) and not normalized.startswith(unavailable)


def _successful_completion_result(value: str) -> bool:
    normalized = _normalized_task_cell(value)
    return meaningful_evidence_cell(value) and not normalized.startswith(
        ("fail", "error", "not applicable")
    )


def task_section_rows(
    text: str, heading: str
) -> list[tuple[dict[str, int], list[str]]]:
    lines = _markdown_section(text, heading).splitlines()
    rows: list[tuple[dict[str, int], list[str]]] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip().startswith("|"):
            index += 1
            continue
        table_lines = []
        for candidate in lines[index:]:
            if not candidate.strip().startswith("|"):
                break
            table_lines.append(candidate)
        if len(table_lines) < 2 or not all(
            set(cell) <= {"-", ":", " "} for cell in split_markdown_row(table_lines[1])
        ):
            index += max(1, len(table_lines))
            continue
        headers = [
            _normalized_task_cell(header)
            for header in split_markdown_row(table_lines[0])
        ]
        header_index = {header: position for position, header in enumerate(headers)}
        for row in table_lines[2:]:
            cells = split_markdown_row(row)
            if len(cells) >= len(headers):
                rows.append((header_index, cells))
        index += len(table_lines)
    return rows


@dataclass(frozen=True)
class TddEvidenceResult:
    """One current Task's shared readiness and summary result."""

    task_id: str
    has_evidence: bool
    issues: tuple[str, ...]
    disposition: str
    change_kind: str | None = None


def _task_identity(rel_path: str, text: str) -> str:
    match = re.search(r'^artifact_id:\s*"?([^"\s]+)"?\s*$', text, re.MULTILINE)
    return match.group(1) if match is not None else PurePosixPath(rel_path).name


def _task_status(text: str) -> str:
    match = re.search(r'^status:\s*"?([A-Za-z-]+)"?\s*$', text, re.MULTILINE)
    return match.group(1).casefold() if match is not None else ""


def _change_kind(rel_path: str, text: str) -> tuple[str | None, list[str]]:
    matches: list[tuple[dict[str, int], list[str]]] = []
    for headers, cells in task_section_rows(text, "Authorization and Inputs"):
        input_index = headers.get("input")
        state_index = headers.get("required state")
        source_index = headers.get("source")
        if input_index is None or state_index is None or source_index is None:
            continue
        if _normalized_task_cell(cells[input_index]) == "change kind":
            matches.append((headers, cells))

    if len(matches) != 1:
        return None, [
            f"{rel_path}: expected exactly one Change kind row in Authorization and Inputs"
        ]
    headers, cells = matches[0]
    kind = _normalized_task_cell(cells[headers["required state"]])
    source = cells[headers["source"]]
    issues: list[str] = []
    if kind not in VALID_CHANGE_KINDS:
        issues.append(
            f"{rel_path}: unknown Change kind `{kind or 'missing'}`; expected one of "
            f"{sorted(VALID_CHANGE_KINDS)}"
        )
    if not meaningful_task_cell(source):
        issues.append(f"{rel_path}: Change kind must name a meaningful source")
    return (kind if kind in VALID_CHANGE_KINDS else None), issues


def _meaningful_evidence_rows(
    text: str,
) -> list[tuple[dict[str, int], list[str]]]:
    rows: list[tuple[dict[str, int], list[str]]] = []
    for headers, cells in task_section_rows(text, "Verification Evidence"):
        check_index = headers.get("check")
        command_index = headers.get("command or review")
        result_index = headers.get("result")
        if check_index is None or command_index is None or result_index is None:
            continue
        if all(
            meaningful_evidence_cell(cells[index])
            for index in (check_index, command_index, result_index)
        ):
            rows.append((headers, cells))
    return rows


REFACTOR_NONCOMPLETION = re.compile(
    r"\brefactor\b(?:\s+review)?\s*"
    r"(?:(?:was|is)\s+|[:—-]\s*)?"
    r"(?:not run|pending|skipped|unavailable|not applicable|fail(?:ed)?|error)\b"
)


def _has_completed_refactor_review(review: str) -> bool:
    """Find one completed REFACTOR statement without reading unrelated claims."""

    paragraphs = re.split(r"(?:\r?\n)[ \t]*(?:\r?\n)+", review)
    clauses = [
        clause
        for paragraph in paragraphs
        for clause in re.split(
            r"(?<=[.!?;])\s+",
            " ".join(line.strip() for line in paragraph.splitlines()),
        )
    ]
    for clause in clauses:
        normalized = _normalized_task_cell(clause)
        if re.search(r"\brefactor\b", normalized) is None:
            continue
        if REFACTOR_NONCOMPLETION.search(normalized) is not None:
            continue
        if meaningful_task_cell(
            re.sub(r"\brefactor\b", "", clause, flags=re.IGNORECASE)
        ):
            return True
    return False


def evaluate_task_tdd_evidence(
    rel_path: str,
    text: str,
    *,
    path: Path | None = None,
) -> list[TddEvidenceResult]:
    """Evaluate one registered current Task for both readiness consumers."""

    task_id = _task_identity(rel_path, text)
    task = effective_task(text, root=ROOT if path is not None else None, path=path)
    status = task.state
    kind, issues = _change_kind(rel_path, text)
    if not task.valid:
        issues.extend(f"{rel_path}: {issue}" for issue in task.issues)
    if status == "completed" and not task.complete:
        issues.extend(f"{rel_path}: {issue}" for issue in task.issues)
    if issues:
        return [TddEvidenceResult(task_id, False, tuple(issues), "unavailable", kind)]
    if status in PENDING_TASK_STATUSES:
        return [TddEvidenceResult(task_id, False, (), "pending", kind)]
    if status == "cancelled":
        return [TddEvidenceResult(task_id, False, (), "cancelled", kind)]

    evidence_rows = _meaningful_evidence_rows(text)
    if kind == "behavior":
        for phase in ("red", "green"):
            if not any(
                re.search(
                    rf"(?<![a-z]){phase}(?![a-z])",
                    _normalized_task_cell(cells[headers["check"]]),
                )
                and (
                    phase == "red"
                    or _successful_completion_result(cells[headers["result"]])
                )
                for headers, cells in evidence_rows
            ):
                issues.append(
                    f"{rel_path}: completed behavior Task missing meaningful {phase.upper()} evidence"
                )
        review = _markdown_section(text, "Review and Completion")
        if not _has_completed_refactor_review(review):
            issues.append(
                f"{rel_path}: completed behavior Task missing explicit REFACTOR review"
            )
    elif not any(
        _successful_completion_result(cells[headers["result"]])
        for headers, cells in evidence_rows
    ):
        issues.append(
            f"{rel_path}: completed {kind} Task missing deterministic completion evidence"
        )

    return [
        TddEvidenceResult(
            task_id,
            not issues,
            tuple(issues),
            "complete" if not issues else "unavailable",
            kind,
        )
    ]


def task_tdd_evidence_issues(rel_path: str, text: str) -> list[str]:
    return [
        issue
        for result in evaluate_task_tdd_evidence(
            rel_path,
            text,
            path=(ROOT / rel_path) if (ROOT / rel_path).is_file() else None,
        )
        for issue in result.issues
    ]


def iter_tdd_task_files(tasks_dir: Path) -> list[Path]:
    """Return Tasks whose parent current Spec is in progress or completed."""

    if tasks_dir.name == "tasks":
        candidates = tasks_dir.glob("*.md")
    else:
        candidates = tasks_dir.glob("[0-9][0-9][0-9][0-9]-*/tasks/*.md")
    return sorted(
        path
        for path in candidates
        if path.name != "README.md"
        and current_execution_spec(path.parents[4], path.parent.parent / "spec.md")[0]
    )


def validate_task_tdd_evidence() -> list[str]:
    """Retain implementation-task TDD semantics after registry convergence."""

    errors: list[str] = []
    for path in iter_tdd_task_files(ROOT / "docs/03.specs"):
        rel = path.relative_to(ROOT).as_posix()
        errors.extend(task_tdd_evidence_issues(rel, path.read_text(encoding="utf-8")))
    return errors


AUTHORITY_ID = re.compile(r"\b(?:REQ-\d{4}-(?:FR|IF|NFR)-\d{4}|ADR-\d{4}|AD-\d{4})\b")


DECLARED_REQUIREMENT = re.compile(
    r"^\s*[-*]\s+\*\*(REQ-\d{4}-(?:FR|IF|NFR)-\d{4})\b", re.MULTILINE
)


DECLARED_ARTIFACT = re.compile(r'^artifact_id:\s*"?([^"\s]+)"?\s*$', re.MULTILINE)


def stage12_declared_identifiers(root: Path | None = None) -> set[str]:
    """Return every Requirement and Architecture ID declared by Stage 01 and 02."""

    base = ROOT if root is None else root
    declared: set[str] = set()
    for stage in ("docs/01.requirements", "docs/02.architecture"):
        stage_root = base / stage
        if not stage_root.is_dir():
            continue
        for path in sorted(stage_root.rglob("*.md")):
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
            declared.update(DECLARED_REQUIREMENT.findall(text))
            declared.update(DECLARED_ARTIFACT.findall(text))
    return declared


def spec_traceability_findings(
    spec_path: Path,
    declared: set[str],
    *,
    root: Path | None = None,
) -> list[str]:
    """Report acceptance and authority identifiers a Spec leaves incoherent."""

    base = ROOT if root is None else root
    try:
        text = spec_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return []
    try:
        rel = spec_path.relative_to(base).as_posix()
    except ValueError:
        rel = spec_path.as_posix()

    criteria = set(
        ACCEPTANCE_ID.findall(_markdown_section(text, "Acceptance Criteria"))
    )
    traceability = _markdown_section(text, "Traceability")
    traced = set(ACCEPTANCE_ID.findall(traceability))

    findings: list[str] = []
    for identifier in sorted(criteria - traced):
        findings.append(
            f"{rel}: {identifier} is declared but not traced; "
            "every acceptance criterion needs a Traceability row"
        )
    for identifier in sorted(traced - criteria):
        findings.append(
            f"{rel}: {identifier} is traced but not declared in Acceptance Criteria"
        )
    for identifier in sorted(set(AUTHORITY_ID.findall(traceability)) - declared):
        findings.append(
            f"{rel}: {identifier} does not resolve to a current Stage 01 or "
            "Stage 02 document that declares it"
        )
    return findings


def validate_spec_traceability_coherence(packages: set[str] | None = None) -> list[str]:
    """Require each named Spec Package (None: all) to trace to current authority."""

    declared = stage12_declared_identifiers()
    findings: list[str] = []
    for spec_path in sorted((ROOT / "docs/03.specs").glob("*/spec.md")):
        if packages is not None and spec_path.parent.name not in packages:
            continue
        findings.extend(spec_traceability_findings(spec_path, declared))
        findings.extend(package_work_unit_findings(spec_path))
    return findings


def package_work_unit_findings(spec_path: Path) -> list[str]:
    """Resolve acceptance coverage through typed Plan work units to Task evidence."""
    root = spec_path.parent.parent.parent.parent
    status, spec_issues = current_execution_spec(root, spec_path)
    if spec_issues:
        return [f"{spec_path}: {issue}" for issue in spec_issues]
    if not status:
        return []
    criteria = set(
        ACCEPTANCE_ID.findall(
            _markdown_section(
                spec_path.read_text(encoding="utf-8"), "Acceptance Criteria"
            )
        )
    )
    task_paths, structure_issues = _package_structure(root, spec_path.parent)
    if structure_issues:
        return [f"{spec_path.parent}: {issue}" for issue in structure_issues]
    issued_states = {
        path: effective_task(path.read_text(encoding="utf-8"), root=root, path=path)
        for path in task_paths
    }
    errors = [
        f"{path}: {issue}"
        for path, state in issued_states.items()
        if not state.valid
        for issue in state.issues
    ]
    plan = spec_path.parent / "plan.md"
    work_units, valid_units = _rows(
        _markdown_section(plan.read_text(encoding="utf-8"), "Work Units"),
        ("Work Unit", "Criteria", "Work", "Dependencies", "Task", "Verification"),
    )
    if not valid_units:
        return [f"{plan}: six-column Work Units table is malformed"]
    covered: set[str] = set()
    completion_candidate = current_completion_candidate(root, spec_path.parent)
    for cells in work_units:
        accepted = set(ACCEPTANCE_ID.findall(cells[1]))
        if not accepted:
            errors.append(f"{plan}: Work Unit has no exact acceptance ID")
            continue
        if not accepted.issubset(criteria):
            errors.append(
                f"{plan}: Work Unit Criteria are not exact owning Spec acceptance IDs"
            )
            continue
        task = bound_work_unit_task(root, plan, cells[4])
        if task is None:
            errors.append(
                f"{plan}: Work Unit Task cell does not bind a regular direct-parent Task"
            )
            continue
        task_state = issued_states.get(task) or effective_task(
            task.read_text(encoding="utf-8"), root=root, path=task
        )
        if not task_state.valid:
            if task not in issued_states:
                errors.extend(f"{task}: {issue}" for issue in task_state.issues)
        elif not task_state.complete and (
            task_state.state == "completed" or completion_candidate
        ):
            errors.append(
                f"{plan}: Work Unit Task completion or required acceptance evidence is unavailable"
            )
        elif task_state.state == "cancelled" or not bound_work_unit_acceptance(
            accepted, cells[5], task_state.acceptance_ids
        ):
            errors.append(
                f"{plan}: Work Unit acceptance lacks a non-cancelled owning Task local acceptance binding"
            )
        else:
            covered.update(accepted)
    errors.extend(
        f"{plan}: {identifier} has no executable work-unit coverage"
        for identifier in sorted(criteria - covered)
    )
    errors.extend(
        f"{plan}: {identifier} is not declared by its Spec"
        for identifier in sorted(covered - criteria)
    )
    if completion_candidate:
        errors.extend(
            f"{path}: {issue}"
            for path, state in issued_states.items()
            if state.valid
            for issue in state.issues
        )
        valid_promotion = not promotion_findings(
            plan, stage12_declared_identifiers(root=root), root=root
        )
        _, completion_issues = effective_package(
            root, spec_path.parent, promotion_valid=valid_promotion
        )
        errors.extend(f"{spec_path.parent}: {issue}" for issue in completion_issues)
    return errors


PROMOTION_NONE = "none"

PROMOTION_TARGET_STAGES = (
    ".agents",
    "docs/01.requirements",
    "docs/02.architecture",
    "docs/05.operations",
)


CURRENT_STATUSES = frozenset({"approved", "active", "accepted"})


DECLARED_STATUS = re.compile(r"^status:\s*\"?([A-Za-z-]+)\"?\s*$", re.MULTILINE)


BACKTICKED_PATH = re.compile(r"`([^`]+)`")


def _declared_status(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ""
    match = DECLARED_STATUS.search(text)
    return match.group(1) if match else ""


def promotion_rows(text: str) -> list[list[str]]:
    """Return the authored rows of the Promotion table, header and rule removed."""

    rows: list[list[str]] = []
    for line in _markdown_section(text, "Promotion").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 3:
            continue
        if cells[0].casefold() == "durable contract":
            continue
        if all(set(cell) <= {"-", ":", " "} for cell in cells):
            continue
        rows.append(cells)
    return rows


def promotion_findings(
    plan_path: Path,
    declared: set[str],
    *,
    root: Path | None = None,
) -> list[str]:
    """Report a Promotion declaration that is empty or does not resolve.

    This is the forward-looking sibling of `spec_traceability_findings`. That
    one asks whether the authority a Spec was built on exists; this one asks
    whether the authority a package left behind exists. Both resolve named
    identifiers through `stage12_declared_identifiers`, so what counts as
    current authority has one definition rather than two.
    """

    base = ROOT if root is None else root
    try:
        text = plan_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return []
    try:
        rel = plan_path.relative_to(base).as_posix()
    except ValueError:
        rel = plan_path.as_posix()

    rows = promotion_rows(text)
    if not rows:
        return [
            f"{rel}: the Promotion declaration has no row; a package that "
            "promoted nothing states that in one explicit row"
        ]

    findings: list[str] = []
    stated_none = [row for row in rows if row[0].casefold() == PROMOTION_NONE]
    if stated_none and len(rows) > 1:
        findings.append(
            f"{rel}: the Promotion declaration states `none` beside a promoted "
            "contract; a package promoted nothing or it promoted something"
        )
    for row in rows:
        if row[0].casefold() == PROMOTION_NONE:
            continue
        target = BACKTICKED_PATH.search(row[1])
        if target is None:
            findings.append(
                f"{rel}: `{row[0]}` names no target path; a promoted contract "
                "names the current document that now states it"
            )
            continue
        candidate = target.group(1)
        relative = _normalized_repo_path(candidate)
        if (
            relative is None
            or not any(
                candidate.startswith(stage + "/") for stage in PROMOTION_TARGET_STAGES
            )
            or any(
                (base / PurePosixPath(*relative.parts[:index])).is_symlink()
                for index in range(1, len(relative.parts) + 1)
            )
        ):
            findings.append(
                f"{rel}: `{candidate}` is not a contained Stage 00, 01, 02, or 05 path; a "
                "promotion target is current governance, Requirement, or "
                "Architecture or Operations authority"
            )
            continue
        resolved = base / candidate
        if not resolved.is_file():
            findings.append(
                f"{rel}: `{candidate}` does not resolve to a document that exists"
            )
            continue
        status = _declared_status(resolved)
        if status not in CURRENT_STATUSES:
            findings.append(
                f"{rel}: `{candidate}` declares `{status or 'no status'}`; a "
                "promotion target is a current document"
            )
            continue
        for identifier in sorted(set(AUTHORITY_ID.findall(row[2])) - declared):
            findings.append(
                f"{rel}: {identifier} does not resolve to a current Stage 01 or "
                "Stage 02 document that declares it"
            )
    return findings


def completed_package_plans(root: Path | None = None) -> list[Path]:
    """Return completed Plans that have not yet left current Stage 03."""

    base = ROOT if root is None else root
    plans = sorted(base.glob("docs/03.specs/*/plan.md"))
    return [plan for plan in plans if current_completion_candidate(base, plan.parent)]


def validate_spec_package_promotion(packages: set[str] | None = None) -> list[str]:
    """Require each current completed package to declare a valid promotion.

    Once disposition moves a package under Stage 98, its body is immutable
    historical evidence. Current provenance and ownership then belong to the
    Stage 98 catalog envelope rather than to semantic revalidation of the
    frozen Plan.
    """

    plans = completed_package_plans()
    declared = stage12_declared_identifiers()
    findings: list[str] = []
    for plan in plans:
        if packages is not None and plan.parent.name not in packages:
            continue
        findings.extend(promotion_findings(plan, declared))
    return findings


def validate_stage03_package_completeness() -> list[str]:
    """Require one registered `spec.md` authority in every Spec Package."""

    registry, diagnostics = load_registry(
        DOCUMENT_CONTRACT_REGISTRY,
        repo_root=DOCUMENT_CONTRACT_REGISTRY.parents[2],
    )
    if registry is None or diagnostics:
        return [
            "Stage 03 package completeness requires a valid document contract registry"
        ]
    package_profiles = {
        profile.id: profile
        for profile in registry.profiles
        if profile.id == "sdlc:spec"
    }
    package_patterns = {
        PurePosixPath(target).parent.as_posix()
        for profile in package_profiles.values()
        for target in profile.targets
    }
    package_dirs = {
        path
        for pattern in package_patterns
        for path in ROOT.glob(pattern)
        if path.is_dir()
    }
    errors: list[str] = []
    for package_dir in sorted(package_dirs):
        package_path = package_dir.relative_to(ROOT).as_posix()
        if package_dir.is_symlink():
            errors.append(
                f"{package_path}: package must be a regular directory, not a symlink"
            )
            continue
        paths = sorted(package_dir.rglob("*"))
        if not any(path.is_file() or path.is_symlink() for path in paths):
            continue
        present: set[str] = set()
        for path in paths:
            relative_path = path.relative_to(ROOT).as_posix()
            if path.is_symlink():
                errors.append(f"{relative_path}: package members must not be symlinks")
                continue
            if not path.is_file() or path.suffix != ".md":
                continue
            parsed, document_diagnostics = parse_frontmatter(
                path.read_text(encoding="utf-8"), path=relative_path
            )
            if parsed is None or document_diagnostics:
                errors.append(
                    f"{relative_path}: package member has invalid Frontmatter"
                )
                continue
            profile, profile_diagnostics = resolve_profile(
                registry, path=relative_path, fields=parsed.fields
            )
            identity_diagnostics = check_identity(
                registry,
                {
                    "path": relative_path,
                    "fields": {
                        key: value.value for key, value in parsed.fields.items()
                    },
                },
            )
            if profile is None or profile_diagnostics or identity_diagnostics:
                errors.append(
                    f"{relative_path}: package member has invalid registered identity"
                )
                continue
            _number, owner = _profile_path_binding(profile, relative_path)
            if owner == package_path:
                present.add(profile.id)
        roots = present & package_profiles.keys()
        if roots != {"sdlc:spec"}:
            errors.append(
                f"{package_path}: Spec Package requires exactly one registered spec.md authority"
            )
    return errors


def tdd_coverage(tasks_dir: Path, *, fail_on_missing: bool) -> int:
    """Render the deterministic current Task evidence summary."""

    if not tasks_dir.is_dir():
        print(f"Tasks directory not found: {tasks_dir}")
        return 1

    print("=== Task Evidence Summary ===")
    if fail_on_missing:
        print("Mode: fail on unavailable required completion evidence")
    print()

    total = 0
    with_evidence = 0
    pending = 0
    cancelled = 0
    unavailable = 0
    for task_file in iter_tdd_task_files(tasks_dir):
        text = task_file.read_text(encoding="utf-8")
        results = evaluate_task_tdd_evidence(task_file.name, text, path=task_file)
        for result in results:
            total += 1
            if result.has_evidence:
                with_evidence += 1
            elif result.disposition == "pending":
                pending += 1
            elif result.disposition == "cancelled":
                cancelled += 1
            else:
                unavailable += 1
            marker = {
                "complete": "✅",
                "pending": "⏳",
                "cancelled": "⊘",
                "unavailable": "❌",
            }[result.disposition]
            print(f"{marker} {task_file.name} {result.task_id} [{result.disposition}]")
            for issue in result.issues:
                print(issue, file=sys.stderr)

    print()
    print(f"Total in-scope Tasks: {total}")
    print(f"Completed Tasks with evidence: {with_evidence}")
    print(f"Pending Tasks: {pending}")
    print(f"Cancelled Tasks: {cancelled}")
    print(f"Unavailable Tasks: {unavailable}")
    if not total:
        print("Task Evidence: N/A (no in-scope Tasks found)")

    if fail_on_missing and unavailable:
        print(
            "ERROR: Tasks are missing required completion evidence.",
            file=sys.stderr,
        )
        return 1
    return 0
