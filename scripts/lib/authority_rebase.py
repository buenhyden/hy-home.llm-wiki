"""Preserve older Task proof through a reviewed generation-six correction."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
from pathlib import Path

try:
    from .document_projection import _visible_markdown
    from .frontmatter_parsing import parse_frontmatter
    from .task_evidence import _checks, _rows, _section, effective_task
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_projection import _visible_markdown
    from frontmatter_parsing import parse_frontmatter
    from task_evidence import _checks, _rows, _section, effective_task


_OID = re.compile(r"[0-9a-f]{40}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_TASK = re.compile(r"SPEC-[0-9]{4}-TSK-[0-9]{4}\Z")
_TARGET_KEYS = {"path", "artifact_id", "baseline_sha256", "candidate_sha256"}
_RECEIPT_KEYS = {
    "baseline_revision",
    "targets",
    "scope",
    "acceptance",
    "authorization_check",
    "independent_review_check",
}
_SEAL_DOMAIN = b"P03-AUTHORITY-REBASE-V1\0"


def _git(root: Path, *args: str) -> bytes | None:
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", *args],
            cwd=root,
            env=environment,
            capture_output=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def unsafe_git_context(root: Path) -> str | None:
    """Name the ambient Git redirect blocking this route; editors are harmless."""
    index = _git(root, "rev-parse", "--git-path", "index")
    git_dir = _git(root, "rev-parse", "--absolute-git-dir")
    exec_path = _git(root, "--exec-path")
    if index is None or git_dir is None or exec_path is None:
        return "Git paths are unavailable"
    canonical_index = Path(index.decode("utf-8").strip())
    if not canonical_index.is_absolute():
        canonical_index = root / canonical_index
    canonical_git_dir = Path(git_dir.decode("utf-8").strip())
    if not canonical_git_dir.is_absolute():
        return "Git directory is not absolute"
    canonical_exec = Path(exec_path.decode("utf-8").strip())
    for key, value in os.environ.items():
        if key in {
            "GIT_PAGER",
            "GIT_EDITOR",
            "GIT_AUTHOR_NAME",
            "GIT_AUTHOR_EMAIL",
            "GIT_AUTHOR_DATE",
            "GIT_COMMITTER_NAME",
            "GIT_COMMITTER_EMAIL",
            "GIT_COMMITTER_DATE",
        }:
            continue
        if key == "GIT_NO_REPLACE_OBJECTS" and value == "1":
            continue
        if key == "GIT_CONFIG_PARAMETERS":
            try:
                parameters = shlex.split(value)
            except ValueError:
                return key
            if all(
                "=" in item
                and item.split("=", 1)[0].casefold()
                in {"core.hookspath", "user.name", "user.email"}
                for item in parameters
            ):
                continue
            return key
        if (
            key == "GIT_INDEX_FILE"
            and (Path(value) if Path(value).is_absolute() else root / value).resolve()
            == canonical_index.resolve()
        ):
            continue
        if (
            key == "GIT_DIR"
            and (Path(value) if Path(value).is_absolute() else root / value).resolve()
            == canonical_git_dir.resolve()
        ):
            continue
        if key == "GIT_PREFIX" and value == "":
            continue
        if key == "GIT_EXEC_PATH" and Path(value).resolve() == canonical_exec.resolve():
            continue
        if key.startswith("GIT_"):
            return key
    replaced = _git(root, "replace", "-l")
    if replaced is None:
        return "replace refs are unavailable"
    if replaced != b"":
        return "replace refs are present"
    return None


def _regular(root: Path, relative: str) -> Path | None:
    if not _canonical_path(relative):
        return None
    path = root / relative
    cursor = root
    for component in Path(relative).parts:
        cursor /= component
        if cursor.is_symlink():
            return None
    return path if path.is_file() else None


def _canonical_path(relative: str) -> bool:
    return bool(
        re.fullmatch(
            r"docs/03\.specs/[0-9]{4}-[^/]+/(?:spec|plan)\.md|"
            r"docs/03\.specs/[0-9]{4}-[^/]+/tasks/tsk-[0-9]{4}-[^/]+\.md",
            relative,
        )
    )


def _historical(root: Path, revision: str, relative: str) -> bytes | None:
    listing = _git(root, "ls-tree", "-z", "--full-tree", revision, "--", relative)
    if listing is None:
        return None
    entries = [entry for entry in listing.split(b"\0") if entry]
    if len(entries) != 1:
        return None
    try:
        metadata, name = entries[0].split(b"\t", 1)
        mode, kind, _ = metadata.split(b" ", 2)
    except ValueError:
        return None
    if (
        name != relative.encode()
        or mode not in {b"100644", b"100755"}
        or kind != b"blob"
    ):
        return None
    return _git(root, "show", f"{revision}:{relative}")


def _source(root: Path, relative: str, revision: str | None) -> bytes | None:
    if revision is not None:
        return _historical(root, revision, relative)
    path = _regular(root, relative)
    try:
        return path.read_bytes() if path is not None else None
    except OSError:
        return None


def _document(source: bytes | None, relative: str):
    if source is None:
        return None
    try:
        parsed, errors = parse_frontmatter(source.decode("utf-8"), path=relative)
    except UnicodeError:
        return None
    return parsed if parsed is not None and not errors else None


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def _json(text: str):
    try:
        return json.loads(text, object_pairs_hook=_pairs)
    except (TypeError, ValueError):
        return None


def _identity(parsed, kind: str, expected: str, parent: str | None = None) -> bool:
    if parsed is None:
        return False
    fields = {key: item.value for key, item in parsed.fields.items()}
    if fields.get("type") != f"sdlc/{kind}" or fields.get("artifact_id") != expected:
        return False
    if kind in {"spec", "plan"} and fields.get("status") != "approved":
        return False
    if kind == "task" and fields.get("status") not in {
        "ready",
        "in-progress",
        "completed",
    }:
        return False
    return kind == "spec" or _json(fields.get("parent_ids", "")) == [parent]


def _marker(parsed, relative: str, owner_relative: str, owner_id: str) -> bool:
    body = _visible_markdown(parsed.body)
    if len(re.findall(r"(?m)^## Authority Rebase\s*$", body)) != 1:
        return False
    rows, valid = _rows(_section(body, "Authority Rebase"), ("Task", "Receipt"))
    if not valid or len(rows) != 1 or rows[0][0] != owner_id:
        return False
    expected_link = os.path.relpath(owner_relative, start=str(Path(relative).parent))
    return bool(
        re.fullmatch(
            rf"\[[^\]\n]+\]\({re.escape(expected_link)}#authorization-and-inputs\)",
            rows[0][1],
        )
    )


def _receipt(parsed) -> dict[str, object] | None:
    section = _section(parsed.body, "Authorization and Inputs") or ""
    fences = re.findall(r"(?ms)^```json\s*\n(.*?)^```\s*$", section)
    if len(fences) != 1 or section.count("```") != 2:
        return None
    outer = _json(fences[0])
    if not isinstance(outer, dict) or set(outer) != {"authority_rebase"}:
        return None
    value = outer["authority_rebase"]
    return value if isinstance(value, dict) and set(value) == _RECEIPT_KEYS else None


def _headings(parsed, kind: str) -> dict[str, str] | None:
    body = parsed.body
    names = (
        ("Scope", "Contracts", "Acceptance Criteria")
        if kind == "spec"
        else ("Scope", "Global Constraints", "Work Units")
    )
    result = {}
    for name in names:
        if len(re.findall(rf"(?m)^## {re.escape(name)}\s*$", body)) != 1:
            return None
        result[name] = (_section(body, name) or "").strip()
    return result


def _baseline_valid(
    root: Path,
    task: Path,
    proof_revision: str,
    baseline: str,
    revision: str | None,
) -> bool:
    """Re-evaluate old proof at the baseline without a recursive rebase route."""
    try:
        from .prospective_authority import authority_changed_since_task
        from .task_effective import _task_input_changed_since_proof
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from prospective_authority import authority_changed_since_task
        from task_effective import _task_input_changed_since_proof

    relative = task.relative_to(root).as_posix()
    before = _historical(root, baseline, relative)
    now = _source(root, relative, revision)
    parsed = _document(before, relative)
    if before is None or before != now or parsed is None:
        return False
    state = effective_task(
        before.decode("utf-8"),
        generation="6.0.0",
        root=root,
        path=task,
        revision=baseline,
    )
    if not state.valid or not state.complete or state.state != "completed":
        return False
    if _task_input_changed_since_proof(
        root, task, before.decode("utf-8"), baseline, "6.0.0"
    ):
        return False
    return not any(
        authority_changed_since_task(
            root,
            task.parent.parent / f"{name}.md",
            task,
            proof_revision,
            baseline,
            allow_rebase=False,
        )
        for name in ("spec", "plan")
    )


def _retained_completed_tasks(
    root: Path, packages: set[Path], baseline: str, revision: str | None
) -> bool:
    """A rebase cannot rewrite any completed Task that the baseline already issued."""
    try:
        from .document_path_binding import _package_structure
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from document_path_binding import _package_structure

    for package in packages:
        paths, issues = _package_structure(root, package, baseline)
        if issues:
            return False
        for path in paths:
            relative = path.relative_to(root).as_posix()
            former = _historical(root, baseline, relative)
            parsed = _document(former, relative)
            if former is None or parsed is None:
                return False
            state = effective_task(
                former.decode("utf-8"),
                generation="6.0.0",
                root=root,
                path=path,
                revision=baseline,
            )
            if not state.valid:
                return False
            if state.state == "completed" and former != _source(
                root, relative, revision
            ):
                return False
    return True


def _owner_inputs_same(root: Path, former, current, revision: str | None) -> bool:
    """Keep first completion's contract inputs while allowing later evidence rows."""
    try:
        from .task_proof import _criterion_meaning, same_retained_commit_evidence
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from task_proof import _criterion_meaning, same_retained_commit_evidence

    if _criterion_meaning(former.body, bind_identity=True) != _criterion_meaning(
        current.body, bind_identity=True
    ):
        return False
    for heading in ("Objective", "Authorization and Inputs"):
        if (_section(former.body, heading) or "").strip() != (
            _section(current.body, heading) or ""
        ).strip():
            return False
    old_body = _visible_markdown(former.body)
    new_body = _visible_markdown(current.body)
    columns = ("Acceptance", "Checks")
    old_mapping, old_valid = _rows(_section(old_body, "Acceptance Evidence"), columns)
    new_mapping, new_valid = _rows(_section(new_body, "Acceptance Evidence"), columns)
    if not old_valid or not new_valid or old_mapping != new_mapping:
        return False
    columns = ("Check", "Command or review", "Result", "Evidence")
    old_rows, old_valid = _rows(_section(old_body, "Verification Evidence"), columns)
    new_rows, new_valid = _rows(_section(new_body, "Verification Evidence"), columns)
    if not old_valid or not new_valid:
        return False
    current_rows = iter(new_rows)
    return all(
        any(
            old[:3] == now[:3]
            and same_retained_commit_evidence(root, old[3], now[3], revision)
            for now in current_rows
        )
        for old in old_rows
    )


