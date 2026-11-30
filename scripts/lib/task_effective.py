"""One fail-closed reader for current Task state and acceptance evidence."""

from __future__ import annotations

from dataclasses import dataclass
import json
import fnmatch
from pathlib import Path
import re
import subprocess

try:
    from .frontmatter_parsing import parse_frontmatter
    from .document_projection import _visible_markdown, without_acceptance_labels
    from .archive_history import revision_regular_text, revision_regular_members
    from .document_path_binding import _package_structure, bound_reassignment_target
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from frontmatter_parsing import parse_frontmatter
    from document_projection import _visible_markdown, without_acceptance_labels
    from archive_history import revision_regular_text, revision_regular_members
    from document_path_binding import _package_structure, bound_reassignment_target


try:
    from .task_evidence import (
        STATES,
        ITEM_ID,
        EffectiveTask,
        accepted_criterion,
        _section,
        _rows,
        _checks,
        _passed,
        historical_regular_blob,
        _qualified_resolution,
        effective_task,
        had_retained_execution_start,
    )
except ImportError:  # direct scripts/lib import mode
    from task_evidence import (
        STATES,
        ITEM_ID,
        EffectiveTask,
        accepted_criterion,
        _section,
        _rows,
        _checks,
        _passed,
        historical_regular_blob,
        _qualified_resolution,
        effective_task,
        had_retained_execution_start,
    )

try:
    from .prospective_authority import authority_changed_since_task
    from .task_proof import (
        _generation_for_task,
        _approval_input_changed,
        _criterion_meaning,
        _work_units_changed,
        same_retained_commit_evidence,
    )
except ImportError:  # direct scripts/lib import mode
    from prospective_authority import authority_changed_since_task
    from task_proof import (
        _generation_for_task,
        _approval_input_changed,
        _criterion_meaning,
        _work_units_changed,
        same_retained_commit_evidence,
    )


