"""Generation-aware proof fingerprints for Task and parent acceptance."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

try:
    from .document_projection import _visible_markdown, without_acceptance_labels
    from .frontmatter_parsing import parse_frontmatter
    from .task_evidence import _rows, _section
except ImportError:
    from document_projection import _visible_markdown, without_acceptance_labels
    from frontmatter_parsing import parse_frontmatter
    from task_evidence import _rows, _section


_COMMIT_LINK = re.compile(
    r"\[[^\[\]\n]+\]\((https://github\.com/"
    r"([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/commit/([0-9a-f]{40}))\)"
)
_GITHUB_COMPONENT = re.compile(r"[A-Za-z0-9_.-]+\Z")
_SCP_ORIGIN = re.compile(r"git@github\.com:([^/]+)/([^/]+)\Z")


def _git_read(root: Path, *arguments: str) -> subprocess.CompletedProcess[bytes] | None:
    """Make a bounded, read-only Git query without exposing remote settings."""

    try:
        return subprocess.run(
            ["git", "--no-optional-locks", *arguments],
            cwd=root,
            capture_output=True,
            check=False,
            env={
                key: value
                for key, value in os.environ.items()
                if not key.startswith("GIT_")
            },
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def _origin_github_repository(root: Path) -> tuple[str, str] | None:
    result = _git_read(root, "config", "--local", "--get", "remote.origin.url")
    if result is None or result.returncode:
        return None
    try:
        origin = result.stdout.decode("utf-8").strip()
    except UnicodeError:
        return None
    scp = _SCP_ORIGIN.fullmatch(origin)
    if scp is not None:
        owner, repository = scp.groups()
    else:
        try:
            parsed = urlsplit(origin)
        except ValueError:
            return None
        if parsed.scheme == "https":
            if parsed.netloc != "github.com" or parsed.query or parsed.fragment:
                return None
        elif parsed.scheme == "ssh":
            if parsed.netloc != "git@github.com" or parsed.query or parsed.fragment:
                return None
        else:
            return None
        components = parsed.path.removeprefix("/").split("/")
        if len(components) != 2:
            return None
        owner, repository = components
    repository = repository.removesuffix(".git")
    if not re.fullmatch(r"[A-Za-z0-9-]+", owner):
        return None
    if not _GITHUB_COMPONENT.fullmatch(repository) or repository in {".", ".."}:
        return None
    return owner, repository


def _retained_regular_commit(root: Path, oid: str, revision: str | None) -> bool:
    shallow = _git_read(root, "rev-parse", "--is-shallow-repository")
    if shallow is None or shallow.returncode or shallow.stdout.strip() != b"false":
        return False
    horizon = _git_read(
        root,
        "rev-parse",
        "--verify",
        "--end-of-options",
        f"{revision or 'HEAD'}^{{commit}}",
    )
    if horizon is None or horizon.returncode:
        return False
    horizon_oid = horizon.stdout.strip()
    if re.fullmatch(rb"[0-9a-f]{40}", horizon_oid) is None:
        return False
    retained_horizon = horizon_oid.decode("ascii")
    kind = _git_read(root, "cat-file", "-t", oid)
    if kind is None or kind.returncode or kind.stdout.strip() != b"commit":
        return False
    ancestry = _git_read(root, "merge-base", "--is-ancestor", oid, retained_horizon)
    if ancestry is None or ancestry.returncode:
        return False
    objects = _git_read(
        root, "rev-list", "--objects", "--missing=print", retained_horizon
    )
    return bool(
        objects is not None
        and objects.returncode == 0
        and not any(line.startswith(b"?") for line in objects.stdout.splitlines())
    )


def same_retained_commit_evidence(
    root: Path, prior: str, current: str, revision: str | None = None
) -> bool:
    """Accept only a canonical link replacing the same retained bare commit OID."""

    if prior == current:
        return True
    repository = _origin_github_repository(root)
    if repository is None:
        return False
    for bare, linked in ((prior, current), (current, prior)):
        matches = list(_COMMIT_LINK.finditer(linked))
        if len(matches) != 1:
            continue
        match = matches[0]
        url, owner, name, oid = match.groups()
        if (owner, name) != repository:
            continue
        if url != f"https://github.com/{owner}/{name}/commit/{oid}":
            continue
        if bare != linked[: match.start()] + oid + linked[match.end() :]:
            continue
        end = match.start() + len(oid)
        if (
            match.start() > 0 and re.match(r"[A-Za-z0-9_]", bare[match.start() - 1])
        ) or (end < len(bare) and re.match(r"[A-Za-z0-9_]", bare[end])):
            continue
        if _retained_regular_commit(root, oid, revision):
            return True
    return False


def _generation_for_task(
    root: Path, path: Path, revision: str | None = None
) -> str | None:
    try:
        from .spec_plan_authority import select_contract_generation
    except ImportError:
        from spec_plan_authority import select_contract_generation
    try:
        return select_contract_generation(root, path, revision)
    except ValueError:
        return None


def matching_accepted_criterion(
    body: str, source_criterion: tuple[str, str] | None
) -> bool:
    """Require a foreign proof to cover the same accepted criterion identity."""
    if source_criterion is None:
        return False
    rows, valid = _rows(
        _section(body, "Acceptance Criteria"),
        ("ID", "Criterion", "Acceptance"),
    )
    return valid and any(
        len(row) == 3 and tuple(row[:2]) == source_criterion and row[2] == "accepted"
        for row in rows
    )


def retained_later_resolution(
    root: Path,
    failed_task: Path,
    passing_task: Path,
    failed_row: tuple[str, ...],
    passing_row: tuple[str, ...],
    revision: str | None,
) -> bool:
    """Require a same-command PASS introduced after the retained FAIL."""
    if failed_row[1] != passing_row[1]:
        return False
    try:
        from .task_evidence import _retained_check_commit
    except ImportError:
        from task_evidence import _retained_check_commit
    horizon = revision or "HEAD"
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if shallow.returncode or shallow.stdout.strip() != "false":
        return False
    failed = _retained_check_commit(
        root, failed_task, failed_row[0], "FAIL", failed_row, horizon
    )
    passed = _retained_check_commit(
        root, passing_task, passing_row[0], "PASS", passing_row, horizon
    )
    if not failed or not passed or failed == passed:
        return False
    order = subprocess.run(
        ["git", "merge-base", "--is-ancestor", failed, passed],
        cwd=root,
        capture_output=True,
        check=False,
    )
    return order.returncode == 0


def _approval_input_changed(root: Path, path: Path, text: str) -> bool:
    """Completed evidence predating an edited AC cannot authorize the new input."""

    relative = path.relative_to(root).as_posix()
    previous = subprocess.run(
        ["git", "show", f"HEAD:{relative}"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if previous.returncode:
        return False  # A new package has no prior acceptance to reuse.
    old, errors = parse_frontmatter(previous.stdout, path=relative)
    current, current_errors = parse_frontmatter(text, path=relative)
    if old is None or current is None or errors or current_errors:
        return True
    if path.parent.name == "tasks":
        bind_identity = _generation_for_task(root, path) == "6.0.0"
        return _criterion_meaning(
            old.body, bind_identity=bind_identity
        ) != _criterion_meaning(current.body, bind_identity=bind_identity)
    if path.name == "plan.md":
        return _work_units_changed(old.body, current.body)
    heading = "Acceptance Criteria" if path.name != "plan.md" else "Work Units"
    normalize = lambda body: without_acceptance_labels(
        _section(_visible_markdown(body), heading) or ""
    ).strip()
    return normalize(old.body) != normalize(current.body)


def _criterion_meaning(body: str, *, bind_identity: bool = False) -> tuple[str, ...]:
    section = _section(_visible_markdown(body), "Acceptance Criteria") or ""
    rows, valid = _rows(section, ("ID", "Criterion", "Acceptance"))
    if valid:
        return tuple(
            f"{row[0]}\x00{row[1]}" if bind_identity else row[1] for row in rows
        )
    return tuple(
        without_acceptance_labels(re.sub(r"^\s*[-*]\s+\[[ xX]\]\s+", "", line)).strip()
        for line in section.splitlines()
        if re.match(r"^\s*[-*]\s+\[[ xX]\]\s+", line)
    )


def _work_units_changed(old_body: str, new_body: str) -> bool:
    """An added Work Unit has its own Task; retained rows cannot silently change."""

    heading = "Work Units"
    old_section = _section(_visible_markdown(old_body), heading) or ""
    new_section = _section(_visible_markdown(new_body), heading) or ""
    columns = ("Work Unit", "Criteria", "Work", "Dependencies", "Task", "Verification")
    old_rows, old_valid = _rows(old_section, columns)
    new_rows, new_valid = _rows(new_section, columns)
    if old_valid and new_valid:
        return not set(map(tuple, old_rows)).issubset(set(map(tuple, new_rows)))
    legacy_rows, legacy_valid = _rows(
        old_section, ("Work unit", "Ordered change", "Inputs", "Acceptance evidence")
    )
    if legacy_valid and new_valid:
        retained = {
            (row[3], row[0], f"{row[1].rstrip('. ')}. Inputs: {row[2].rstrip('. ')}.")
            for row in legacy_rows
        }
        projected = {(row[1], row[4], row[2]) for row in new_rows}
        return not retained.issubset(projected)
    return (
        without_acceptance_labels(old_section).strip()
        != without_acceptance_labels(new_section).strip()
    )