def _completed_owner_inputs_retained(
    root: Path, relative: str, owner_id: str, current, revision: str | None
) -> bool:
    """Use sanitized retained history, including the first completed owner proof."""
    history = _git(
        root,
        "rev-list",
        "--reverse",
        "--max-count=513",
        revision or "HEAD",
        "--",
        relative,
    )
    if history is None:
        return False
    commits = history.splitlines()
    if len(commits) > 512 or any(
        _OID.fullmatch(oid.decode("ascii")) is None for oid in commits
    ):
        return False
    plan_id = owner_id.rsplit("-TSK-", 1)[0] + "-PLAN-0001"
    first_completed = None
    for oid in commits:
        source = _historical(root, oid.decode("ascii"), relative)
        parsed = _document(source, relative)
        if parsed is None:
            return False
        fields = {key: value.value for key, value in parsed.fields.items()}
        if (
            fields.get("type") != "sdlc/task"
            or fields.get("artifact_id") != owner_id
            or _json(fields.get("parent_ids", "")) != [plan_id]
            or fields.get("status")
            not in {"draft", "ready", "in-progress", "blocked", "completed"}
        ):
            return False
        if fields["status"] == "completed":
            if first_completed is None:
                proof = effective_task(
                    source.decode("utf-8"),
                    generation="6.0.0",
                    root=root,
                    path=root / relative,
                    revision=oid.decode("ascii"),
                )
                if not proof.valid or not proof.complete:
                    return False
                first_completed = parsed
            elif not _owner_inputs_same(root, first_completed, parsed, revision):
                return False
    return first_completed is None or _owner_inputs_same(
        root, first_completed, current, revision
    )