def _task_input_changed_since_proof(
    root: Path,
    task: Path,
    current_text: str,
    revision: str | None = None,
    generation: str | None = None,
) -> bool:
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if shallow.returncode or shallow.stdout.strip() != "false":
        return True
    proof_revision = _task_evidence_revision(root, task, revision)
    if proof_revision is None:
        return not _fresh_task_completion(root, task, revision)
    previous = subprocess.run(
        ["git", "show", f"{proof_revision}:{task.relative_to(root).as_posix()}"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if previous.returncode:
        return True
    prior, prior_errors = parse_frontmatter(previous.stdout, path=task.as_posix())
    current, current_errors = parse_frontmatter(current_text, path=task.as_posix())
    if prior is None or current is None or prior_errors or current_errors:
        return True
    bind_identity = (
        generation or _generation_for_task(root, task, revision)
    ) == "6.0.0"
    if _criterion_meaning(
        prior.body, bind_identity=bind_identity
    ) != _criterion_meaning(current.body, bind_identity=bind_identity):
        return True
    old_mapping, old_mapping_valid = _rows(
        _section(_visible_markdown(prior.body), "Acceptance Evidence"),
        ("Acceptance", "Checks"),
    )
    new_mapping, new_mapping_valid = _rows(
        _section(_visible_markdown(current.body), "Acceptance Evidence"),
        ("Acceptance", "Checks"),
    )
    if (
        bind_identity
        and old_mapping_valid
        and new_mapping_valid
        and old_mapping != new_mapping
    ):
        return True
    for heading in ("Objective", "Authorization and Inputs"):
        if (_section(_visible_markdown(prior.body), heading) or "").strip() != (
            _section(_visible_markdown(current.body), heading) or ""
        ).strip():
            return True
    old_rows, old_valid = _rows(
        _section(_visible_markdown(prior.body), "Verification Evidence"),
        ("Check", "Command or review", "Result"),
        allow_other_tables=True,  # retained v3 narratives may contain unrelated H3 tables
    )
    new_rows, new_valid = _rows(
        _section(_visible_markdown(current.body), "Verification Evidence"),
        ("Check", "Command or review", "Result", "Evidence"),
    )
    if old_valid and new_valid:
        current_checks = {row[0]: (row[1], row[3]) for row in new_rows}
        return any(current_checks.get(row[0]) != (row[1], row[2]) for row in old_rows)
    old_current_rows, old_current_valid = _rows(
        _section(_visible_markdown(prior.body), "Verification Evidence"),
        ("Check", "Command or review", "Result", "Evidence"),
    )
    if old_current_valid and new_valid:
        current_checks = {row[0]: tuple(row[1:]) for row in new_rows}
        return any(
            current_checks.get(row[0]) is None
            or current_checks[row[0]][:2] != tuple(row[1:3])
            or not same_retained_commit_evidence(
                root, row[3], current_checks[row[0]][2], revision
            )
            for row in old_current_rows
        )
    return True


def _task_evidence_revision(
    root: Path, task: Path, horizon: str | None = None
) -> str | None:
    relative = task.relative_to(root).as_posix()
    history = subprocess.run(
        ["git", "rev-list", horizon or "HEAD", "--", relative],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if history.returncode:
        return None
    revisions = history.stdout.splitlines()
    for revision in reversed(revisions):
        version = subprocess.run(
            ["git", "show", f"{revision}:{relative}"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        if version.returncode:
            continue
        parsed, errors = parse_frontmatter(version.stdout, path=relative)
        if parsed is None or errors:
            continue
        status = parsed.fields.get("status")
        if (status is not None and status.value == "completed") or (
            status is None
            and effective_task(
                version.stdout, root=root, path=task, revision=revision
            ).complete
        ):
            return revision
    return None


def _fresh_task_completion(root: Path, task: Path, horizon: str | None = None) -> bool:
    """Allow first completion only with complete nonterminal prior history."""

    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if shallow.returncode or shallow.stdout.strip() != "false":
        return False
    relative = task.relative_to(root).as_posix()
    history = subprocess.run(
        ["git", "rev-list", horizon or "HEAD", "--", relative],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if history.returncode:
        return False
    revisions = history.stdout.splitlines()
    if not revisions:
        existing = subprocess.run(
            ["git", "cat-file", "-e", f"{horizon or 'HEAD'}:{relative}"],
            cwd=root,
            capture_output=True,
            check=False,
        )
        return existing.returncode != 0 and task.is_file() and not task.is_symlink()
    for revision in revisions:
        source = subprocess.run(
            ["git", "show", f"{revision}:{relative}"],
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
        status = parsed.fields.get("status")
        state = (
            status.value if status is not None else effective_task(source.stdout).state
        )
        if state not in STATES or state in {"completed", "cancelled"}:
            return False
    return True


def approved_cancelled_scope(
    root: Path,
    package: Path,
    paths: list[Path],
    revision: str | None = None,
    *,
    require_completion: bool = True,
) -> bool:
    """Bind every withdrawn AC to one specifically referenced approved scope."""

    for task_path in paths:
        task_text = (
            revision_regular_text(
                root, revision, task_path.relative_to(root).as_posix()
            )
            if revision
            else task_path.read_text(encoding="utf-8")
        )
        if task_text is None:
            return False
        parsed, errors = parse_frontmatter(task_text, path=task_path.as_posix())
        if parsed is None or errors or parsed.fields.get("cancellation") is None:
            return False
        try:
            receipt = json.loads(parsed.fields["cancellation"].value)
        except (ValueError, TypeError):
            return False
        if (
            not isinstance(receipt, dict)
            or set(receipt) != {"reason", "authorization_ref", "criteria_disposition"}
            or not all(
                isinstance(value, str) and value.strip() for value in receipt.values()
            )
        ):
            return False
        reference = receipt["authorization_ref"]
        match = re.fullmatch(
            r"(?:(?P<revision>[0-9a-f]{40,64}):)?(?P<path>docs/03\.specs/[^/]+/(?:spec|plan)\.md)",
            reference,
        )
        if match is None:
            return False
        relative, authority_revision = match.group("path"), match.group("revision")
        if relative not in {
            (package / "spec.md").relative_to(root).as_posix(),
            (package / "plan.md").relative_to(root).as_posix(),
        }:
            return False
        current = root / relative
        if revision is None and (current.is_symlink() or not current.is_file()):
            return False
        if authority_revision is None:
            source = (
                revision_regular_text(root, revision, relative)
                if revision
                else current.read_text(encoding="utf-8")
            )
        else:
            reachable = subprocess.run(
                [
                    "git",
                    "merge-base",
                    "--is-ancestor",
                    authority_revision,
                    revision or "HEAD",
                ],
                cwd=root,
                capture_output=True,
                check=False,
            )
            if reachable.returncode or not historical_regular_blob(
                root, authority_revision, relative
            ):
                return False
            blob = subprocess.run(
                ["git", "show", f"{authority_revision}:{relative}"],
                cwd=root,
                text=True,
                capture_output=True,
                check=False,
            )
            if blob.returncode:
                return False
            source = blob.stdout
        authority, authority_errors = parse_frontmatter(source, path=relative)
        current_text = (
            revision_regular_text(root, revision, relative)
            if revision
            else current.read_text(encoding="utf-8")
        )
        current_authority, current_errors = (
            parse_frontmatter(current_text, path=relative)
            if current_text is not None
            else (None, ())
        )
        if (
            authority is None
            or current_authority is None
            or authority_errors
            or current_errors
        ):
            return False
        kind = "spec" if current.name == "spec.md" else "plan"
        if (
            authority.fields.get("type") is None
            or authority.fields["type"].value != f"sdlc/{kind}"
            or authority.fields.get("status") is None
            or authority.fields["status"].value
            not in {"approved", "in-progress", "blocked", "completed"}
        ):
            return False
        if any(
            (_section(_visible_markdown(authority.body), heading) or "").strip()
            != (
                _section(_visible_markdown(current_authority.body), heading) or ""
            ).strip()
            for heading in ("Scope", "Contracts", "Acceptance Criteria")
        ):
            return False
        scope = "\n".join(
            (_section(_visible_markdown(authority.body), heading) or "")
            for heading in ("Scope", "Contracts", "Acceptance Criteria")
        )
        task_state = effective_task(
            task_text, root=root, path=task_path, revision=revision
        )
        cancelled_items = {
            item for item, state in task_state.item_states if state == "cancelled"
        }
        affected = (
            {
                criterion
                for item, criteria in task_state.item_acceptance
                if item in cancelled_items
                for criterion in criteria
            }
            if cancelled_items
            else set(task_state.acceptance_ids)
        )
        if (
            not task_state.valid
            or not affected
            or (task_state.state != "cancelled" and not cancelled_items)
        ):
            return False
        for criterion in affected:
            pattern = rf"(?im)^.*\b{re.escape(criterion)}\b.*(?:scope change|범위 변경).*?$|^.*(?:scope change|범위 변경).*\b{re.escape(criterion)}\b.*?$"
            if re.search(pattern, scope) and re.search(
                pattern, receipt["criteria_disposition"]
            ):
                continue
            work_units, valid_units = _rows(
                _section(_visible_markdown(authority.body), "Work Units"),
                (
                    "Work Unit",
                    "Criteria",
                    "Work",
                    "Dependencies",
                    "Task",
                    "Verification",
                ),
            )
            current_units, current_valid = _rows(
                _section(_visible_markdown(current_authority.body), "Work Units"),
                (
                    "Work Unit",
                    "Criteria",
                    "Work",
                    "Dependencies",
                    "Task",
                    "Verification",
                ),
            )
            if kind != "plan" or not valid_units or not current_valid:
                return False
            sibling_path = bound_reassignment_target(
                root,
                package,
                parsed.fields["artifact_id"].value,
                criterion,
                receipt["criteria_disposition"],
                work_units,
                revision,
            )
            if sibling_path is None or sibling_path != bound_reassignment_target(
                root,
                package,
                parsed.fields["artifact_id"].value,
                criterion,
                receipt["criteria_disposition"],
                current_units,
                revision,
            ):
                return False
            sibling_text = (
                revision_regular_text(
                    root, revision, sibling_path.relative_to(root).as_posix()
                )
                if revision
                else sibling_path.read_text(encoding="utf-8")
            )
            sibling = (
                effective_task(
                    sibling_text, root=root, path=sibling_path, revision=revision
                )
                if sibling_text
                else None
            )
            if (
                sibling is None
                or not sibling.valid
                or sibling.state == "cancelled"
                or criterion not in sibling.acceptance_ids
            ):
                return False
            if require_completion and (
                not sibling.complete
                or not accepted_criterion(sibling_text, criterion, sibling_path)
                or _task_input_changed_since_proof(
                    root, sibling_path, sibling_text, revision
                )
                or any(
                    _authority_changed_since_task(
                        root,
                        sibling_path.parent.parent / f"{name}.md",
                        sibling_path,
                        revision,
                    )
                    for name in ("spec", "plan")
                )
            ):
                return False
    return True


def _authority_changed_since_task(
    root: Path, authority: Path, task: Path, revision: str | None = None
) -> bool:
    task_revision = _task_evidence_revision(root, task, revision)
    if task_revision is None:
        return False
    return authority_changed_since_task(root, authority, task, task_revision, revision)


def effective_package(
    root: Path,
    package: Path,
    *,
    promotion_valid: bool,
    revision: str | None = None,
    require_materialized: bool = False,
    generation: str | None = None,
) -> tuple[bool, tuple[str, ...]]:
    """Derive package completion from issued Tasks and existing promotion evidence."""

    if generation is None:
        try:
            from .spec_plan_authority import select_contract_generation
        except ImportError:  # direct scripts/lib import mode
            from spec_plan_authority import select_contract_generation
        try:
            generation = select_contract_generation(root, package, revision)
        except ValueError as error:
            return False, (str(error),)
    task_paths, structure_issues = _package_structure(root, package, revision)
    if structure_issues:
        return False, structure_issues
    if revision:
        shallow = subprocess.run(
            ["git", "rev-parse", "--is-shallow-repository"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        if shallow.returncode or shallow.stdout.strip() != "false":
            return False, ("historical source history is shallow or unavailable",)

    def read(path: Path) -> str | None:
        return (
            revision_regular_text(root, revision, path.relative_to(root).as_posix())
            if revision
            else (
                path.read_text(encoding="utf-8")
                if path.is_file() and not path.is_symlink()
                else None
            )
        )

    issues: list[str] = []
    task_bodies: list[str] = []
    for name in ("spec.md", "plan.md"):
        path = package / name
        text = read(path)
        if text is None:
            return False, (f"missing {name}",)
        parsed, errors = parse_frontmatter(text, path=path.as_posix())
        if (
            parsed is None
            or errors
            or parsed.fields.get("status") is None
            or parsed.fields["status"].value
            not in (
                {"approved"}
                if generation == "6.0.0"
                else {"approved", "in-progress", "blocked", "completed"}
            )
        ):
            issues.append(f"{name} has no current execution authority")
        elif require_materialized and parsed.fields["status"].value != "completed":
            issues.append(f"{name} has no completed source summary")
        if revision is None and _approval_input_changed(root, path, text):
            issues.append(f"{name} acceptance changed after Task evidence")
    tasks = []
    for path in task_paths:
        text = read(path)
        if text is None:
            issues.append(f"{path.name} is not a regular Task")
            continue
        parsed_task, parse_errors = parse_frontmatter(text, path=path.as_posix())
        if parsed_task is None or parse_errors:
            issues.append(f"{path.name} frontmatter is unavailable")
            continue
        task_bodies.append(_visible_markdown(parsed_task.body))
        task = effective_task(
            text, generation=generation, root=root, path=path, revision=revision
        )
        tasks.append(task)
        if (
            not task.valid
            or task.state not in {"completed", "cancelled"}
            or (task.state == "completed" and not task.complete)
        ):
            issues.append(f"{path.name} is unfinished or its acceptance is unavailable")
        if (
            task.state == "completed"
            and revision is None
            and _approval_input_changed(root, path, text)
        ):
            issues.append(f"{path.name} acceptance changed after its evidence")
        if task.state == "completed" and _task_input_changed_since_proof(
            root, path, text, revision, generation
        ):
            issues.append(
                f"{path.name} completion inputs changed after their first retained proof"
            )
        if task.state == "completed" and any(
            _authority_changed_since_task(root, package / name, path, revision)
            for name in ("spec.md", "plan.md")
        ):
            try:
                from .authority_rebase import unsafe_git_context
            except ImportError:  # pragma: no cover - direct scripts/lib import mode
                from authority_rebase import unsafe_git_context
            blocked = unsafe_git_context(root)
            issues.append(
                f"{path.name} precedes changed Spec or Plan acceptance"
                + (f"; reviewed rebase not checked: {blocked}" if blocked else "")
            )
        kind_rows, _ = _rows(
            _section(_visible_markdown(text), "Authorization and Inputs"),
            ("Input", "Required state", "Source"),
        )
        if any(
            len(row) == 3
            and row[0].casefold() == "change kind"
            and row[1].casefold() == "behavior"
            for row in kind_rows
        ):
            checks, _ = _rows(
                _section(_visible_markdown(text), "Verification Evidence"),
                ("Check", "Command or review", "Result", "Evidence"),
            )
            for phase in ("red", "green"):
                if not any(
                    len(row) == 4
                    and re.search(rf"\b{phase}\b", row[0].casefold())
                    and (row[2] == "FAIL" if phase == "red" else _passed(row[2]))
                    for row in checks
                ):
                    issues.append(f"{path.name} lacks {phase.upper()} evidence")
            if not re.search(
                r"\bREFACTOR\b",
                _section(
                    _visible_markdown(text),
                    "Review and Completion",
                    include_subsections=True,
                )
                or "",
                re.IGNORECASE,
            ):
                issues.append(f"{path.name} lacks REFACTOR review")
    if tasks and all(task.state == "cancelled" for task in tasks):
        issues.append("all issued Tasks are cancelled")
    cancelled_paths = [
        path
        for path, task in zip(task_paths, tasks)
        if task.state == "cancelled"
        or any(state == "cancelled" for _, state in task.item_states)
    ]
    if cancelled_paths and not approved_cancelled_scope(
        root, package, cancelled_paths, revision
    ):
        issues.append("cancelled Task scope disposition is unavailable")
    review = any(
        len(row) == 4
        and "independent" in row[0].casefold()
        and "review" in row[0].casefold()
        and _passed(row[2])
        for body in task_bodies
        for row in _rows(
            _section(body, "Verification Evidence"),
            ("Check", "Command or review", "Result", "Evidence"),
        )[0]
    )
    if not review:
        issues.append("independent package review is unavailable")
    if not promotion_valid:
        issues.append("Promotion receipt is unavailable")
    return not issues, tuple(issues)


def parent_summary(
    root: Path,
    package: Path,
    *,
    current: tuple[str, str],
    promotion_valid: bool,
    cancellation_valid: bool = True,
) -> tuple[str | None, tuple[str, ...]]:
    """One Task-derived Spec/Plan summary for preview and read-only checks."""

    parent_states = {
        "draft",
        "in-review",
        "approved",
        "in-progress",
        "blocked",
        "completed",
        "cancelled",
        "superseded",
    }
    if any(status not in parent_states for status in current):
        return None, ("current parent status is unavailable",)
    paths, structure_issues = _package_structure(root, package)
    if structure_issues:
        return None, structure_issues
    tasks = [
        effective_task(path.read_text(encoding="utf-8"), root=root, path=path)
        for path in paths
    ]
    if any(not task.valid for task in tasks):
        return None, tuple(
            issue for task in tasks if not task.valid for issue in task.issues
        ) or ("issued Task state is unavailable",)
    states = [task.state for task in tasks]
    if any(
        status in {"completed", "cancelled", "superseded"} for status in current
    ) and not all(state in {"completed", "cancelled"} for state in states):
        return None, ("terminal parent cannot resume Task execution",)
    if "superseded" in current:
        return (
            ("superseded", ())
            if current == ("superseded", "superseded")
            else (None, ("parent supersession statuses disagree",))
        )
    if "cancelled" in current:
        if (
            current == ("cancelled", "cancelled")
            and all(state == "cancelled" for state in states)
            and cancellation_valid
            and approved_cancelled_scope(root, package, paths, require_completion=False)
        ):
            return "cancelled", ()
        return None, (
            "cancelled parent requires approved withdrawal of every issued Task",
        )
    if any(status in {"draft", "in-review"} for status in current):
        if current[0] == current[1] and all(
            state in {"draft", "ready", "cancelled"} for state in states
        ):
            return current[0], ()
        return None, ("authority phase requires its own approval transition",)
    if "blocked" in states:
        return "blocked", ()
    if "in-progress" in states or (
        "completed" in states and any(state in {"draft", "ready"} for state in states)
    ):
        return "in-progress", ()
    if "completed" in states and all(
        state in {"completed", "cancelled"} for state in states
    ):
        complete, issues = effective_package(
            root, package, promotion_valid=promotion_valid
        )
        return ("completed", ()) if complete else (None, issues)
    if all(state == "cancelled" for state in states):
        proven = cancellation_valid and approved_cancelled_scope(
            root, package, paths, require_completion=False
        )
        return (
            ("cancelled", ())
            if proven
            else (None, ("all-cancelled scope disposition is unavailable",))
        )
    if any(had_retained_execution_start(root, path) for path in paths):
        return "in-progress", ()
    if current[0] == current[1] and current[0] == "approved":
        return "approved", ()
    return None, ("Task history does not justify a parent summary",)
