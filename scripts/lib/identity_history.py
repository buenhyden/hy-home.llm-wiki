"""Read issued artifact identity from Git history and validate its high-water mark."""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

try:
    from .document_contract_types import *
    from .document_contract_types import _DuplicateJsonKey
    from .registry_parsing import _unique_object
    from .document_diagnostics import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *
    from document_contract_types import _DuplicateJsonKey
    from registry_parsing import _unique_object
    from document_diagnostics import *


_HISTORICAL_ARTIFACT_LINE = re.compile(
    r'^[+-]artifact_id:\s*"?(?P<prefix>[A-Z]+)-(?P<number>[0-9]{4})"?\s*$'
)

_REGISTRY_HISTORY_PATH = "docs/99.templates/registry.json"
_MANIFEST_PATH = ".project-template.json"


def _git_read(root: Path, *arguments: str) -> subprocess.CompletedProcess[str] | None:
    """Run one bounded, read-only Git query and return None on any failure."""

    try:
        result = subprocess.run(
            ["git", *arguments],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return None
    return result if result.returncode == 0 else None


def _historical_registry_high_water(
    root: Path, owner_prefixes: set[str]
) -> dict[str, int] | None:
    """Recover prefix maxima from unique Registry blobs on complete history."""

    commits = _git_read(
        root,
        "log",
        "--all",
        "--full-history",
        "--format=%H",
        "--",
        _REGISTRY_HISTORY_PATH,
    )
    if commits is None or not commits.stdout.split():
        return None

    maxima: dict[str, int] = {}
    seen_blobs: set[str] = set()
    for commit in commits.stdout.split():
        tree_entry = _git_read(
            root,
            "ls-tree",
            "-z",
            commit,
            "--",
            _REGISTRY_HISTORY_PATH,
        )
        if tree_entry is None:
            return None
        if not tree_entry.stdout:
            continue
        records = tree_entry.stdout.removesuffix("\0").split("\0")
        if len(records) != 1:
            return None
        metadata, separator, path = records[0].partition("\t")
        parts = metadata.split()
        if (
            separator != "\t"
            or path != _REGISTRY_HISTORY_PATH
            or len(parts) != 3
            or parts[0] not in {"100644", "100755"}
            or parts[1] != "blob"
            or not parts[2]
        ):
            return None
        object_id = parts[2]
        if not object_id or object_id in seen_blobs:
            continue
        seen_blobs.add(object_id)
        contents = _git_read(root, "cat-file", "blob", object_id)
        if contents is None:
            return None
        try:
            payload = json.loads(contents.stdout, object_pairs_hook=_unique_object)
        except (_DuplicateJsonKey, json.JSONDecodeError, TypeError):
            return None
        if not isinstance(payload, dict):
            return None
        if "identity_controls" not in payload:
            continue
        controls = payload["identity_controls"]
        if not isinstance(controls, dict):
            return None
        if "issued_high_water" not in controls:
            continue
        raw_high_water = controls["issued_high_water"]
        if not isinstance(raw_high_water, dict) or not all(
            isinstance(prefix, str)
            and isinstance(number, int)
            and not isinstance(number, bool)
            and number > 0
            for prefix, number in raw_high_water.items()
        ):
            return None
        for prefix, number in raw_high_water.items():
            maxima[prefix] = max(maxima.get(prefix, 0), number)

    if not owner_prefixes.issubset(maxima):
        return None
    return maxima


def _identity_history_diagnostic(
    registry: DocumentRegistry,
    code: str,
    *,
    path: str,
    actual: object | None,
    expected: object | None,
    message: str,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        path=path,
        profile=None,
        actual=actual,
        expected=expected,
        contract=registry.human_contract,
        template=None,
        fixable=False,
        message=message,
    )


def _uncommitted_derivation(history_root: Path) -> bool:
    """Report a bootstrap not yet committed: a template HEAD, a derived tree."""

    committed = _git_read(history_root, "show", f"HEAD:{_MANIFEST_PATH}")
    if committed is None:
        return False
    try:
        head_mode = json.loads(committed.stdout).get("workspace_mode")
        working = json.loads(
            (history_root / _MANIFEST_PATH).read_text(encoding="utf-8")
        )
    except (OSError, ValueError, AttributeError):
        return False
    return head_mode == "template" and working.get("workspace_mode") == "derived"


def _issued_identity_history(
    root: Path,
    owner_prefixes: set[str],
) -> tuple[set[tuple[str, int]], dict[str, int]] | None:
    """Read owner IDs and the last committed high-water from reachable history."""

    inside = _git_read(root, "rev-parse", "--is-inside-work-tree")
    shallow = _git_read(root, "rev-parse", "--is-shallow-repository")
    head = _git_read(root, "rev-parse", "--verify", "HEAD")
    top_level = _git_read(root, "rev-parse", "--show-toplevel")
    if (
        inside is None
        or inside.stdout.strip() != "true"
        or shallow is None
        or shallow.stdout.strip() != "false"
        or head is None
        or top_level is None
        or not top_level.stdout.strip()
    ):
        return None
    history_root = Path(top_level.stdout.strip())
    if _uncommitted_derivation(history_root):
        # The template's issued numbers are not the new project's: its
        # numbering starts at the intake the bootstrap writes.
        return set(), {}

    head_tree = _git_read(
        history_root, "ls-tree", "-z", "HEAD", "--", _REGISTRY_HISTORY_PATH
    )
    if head_tree is None:
        return None
    previous_registry = None
    if head_tree.stdout:
        previous_registry = _git_read(
            history_root, "show", f"HEAD:{_REGISTRY_HISTORY_PATH}"
        )
        if previous_registry is None:
            return None
    else:
        head_path_history = _git_read(
            history_root,
            "log",
            "--full-history",
            "--format=%H",
            "HEAD",
            "--",
            _REGISTRY_HISTORY_PATH,
        )
        if head_path_history is None or head_path_history.stdout.split():
            return None
    history = _git_read(
        history_root,
        "log",
        "--all",
        "--format=",
        "--no-ext-diff",
        "--unified=0",
        "-G",
        r'^artifact_id:[[:space:]]*"?[A-Z]+-[0-9]{4}',
        "--",
        "docs",
    )
    if history is None:
        return None

    historical: set[tuple[str, int]] = set()
    for line in history.stdout.splitlines():
        match = _HISTORICAL_ARTIFACT_LINE.fullmatch(line)
        if match is not None and match.group("prefix") in owner_prefixes:
            historical.add((match.group("prefix"), int(match.group("number"))))

    if previous_registry is None:
        previous = _historical_registry_high_water(history_root, owner_prefixes)
        return (historical, previous) if previous is not None else None

    try:
        payload = json.loads(previous_registry.stdout, object_pairs_hook=_unique_object)
    except (_DuplicateJsonKey, json.JSONDecodeError, TypeError):
        return None
    previous_controls = payload.get("identity_controls")
    if not isinstance(previous_controls, dict):
        return None
    if "issued_high_water" not in previous_controls:
        previous = {}
        for prefix, number in historical:
            previous[prefix] = max(previous.get(prefix, 0), number)
        return historical, previous
    raw_previous = previous_controls["issued_high_water"]
    if not isinstance(raw_previous, dict) or not all(
        isinstance(prefix, str)
        and isinstance(number, int)
        and not isinstance(number, bool)
        and number > 0
        for prefix, number in raw_previous.items()
    ):
        return None
    return historical, dict(raw_previous)


def validate_issued_identity_history(
    registry: DocumentRegistry,
    documents: tuple[ParsedDocument, ...],
    *,
    root: Path,
) -> tuple[Diagnostic, ...]:
    """Reject owner-ID gap reuse and non-atomic high-water allocation."""

    identity = registry.identity_controls
    if identity is None:
        return ()
    owner_prefixes = {
        prefix
        for profile in registry.profiles
        for key, prefix in profile.stable_identity.prefixes.items()
        if key == identity.declaration_key
        and identity.declaration_key not in profile.stable_identity.identity_forms
    }
    snapshot = _issued_identity_history(root, owner_prefixes)
    if snapshot is None:
        return (
            _identity_history_diagnostic(
                registry,
                "DOC_IDENTITY_HISTORY_UNAVAILABLE",
                path=".git",
                actual="unavailable",
                expected="complete reachable Git history",
                message=(
                    "Issued identity history is unavailable; no unused gap can be inferred."
                ),
            ),
        )

    historical, previous = snapshot
    owner_parser = getattr(_document_identity_module(), "owner_artifact_identity")
    candidates: dict[str, dict[int, list[ParsedDocument]]] = {}
    for document in documents:
        value = document.fields.get(identity.declaration_key)
        owner = owner_parser(value)
        if owner is None:
            continue
        prefix, number = owner
        if prefix not in identity.issued_high_water:
            continue
        candidates.setdefault(prefix, {}).setdefault(number, []).append(document)

    diagnostics: list[Diagnostic] = []
    registry_path = "docs/99.templates/registry.json"
    prefixes = set(previous) | set(identity.issued_high_water) | set(candidates)
    for prefix in sorted(prefixes):
        baseline = previous.get(prefix, 0)
        current = identity.issued_high_water.get(prefix, 0)
        historical_maximum = max(
            (number for owner_prefix, number in historical if owner_prefix == prefix),
            default=0,
        )
        floor = max(baseline, historical_maximum)
        if current < floor:
            diagnostics.append(
                _identity_history_diagnostic(
                    registry,
                    "REG_INVALID_IDENTITY_HIGH_WATER",
                    path=registry_path,
                    actual={prefix: current},
                    expected={prefix: floor},
                    message="Issued identity high-water cannot decrease below history.",
                )
            )
            continue

        new_numbers = sorted(
            number
            for number in candidates.get(prefix, {})
            if (prefix, number) not in historical
        )
        reused = [number for number in new_numbers if number <= floor]
        for number in reused:
            for document in candidates[prefix][number]:
                diagnostics.append(
                    _repository_diagnostic(
                        registry,
                        document,
                        "DOC_IDENTITY_REUSED",
                        actual=f"{prefix}-{number:04d}",
                        expected=f"{prefix}-{floor + 1:04d} or later sequential issue",
                        message=(
                            "A new owner identity cannot reuse an unissued gap at or "
                            "below the effective allocation floor."
                        ),
                    )
                )

        forward = [number for number in new_numbers if number > floor]
        expected_forward = list(range(floor + 1, floor + 1 + len(forward)))
        expected_high_water = forward[-1] if forward else floor
        if forward != expected_forward or current != expected_high_water:
            diagnostics.append(
                _identity_history_diagnostic(
                    registry,
                    "REG_INVALID_IDENTITY_HIGH_WATER",
                    path=registry_path,
                    actual={prefix: current, "new": forward},
                    expected={prefix: expected_high_water, "new": expected_forward},
                    message=(
                        "New owner identities and high-water must advance atomically "
                        "without gaps."
                    ),
                )
            )

    return tuple(sorted(diagnostics, key=diagnostic_sort_key))


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)