def reviewed_authority_rebase(
    root: Path,
    authority: Path,
    task: Path,
    proof_revision: str,
    revision: str | None = None,
) -> bool:
    """Accept only a current, independently reviewed exact parent candidate."""
    try:
        if unsafe_git_context(root) is not None:
            return False
        return _reviewed_authority_rebase(
            root, authority, task, proof_revision, revision
        )
    except (OSError, UnicodeError, ValueError, KeyError, TypeError):
        return False


def _reviewed_authority_rebase(
    root: Path,
    authority: Path,
    task: Path,
    proof_revision: str,
    revision: str | None,
) -> bool:
    if _OID.fullmatch(proof_revision) is None:
        return False
    root = root.resolve()
    if not task.is_relative_to(root) or not authority.is_relative_to(root):
        return False
    package = authority.parent
    if task.parent.parent != package or authority.name not in {"spec.md", "plan.md"}:
        return False
    authority_relative = authority.relative_to(root).as_posix()
    if _source(root, authority_relative, revision) is None:
        return False
    current_spec = _document(
        _source(root, (package / "spec.md").relative_to(root).as_posix(), revision),
        "spec.md",
    )
    current_plan = _document(
        _source(root, (package / "plan.md").relative_to(root).as_posix(), revision),
        "plan.md",
    )
    spec_id = f"SPEC-{package.name[:4]}"
    plan_id = f"{spec_id}-PLAN-0001"
    if not _identity(current_spec, "spec", spec_id) or not _identity(
        current_plan, "plan", plan_id, spec_id
    ):
        return False
    marker = current_spec if authority.name == "spec.md" else current_plan
    rows, valid = _rows(
        _section(_visible_markdown(marker.body), "Authority Rebase"),
        ("Task", "Receipt"),
    )
    if not valid or len(rows) != 1 or _TASK.fullmatch(rows[0][0]) is None:
        return False
    owner_id = rows[0][0]
    owner_link = re.fullmatch(
        r"\[[^\]\n]+\]\(([^)#]+)#authorization-and-inputs\)", rows[0][1]
    )
    if owner_link is None:
        return False
    owner_relative = os.path.normpath(
        os.path.join(str(Path(authority_relative).parent), owner_link.group(1))
    )
    if _regular(root, owner_relative) is None and revision is None:
        return False
    if (
        not owner_relative.startswith("docs/03.specs/")
        or "/tasks/" not in owner_relative
    ):
        return False
    owner_package = (root / owner_relative).parent.parent
    owner_spec_id = f"SPEC-{owner_package.name[:4]}"
    owner_plan_id = f"{owner_spec_id}-PLAN-0001"
    if owner_id != f"{owner_spec_id}-TSK-{Path(owner_relative).name[4:8]}":
        return False
    owner_text = _source(root, owner_relative, revision)
    owner = _document(owner_text, owner_relative)
    if not _identity(owner, "task", owner_id, owner_plan_id):
        return False
    if (
        owner.fields.get("initial_authorization") is None
        or owner.fields["initial_authorization"].value != owner_id
    ):
        return False
    owner_state = effective_task(
        owner_text.decode("utf-8"),
        generation="6.0.0",
        root=root,
        path=root / owner_relative,
        revision=revision,
    )
    if not owner_state.valid or (
        owner.fields["status"].value == "completed" and not owner_state.complete
    ):
        return False
    if owner.fields[
        "status"
    ].value == "completed" and not _completed_owner_inputs_retained(
        root, owner_relative, owner_id, owner, revision
    ):
        return False
    owner_spec = _document(
        _source(
            root, (owner_package / "spec.md").relative_to(root).as_posix(), revision
        ),
        "owner spec",
    )
    owner_plan = _document(
        _source(
            root, (owner_package / "plan.md").relative_to(root).as_posix(), revision
        ),
        "owner plan",
    )
    if not _identity(owner_spec, "spec", owner_spec_id) or not _identity(
        owner_plan, "plan", owner_plan_id, owner_spec_id
    ):
        return False
    try:
        from .spec_plan_authority import select_contract_generation
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from spec_plan_authority import select_contract_generation

    if (
        select_contract_generation(root, package, revision) != "6.0.0"
        or select_contract_generation(root, owner_package, revision) != "6.0.0"
    ):
        return False
    receipt = _receipt(owner)
    if receipt is None:
        return False
    baseline = receipt["baseline_revision"]
    if not isinstance(baseline, str) or _OID.fullmatch(baseline) is None:
        return False
    shallow = _git(root, "rev-parse", "--is-shallow-repository")
    horizon = _git(root, "rev-parse", "--verify", f"{revision or 'HEAD'}^{{commit}}")
    if (
        shallow != b"false\n"
        or horizon is None
        or _git(root, "merge-base", "--is-ancestor", baseline, horizon.strip().decode())
        is None
    ):
        return False
    if _git(root, "cat-file", "-t", baseline) != b"commit\n":
        return False
    if (
        _git(root, "merge-base", "--is-ancestor", proof_revision, baseline) is None
        or _git(
            root,
            "rev-list",
            "--objects",
            "--missing=error",
            "--quiet",
            horizon.strip().decode(),
        )
        is None
    ):
        return False
    targets = receipt["targets"]
    scope = receipt["scope"]
    if not isinstance(targets, list) or not targets or not isinstance(scope, dict):
        return False
    target_paths = []
    for target in targets:
        if not isinstance(target, dict) or set(target) != _TARGET_KEYS:
            return False
        path = target["path"]
        if (
            not isinstance(path, str)
            or not _canonical_path(path)
            or Path(path).name not in {"spec.md", "plan.md"}
        ):
            return False
        if path in target_paths:
            return False
        target_paths.append(path)
        if any(
            not isinstance(target[key], str) or _DIGEST.fullmatch(target[key]) is None
            for key in ("baseline_sha256", "candidate_sha256")
        ):
            return False
    sealed_revision = revision
    if any(
        (source := _source(root, target["path"], revision)) is None
        or hashlib.sha256(source).hexdigest() != target["candidate_sha256"]
        for target in targets
    ):
        try:
            from . import authority_rebase_history as rebase_history
        except ImportError:  # pragma: no cover - direct scripts/lib import mode
            import authority_rebase_history as rebase_history
        sealed_revision = rebase_history.sealed_revision(
            root,
            baseline,
            horizon.strip().decode(),
            targets,
            owner_relative,
            owner,
            receipt,
        )
        if sealed_revision is None:
            return False
    target_bytes = {}
    for target in targets:
        path = target["path"]
        candidate = _source(root, path, sealed_revision)
        current = _source(root, path, revision)
        former = _historical(root, baseline, path)
        if candidate is None or current is None or former is None:
            return False
        if (
            hashlib.sha256(former).hexdigest() != target["baseline_sha256"]
            or hashlib.sha256(candidate).hexdigest() != target["candidate_sha256"]
        ):
            return False
        target_bytes[path] = candidate
        target_package = (root / path).parent
        expected_id = f"SPEC-{target_package.name[:4]}" + (
            "-PLAN-0001" if Path(path).name == "plan.md" else ""
        )
        kind = "plan" if Path(path).name == "plan.md" else "spec"
        now = _document(candidate, path)
        old = _document(former, path)
        if (
            target["artifact_id"] != expected_id
            or not _identity(now, kind, expected_id, f"SPEC-{target_package.name[:4]}")
            or not _identity(old, kind, expected_id, f"SPEC-{target_package.name[:4]}")
        ):
            return False
        if "## Authority Rebase" in _visible_markdown(old.body):
            return False
        current_document = _document(current, path)
        if (
            current_document is None
            or not _marker(now, path, owner_relative, owner_id)
            or not _marker(current_document, path, owner_relative, owner_id)
        ):
            return False
        old_sections, new_sections = _headings(old, kind), _headings(now, kind)
        if old_sections is None or new_sections is None:
            return False
        protected = (
            {"Scope", "Contracts", "Acceptance Criteria"}
            if kind == "spec"
            else {"Scope", "Global Constraints", "Work Units"}
        )
        changes = [
            name for name in protected if old_sections[name] != new_sections[name]
        ]
        allowed = {"Scope"} if kind == "spec" else {"Scope", "Global Constraints"}
        declared = scope.get(path)
        if (
            not isinstance(declared, list)
            or len(declared) != len(set(map(str, declared)))
            or set(declared) != set(changes)
            or not set(declared).issubset(allowed)
        ):
            return False
    if authority_relative not in target_paths or set(scope) != set(target_paths):
        return False
    packages = {(root / path).parent for path in target_paths}
    if set(target_paths) != {
        str(path.relative_to(root).as_posix())
        for package_path in packages
        for path in (package_path / "spec.md", package_path / "plan.md")
    }:
        return False
    if owner_package not in packages:
        return False
    if sealed_revision != revision:
        try:
            from .prospective_authority import _approved_prospective_extension
        except ImportError:  # pragma: no cover - direct scripts/lib import mode
            from prospective_authority import _approved_prospective_extension
        for package_path in packages:
            pair = (package_path / "spec.md", package_path / "plan.md")
            if all(
                _source(root, path.relative_to(root).as_posix(), revision)
                == target_bytes[path.relative_to(root).as_posix()]
                for path in pair
            ):
                continue
            representative = (
                task if task.parent.parent == package_path else root / owner_relative
            )
            if representative.parent.parent != package_path:
                representative = rebase_history.retained_task_context(
                    root, package_path, sealed_revision, revision
                )
            if representative is None or not (
                _approved_prospective_extension(
                    root, representative, sealed_revision, revision
                )
            ):
                return False
    for package_path in packages:
        if select_contract_generation(root, package_path, baseline) != "6.0.0":
            return False
    if not _retained_completed_tasks(
        root, packages, baseline, revision
    ) or not _baseline_valid(root, task, proof_revision, baseline, revision):
        return False
    acceptance = receipt["acceptance"]
    auth_check = receipt["authorization_check"]
    review_check = receipt["independent_review_check"]
    if (
        not all(
            isinstance(value, str) and value.strip()
            for value in (acceptance, auth_check, review_check)
        )
        or auth_check == review_check
    ):
        return False
    body = _visible_markdown(owner.body)
    criteria, criteria_ok = _rows(
        _section(body, "Acceptance Criteria"), ("ID", "Criterion", "Acceptance")
    )
    mapping, mapping_ok = _rows(
        _section(body, "Acceptance Evidence"), ("Acceptance", "Checks")
    )
    evidence, evidence_ok = _rows(
        _section(body, "Verification Evidence"),
        ("Check", "Command or review", "Result", "Evidence"),
    )
    if (
        not criteria_ok
        or not mapping_ok
        or not evidence_ok
        or sum(row[0] == acceptance for row in criteria) != 1
    ):
        return False
    bound = [row for row in mapping if row[0] == acceptance]
    if len(bound) != 1 or not {auth_check, review_check}.issubset(
        set(_checks(bound[0][1]))
    ):
        return False
    canonical = json.dumps(
        receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    material = _SEAL_DOMAIN + canonical + b"\0"
    for path in sorted(target_paths):
        material += path.encode("utf-8") + b"\0" + target_bytes[path] + b"\0"
    seal = hashlib.sha256(material).hexdigest()
    observers = []
    for name in (auth_check, review_check):
        matches = [row for row in evidence if row[0] == name]
        if len(matches) != 1 or matches[0][2] != "PASS":
            return False
        note = _json(matches[0][3])
        if (
            not isinstance(note, dict)
            or set(note) != {"subject_sha256", "actor"}
            or note["subject_sha256"] != seal
            or not isinstance(note["actor"], str)
            or not note["actor"].strip()
        ):
            return False
        observers.append(note["actor"].strip())
    return observers[0] != observers[1]


__all__ = ("reviewed_authority_rebase",)
