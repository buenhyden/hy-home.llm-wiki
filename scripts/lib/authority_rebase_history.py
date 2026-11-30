"""Locate the committed candidate observed by a reviewed authority receipt."""

from __future__ import annotations

import hashlib
from pathlib import Path

try:
    from .authority_rebase import (
        _OID,
        _document,
        _git,
        _historical,
        _receipt,
    )
    from .document_projection import _visible_markdown
    from .document_path_binding import _package_structure
    from .task_evidence import _rows, _section, effective_task
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from authority_rebase import _OID, _document, _git, _historical, _receipt
    from document_projection import _visible_markdown
    from document_path_binding import _package_structure
    from task_evidence import _rows, _section, effective_task


def sealed_revision(
    root: Path,
    baseline: str,
    horizon: str,
    targets: list[dict],
    owner_relative: str,
    owner,
    receipt: dict,
) -> str | None:
    """Find one reachable commit with all target bytes and both review rows."""
    names = (receipt["authorization_check"], receipt["independent_review_check"])
    columns = ("Check", "Command or review", "Result", "Evidence")
    current_rows, current_ok = _rows(
        _section(_visible_markdown(owner.body), "Verification Evidence"), columns
    )
    if not current_ok:
        return None
    history = _git(
        root,
        "rev-list",
        "--reverse",
        f"{baseline}..{horizon}",
        "--",
        *(target["path"] for target in targets),
        owner_relative,
    )
    if history is None:
        return None
    for raw in history.splitlines():
        try:
            revision = raw.decode("ascii")
        except UnicodeError:
            return None
        if _OID.fullmatch(revision) is None:
            return None
        if _git(root, "merge-base", "--is-ancestor", baseline, revision) is None:
            continue
        if any(
            (source := _historical(root, revision, target["path"])) is None
            or hashlib.sha256(source).hexdigest() != target["candidate_sha256"]
            for target in targets
        ):
            continue
        prior_source = _historical(root, revision, owner_relative)
        prior = _document(prior_source, owner_relative)
        if prior is None or _receipt(prior) != receipt:
            continue
        fields = {key: item.value for key, item in prior.fields.items()}
        current_fields = {key: item.value for key, item in owner.fields.items()}
        if fields.get("status") not in {"ready", "in-progress", "completed"} or any(
            fields.get(key) != current_fields.get(key)
            for key in ("type", "artifact_id", "parent_ids", "initial_authorization")
        ):
            continue
        state = effective_task(
            prior_source.decode("utf-8"),
            generation="6.0.0",
            root=root,
            path=root / owner_relative,
            revision=revision,
        )
        if not state.valid or (fields["status"] == "completed" and not state.complete):
            continue
        prior_rows, prior_ok = _rows(
            _section(_visible_markdown(prior.body), "Verification Evidence"), columns
        )
        if prior_ok and all(
            [row for row in prior_rows if row[0] == name]
            == [row for row in current_rows if row[0] == name]
            for name in names
        ):
            return revision
    return None


def retained_task_context(
    root: Path, package: Path, sealed: str, revision: str | None
) -> Path | None:
    """Use a real, unchanged completed Task from a changed target package."""
    try:
        from .authority_rebase import _source
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from authority_rebase import _source

    paths, issues = _package_structure(root, package, sealed)
    if issues:
        return None
    for path in paths:
        relative = path.relative_to(root).as_posix()
        former = _historical(root, sealed, relative)
        if former is None or former != _source(root, relative, revision):
            continue
        state = effective_task(
            former.decode("utf-8"),
            generation="6.0.0",
            root=root,
            path=path,
            revision=sealed,
        )
        if state.valid and state.state == "completed" and state.complete:
            return path
    return None
