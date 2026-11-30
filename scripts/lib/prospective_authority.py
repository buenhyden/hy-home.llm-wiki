"""Fail-closed generation-6 prospective authority extension checks."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

try:
    from .archive_history import revision_regular_text
    from .document_projection import _visible_markdown
    from .frontmatter_parsing import parse_frontmatter
    from .lifecycle_types import ACCEPTANCE_ID
    from .task_evidence import _rows, _section
    from .task_proof import _generation_for_task, _work_units_changed
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from archive_history import revision_regular_text
    from document_projection import _visible_markdown
    from frontmatter_parsing import parse_frontmatter
    from lifecycle_types import ACCEPTANCE_ID
    from task_evidence import _rows, _section
    from task_proof import _generation_for_task, _work_units_changed


def authority_changed_since_task(
    root: Path,
    authority: Path,
    task: Path,
    task_revision: str,
    revision: str | None = None,
    *,
    allow_rebase: bool = True,
) -> bool:
    former = subprocess.run(
        ["git", "show", f"{task_revision}:{authority.relative_to(root).as_posix()}"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if former.returncode:
        return True
    old, errors = parse_frontmatter(former.stdout, path=authority.as_posix())
    current_text = (
        revision_regular_text(root, revision, authority.relative_to(root).as_posix())
        if revision
        else authority.read_text(encoding="utf-8")
    )
    if current_text is None:
        return True
    current, current_errors = parse_frontmatter(current_text, path=authority.as_posix())
    if old is None or current is None or errors or current_errors:
        return True
    headings = (
        ("Scope",)
        if authority.name == "plan.md"
        else ("Scope", "Contracts", "Acceptance Criteria")
    )
    normalize = lambda body, heading: re.sub(
        r"\bAC-[0-9]+:\s*", "", _section(_visible_markdown(body), heading) or ""
    ).strip()
    changed = (
        authority.name == "plan.md"
        and (
            _work_units_changed(old.body, current.body)
            or (
                _generation_for_task(root, task, revision) == "6.0.0"
                and (
                    _section(_visible_markdown(old.body), "Global Constraints") or ""
                ).strip()
                != (
                    _section(_visible_markdown(current.body), "Global Constraints")
                    or ""
                ).strip()
            )
        )
    ) or any(
        normalize(old.body, heading) != normalize(current.body, heading)
        for heading in headings
    )
    if not changed or _approved_prospective_extension(
        root, task, task_revision, revision
    ):
        return False
    if allow_rebase and _generation_for_task(root, task, revision) == "6.0.0":
        try:
            from .authority_rebase import reviewed_authority_rebase
        except ImportError:  # pragma: no cover - direct scripts/lib import mode
            from authority_rebase import reviewed_authority_rebase
        if reviewed_authority_rebase(root, authority, task, task_revision, revision):
            return False
    return True


def _prospective_parent_input(
    root: Path, path: Path, kind: str, proof_revision: str, revision: str | None
):
    relative = path.relative_to(root).as_posix()
    former = subprocess.run(
        ["git", "show", f"{proof_revision}:{relative}"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    try:
        current_text = (
            revision_regular_text(root, revision, relative)
            if revision
            else path.read_text(encoding="utf-8")
        )
    except OSError:
        return None
    if former.returncode or current_text is None:
        return None
    old, old_errors = parse_frontmatter(former.stdout, path=relative)
    current, current_errors = parse_frontmatter(current_text, path=relative)
    if old is None or current is None or old_errors or current_errors:
        return None
    identity = current.fields.get("artifact_id")
    if identity is None or not identity.value.strip():
        return None
    if kind == "plan" and current.fields.get("parent_ids") is None:
        return None
    for key in ("type", "artifact_id", "parent_ids"):
        prior = old.fields.get(key)
        now = current.fields.get(key)
        if (prior.value if prior else None) != (now.value if now else None):
            return None
    if (
        current.fields.get("type") is None
        or current.fields["type"].value != f"sdlc/{kind}"
        or current.fields.get("status") is None
        or current.fields["status"].value != "approved"
    ):
        return None
    former_scope = (_section(_visible_markdown(old.body), "Scope") or "").strip()
    current_scope = (_section(_visible_markdown(current.body), "Scope") or "").strip()
    if not former_scope or not current_scope.startswith(former_scope + "\n"):
        return None
    return old, current, current_scope[len(former_scope) :].strip()


def _authorized_extension_task(
    root: Path,
    task: Path,
    unit: list[str],
    criteria: set[str],
    spec_id: str,
    plan_id: str,
    proof_revision: str,
    revision: str | None,
) -> str | None:
    link = re.fullmatch(r"\[[^\]]+\]\(tasks/(tsk-[0-9]{4}-[^/)]+\.md)\)", unit[4])
    if link is None:
        return None
    new_task = task.parent / link.group(1)
    if new_task == task or (revision is None and new_task.is_symlink()):
        return None
    relative = new_task.relative_to(root).as_posix()
    text = (
        revision_regular_text(root, revision, relative)
        if revision
        else new_task.read_text(encoding="utf-8")
        if new_task.is_file()
        else None
    )
    if text is None:
        return None
    old_task = subprocess.run(
        ["git", "cat-file", "-e", f"{proof_revision}:{relative}"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if old_task.returncode == 0:
        return None
    parsed, errors = parse_frontmatter(text, path=relative)
    if parsed is None or errors:
        return None
    fields = {key: value.value for key, value in parsed.fields.items()}
    try:
        parent_ids = json.loads(fields.get("parent_ids", ""))
    except (TypeError, ValueError):
        return None
    task_id = f"{spec_id}-TSK-{link.group(1)[4:8]}"
    if (
        fields.get("type") != "sdlc/task"
        or fields.get("artifact_id") != task_id
        or parent_ids != [plan_id]
        or fields.get("initial_authorization") != task_id
        or fields.get("status") not in {"ready", "in-progress", "blocked", "completed"}
    ):
        return None
    authorization = (
        _section(_visible_markdown(parsed.body), "Authorization and Inputs") or ""
    ).casefold()
    if (
        "authenticated" not in authorization
        or "prospectively authorizes" not in authorization
        or unit[0].split()[0].casefold() not in authorization
        or any(criterion.casefold() not in authorization for criterion in criteria)
    ):
        return None
    return task_id


def _approved_prospective_extension(
    root: Path, task: Path, proof_revision: str, revision: str | None
) -> bool:
    """Keep completed proof bound to retained rows when a new Task adds scope."""

    if _generation_for_task(root, task, revision) != "6.0.0":
        return False
    package = task.parent.parent
    spec_inputs = _prospective_parent_input(
        root, package / "spec.md", "spec", proof_revision, revision
    )
    plan_inputs = _prospective_parent_input(
        root, package / "plan.md", "plan", proof_revision, revision
    )
    if spec_inputs is None or plan_inputs is None:
        return False
    old_spec, current_spec, spec_scope = spec_inputs
    old_plan, current_plan, plan_scope = plan_inputs

    if (_section(_visible_markdown(old_spec.body), "Contracts") or "").strip() != (
        _section(_visible_markdown(current_spec.body), "Contracts") or ""
    ).strip():
        return False
    old_acceptance = _section(_visible_markdown(old_spec.body), "Acceptance Criteria")
    current_acceptance = _section(
        _visible_markdown(current_spec.body), "Acceptance Criteria"
    )
    acceptance_rows = None
    for columns in (
        ("ID", "Observable result", "Requirement ID"),
        ("ID", "Criterion", "Acceptance"),
    ):
        former_rows, former_valid = _rows(old_acceptance, columns)
        now_rows, now_valid = _rows(current_acceptance, columns)
        if former_valid and now_valid:
            acceptance_rows = (former_rows, now_rows)
            break
    if acceptance_rows is None:
        return False
    former_rows, now_rows = acceptance_rows
    former_by_id = {row[0]: row for row in former_rows}
    now_by_id = {row[0]: row for row in now_rows}
    if (
        len(former_by_id) != len(former_rows)
        or len(now_by_id) != len(now_rows)
        or any(now_by_id.get(key) != row for key, row in former_by_id.items())
    ):
        return False
    added_criteria = set(now_by_id) - set(former_by_id)
    if not added_criteria:
        return False

    if (
        _section(_visible_markdown(old_plan.body), "Global Constraints") or ""
    ).strip() != (
        _section(_visible_markdown(current_plan.body), "Global Constraints") or ""
    ).strip():
        return False
    columns = ("Work Unit", "Criteria", "Work", "Dependencies", "Task", "Verification")
    old_units, old_valid = _rows(
        _section(_visible_markdown(old_plan.body), "Work Units"), columns
    )
    new_units, new_valid = _rows(
        _section(_visible_markdown(current_plan.body), "Work Units"), columns
    )
    old_by_id = {row[0]: row for row in old_units}
    new_by_id = {row[0]: row for row in new_units}
    if (
        not old_valid
        or not new_valid
        or len(old_by_id) != len(old_units)
        or len(new_by_id) != len(new_units)
        or any(new_by_id.get(key) != row for key, row in old_by_id.items())
    ):
        return False
    added_units = [row for key, row in new_by_id.items() if key not in old_by_id]
    if not added_units:
        return False
    assigned_criteria: set[str] = set()
    new_task_ids: set[str] = set()
    for unit in added_units:
        criteria = set(ACCEPTANCE_ID.findall(unit[1]))
        if not criteria or not criteria.issubset(added_criteria):
            return False
        assigned_criteria.update(criteria)
        task_id = _authorized_extension_task(
            root,
            task,
            unit,
            criteria,
            old_spec.fields["artifact_id"].value,
            old_plan.fields["artifact_id"].value,
            proof_revision,
            revision,
        )
        if task_id is None:
            return False
        new_task_ids.add(task_id)
    if assigned_criteria != added_criteria:
        return False
    scope_bindings = (
        added_criteria | {row[0].split()[0] for row in added_units} | new_task_ids
    )
    for scope in (spec_scope, plan_scope):
        folded = scope.casefold()
        if (
            "prospective" not in folded
            or "completed task" not in folded
            or (
                "historical" not in folded
                and "no completed task is reopened" not in folded
            )
            or any(binding.casefold() not in folded for binding in scope_bindings)
        ):
            return False
    return True
