#!/usr/bin/env python3
"""Share one fixture repository and the seeds the transition check is run on.

Two test packages need the same three seeds: the behavior tests that hold the
contracts open, and the diagnostic emission cases that prove each code still
fires. Building the fixture twice and writing the seeds twice would let the
two drift, so both read this module.

Every seed is derived from the Registry rather than written against a fixed
pair of statuses. A later edit to a transition graph then changes what the
seeds do, instead of leaving them exercising a rule the Registry no longer
declares.
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import atexit
import json
import functools
from pathlib import Path
from datetime import date
from dataclasses import replace
import re
import shutil
import subprocess
import tempfile
from typing import Callable

from tests.template_contract.support.workspace_support import copy_workspace

from scripts.lib.document_lifecycle import (
    LifecycleDocument,
    validate_lifecycle_snapshot,
)  # noqa: E402
from scripts.lib.lifecycle_transitions import (  # noqa: E402
    changed_transition_diagnostics,
)
from scripts.validation import documents  # noqa: E402

SPEC_PROFILE = "sdlc:spec"
PLAN_PROFILE = "sdlc:plan"
TASK_PROFILE = "sdlc:task"

# The Stage 98 disposition a finished package is moved into.
ARCHIVE_DISPOSITION = "completed"

STATUS_LINE = re.compile(r'^status:\s*"([^"]+)"\s*$', re.MULTILINE)
TYPE_LINE = re.compile(r'^type:\s*"([^"]+)"\s*$', re.MULTILINE)


def rooted_transfer_codes(
    registry,
    criterion: str,
    *,
    target_criterion: str | None = None,
    target_spec: str = "0001",
    target_status: str = "completed",
    target_plan_status: str = "approved",
    invalidate_proof: bool = False,
    return_completion: bool = False,
    omit_target: bool = False,
    omit_receipt: bool = False,
    duplicate_target_package: bool = False,
) -> set[str] | tuple[set[str], bool, bool, str | None]:
    """Exercise real v4 direct parents and an explicit source Plan transfer."""

    target_criterion = target_criterion or criterion
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "docs/03.specs/0001-source"
        target = (
            source
            if target_spec == "0001"
            else root / f"docs/03.specs/{target_spec}-target"
        )
        for package, number in ((source, "0001"), (target, target_spec)):
            (package / "tasks").mkdir(parents=True, exist_ok=True)
            (package / "spec.md").write_text(
                f'---\ntype: "sdlc/spec"\nartifact_id: "SPEC-{number}"\nstatus: "approved"\n---\n'
            )
        target_id = f"SPEC-{target_spec}-TSK-0002"
        target_path = target / "tasks/tsk-0002-receiver.md"
        target_link = (
            "tasks/tsk-0002-receiver.md"
            if target == source
            else f"../{target.name}/tasks/tsk-0002-receiver.md"
        )
        source_plan = (
            f'---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0001-PLAN-0001"\n'
            'parent_ids: ["SPEC-0001"]\nstatus: "approved"\n---\n'
            f"## Scope\n{criterion} approved transfer to {target_id}.\n"
            "## Work Units\n| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            f"| WU-1 | {criterion} | Transfer | none | [{target_id}]({target_link}) | Receiver check |\n"
        )
        (source / "plan.md").write_text(source_plan)
        if target != source:
            (target / "plan.md").write_text(
                f'---\ntype: "sdlc/plan"\nartifact_id: "SPEC-{target_spec}-PLAN-0001"\n'
                f'parent_ids: ["SPEC-{target_spec}"]\nstatus: "{target_plan_status}"\n---\n'
                "## Work Units\n| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                f"| WU-1 | {target_criterion} | Receive | none | [TSK-0002](tasks/tsk-0002-receiver.md) | Receiver check |\n"
            )
        receipt = {
            "reason": "Approved transfer of the exact acceptance obligation.",
            "authorization_ref": "docs/03.specs/0001-source/plan.md",
            "criteria_disposition": f"{criterion} assigned to {target_id}.",
        }
        source_body = (
            f"## Acceptance Criteria\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
            f"| {criterion} | Preserve the outcome. | not-required |\n"
            f"## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n| {criterion} | Scope receipt |\n"
            "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n| Scope receipt | review | NOT_APPLICABLE | approved transfer |\n"
        )
        source_path = source / "tasks/tsk-0001-withdrawn.md"
        cancellation_line = (
            f"cancellation: {json.dumps(receipt)}\n" if not omit_receipt else ""
        )
        source_path.write_text(
            '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
            'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "cancelled"\n'
            f"{cancellation_line}---\n{source_body}"
        )
        decision = "accepted" if target_status == "completed" else "pending"
        result = "PASS" if target_status == "completed" else "NOT_RUN"
        target_body = (
            f"## Acceptance Criteria\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
            f"| {target_criterion} | Preserve the outcome. | {decision} |\n"
            f"## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n"
            f"| {target_criterion} | Receiver check |\n"
            "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n"
            f"| Receiver check | test | {result} | exact transferred input |\n"
            "| Independent review | reviewer | PASS | review of exact target |\n"
        )
        if not omit_target:
            target_path.write_text(
                f'---\ntype: "sdlc/task"\nartifact_id: "{target_id}"\n'
                f'parent_ids: ["SPEC-{target_spec}-PLAN-0001"]\n'
                f'status: "{target_status}"\n---\n{target_body}'
            )
        if duplicate_target_package:
            duplicate = root / f"docs/03.specs/{target_spec}-duplicate"
            duplicate.mkdir(parents=True)
            (duplicate / "spec.md").write_text(
                f'---\ntype: "sdlc/spec"\nartifact_id: "SPEC-{target_spec}"\nstatus: "approved"\n---\n'
            )
        registry_source = root / "docs/99.templates/registry.json"
        registry_source.parent.mkdir(parents=True)
        from tests.template_contract.support.legacy_registry import (
            generation_four_registry,
        )

        registry_source.write_text(
            generation_four_registry(Path(__file__).resolve().parents[3]),
            encoding="utf-8",
        )
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "commit",
                "-qm",
                "exact transfer source",
            ],
            cwd=root,
            check=True,
        )
        if invalidate_proof:
            changed = target_path.read_text(encoding="utf-8").replace(
                "Preserve the outcome.", "Changed acceptance meaning."
            )
            target_path.write_text(changed)
        source_document = LifecycleDocument(
            path=source_path.relative_to(root).as_posix(),
            profile_id=TASK_PROFILE,
            status="cancelled",
            owner="QA Inspector",
            last_updated=date(2026, 9, 28),
            related_paths=(),
            h2_sections=("Acceptance Criteria",),
            stable_identity="SPEC-0001-TSK-0001",
            conditional_values=(
                () if omit_receipt else (("cancellation", json.dumps(receipt)),)
            ),
            body=source_body,
        )
        target_document = replace(
            source_document,
            path=target_path.relative_to(root).as_posix(),
            status=target_status,
            stable_identity=target_id,
            conditional_values=(),
            body=target_body,
        )
        documents = (
            (source_document,) if omit_target else (source_document, target_document)
        )
        codes = {
            item.code
            for item in validate_lifecycle_snapshot(
                registry,
                documents,
                root=root,
                as_of=date(2026, 9, 28),
            )
        }
        if return_completion:
            from scripts.lib.task_effective import (
                approved_cancelled_scope,
                parent_summary,
            )

            return (
                codes,
                approved_cancelled_scope(
                    root, source, [source_path], require_completion=False
                ),
                approved_cancelled_scope(root, source, [source_path]),
                parent_summary(
                    root,
                    source,
                    current=("approved", "approved"),
                    promotion_valid=False,
                )[0],
            )
        return codes


def read_status(path: Path) -> str | None:
    match = STATUS_LINE.search(path.read_text(encoding="utf-8"))
    return None if match is None else match.group(1)


def replace_status(text: str, status: str) -> str:
    updated, count = STATUS_LINE.subn(f'status: "{status}"', text, count=1)
    if count != 1:
        raise AssertionError("the seeded document carries no status line")
    return updated


def replace_type(text: str, registry, profile_id: str) -> str:
    """Give a document the composite type that resolves it to `profile_id`."""

    selected = profile(registry, profile_id)
    updated, count = TYPE_LINE.subn(
        f'type: "{selected.document_type}/{selected.profile}"', text, count=1
    )
    if count != 1:
        raise AssertionError("the seeded document carries no type line")
    return updated


@functools.lru_cache(maxsize=1)
def fixture():
    """Build one committed fixture repository and load its Registry.

    The check reads a previous status from `HEAD`, so the fixture has to be a
    real repository with a real commit. `copy_workspace` already builds one.
    """

    directory = tempfile.TemporaryDirectory()
    atexit.register(directory.cleanup)
    root = Path(directory.name) / "workspace"
    copy_workspace(root)
    # These pre-P03 movement cases exercise the issued generation-four graph.
    # Rewrite only the synthetic fixture's root commit so its reachable HEAD
    # really declares that graph; a generation-six genesis with v4 statuses
    # would make the selector correctly reject the fixture itself.
    registry_path = root / "docs/99.templates/registry.json"
    from tests.template_contract.support.legacy_registry import generation_four_registry

    retained_four = generation_four_registry(
        _Path(__file__).resolve().parents[3]
    ).encode("utf-8")
    registry_path.write_bytes(retained_four)
    # The current workspace can contain identities issued after this retained
    # registry. Keep the synthetic history within its own high-water boundary.
    high_water = json.loads(retained_four)["identity_controls"]["issued_high_water"]
    for package in (root / "docs/03.specs").glob("[0-9][0-9][0-9][0-9]-*"):
        if package.is_dir() and int(package.name[:4]) > high_water["SPEC"]:
            shutil.rmtree(package)
    for decision in (root / "docs/02.architecture/decisions").glob(
        "[0-9][0-9][0-9][0-9]-*.md"
    ):
        if decision.is_file() and int(decision.name[:4]) > high_water["ADR"]:
            decision.unlink()
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(
        ["git", "commit", "--amend", "--no-edit", "-q"], cwd=root, check=True
    )
    registry, diagnostics = documents.load_registry(
        root / "docs/99.templates/registry.json", repo_root=root
    )
    if registry is None or diagnostics:
        raise AssertionError(diagnostics)
    _commit_fixture_packages(root, registry)
    return root, registry


# The fixture's own packages. Their numbers sort before any retained package,
# so every helper below selects them whatever Stage 03 or Stage 98 holds.
IN_FLIGHT_PACKAGE = "docs/03.specs/0000-seeded-in-flight"
COMPLETED_PACKAGE = "docs/03.specs/0001-seeded-completed"


def _commit_fixture_packages(root: Path, registry) -> None:
    """Give the fixture the two packages every seed needs, built from the Registry.

    Stage 03 is correctly empty most of the time: a finished package moves to
    Stage 98, and `completed` is terminal. Borrowing whichever package happened
    to be retained made these tests pass or fail on the state of unrelated
    work, and they did twice. Completing the package that adds this check
    removed the last Spec with an outgoing edge, and disposing every completed
    package left no Stage 03 Spec at all, so the target glob fell through to a
    legacy Archive body.

    The fixture therefore writes its own packages the way the diagnostic
    emission cases build their Spec: one Spec at the status no declared edge
    reaches, and one package whose every document is at the terminal status
    Stage 98 receives. Both are committed, so `HEAD` offers a movement and an
    archive move to seed.
    """

    initial = initial_statuses(registry, SPEC_PROFILE)
    if not initial:
        raise AssertionError("the Spec graph declares no initial status")
    for profile_id in (TASK_PROFILE,):
        selected = profile(registry, profile_id)
        if (
            ARCHIVE_DISPOSITION not in selected.allowed_statuses
            or selected.transitions.get(ARCHIVE_DISPOSITION)
        ):
            raise AssertionError(f"{profile_id} has no terminal {ARCHIVE_DISPOSITION}")
    documents = {
        f"{IN_FLIGHT_PACKAGE}/spec.md": (SPEC_PROFILE, initial[0], "SPEC-0000"),
        f"{COMPLETED_PACKAGE}/spec.md": (
            SPEC_PROFILE,
            "completed",
            "SPEC-0001",
        ),
        f"{COMPLETED_PACKAGE}/plan.md": (
            PLAN_PROFILE,
            "completed",
            "SPEC-0001-PLAN-0001",
        ),
        f"{COMPLETED_PACKAGE}/tasks/tsk-0001-seeded.md": (
            TASK_PROFILE,
            ARCHIVE_DISPOSITION,
            "SPEC-0001-TSK-0001",
        ),
    }
    for relative, (profile_id, status, identity) in documents.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            _package_document(registry, profile_id, status, identity),
            encoding="utf-8",
        )
    for arguments in (
        ["add", "--", IN_FLIGHT_PACKAGE, COMPLETED_PACKAGE],
        ["commit", "-q", "-m", "fixture: own in-flight and completed packages"],
    ):
        subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", *arguments],
            cwd=root,
            check=True,
        )


def _package_document(registry, profile_id: str, status: str, identity: str) -> str:
    """Build one package document from its profile's live contract."""

    selected = profile(registry, profile_id)
    values = {
        "title": f"Seeded {selected.profile}",
        "version": "1.0.0",
        "type": f"{selected.document_type}/{selected.profile}",
        "status": status,
        "owner": "Docs Governance",
        "updated": "2026-09-15",
        "layer": selected.layer,
        "artifact_id": identity,
        "parent_ids": (
            f'["{identity.split("-PLAN-")[0]}"]'
            if profile_id == PLAN_PROFILE
            else f'["{identity.split("-TSK-")[0]}-PLAN-0001"]'
        ),
    }
    keys = [
        key
        for key in registry.canonical_key_order
        if key in selected.required_keys
        or (profile_id == TASK_PROFILE and key == "status")
    ]
    frontmatter = [
        "---",
        *(
            f"{key}: {values[key]}"
            if key == "parent_ids"
            else f'{key}: "{values[key]}"'
            for key in keys
        ),
        "---",
    ]
    sections = [
        f"## {heading}\n\nSeeded fixture content."
        for heading in selected.required_sections
    ]
    if profile_id == TASK_PROFILE:
        sections = [
            f"## {heading}\n\n"
            + (
                {
                    "Acceptance Criteria": "| ID | Criterion | Acceptance |\n| --- | --- | --- |\n| AC-1 | Seeded completion. | accepted |",
                    "Acceptance Evidence": "| Acceptance | Checks |\n| --- | --- |\n| AC-1 | Seeded check |",
                    "Verification Evidence": "| Check | Command or review | Result | Evidence |\n| --- | --- | --- | --- |\n| Seeded check | Fixture check | PASS | exit 0; passed |\n| Independent review | Reviewer | PASS | approved |",
                }.get(heading, "Seeded fixture content.")
            )
            for heading in selected.required_sections
        ]
    return "\n".join([*frontmatter, "", f"# {values['title']}", "", *sections, ""])


def profile(registry, profile_id: str):
    return next(item for item in registry.profiles if item.id == profile_id)


def reached_statuses(registry, profile_id: str) -> list[str]:
    """Return every status some declared edge points to."""

    return sorted(
        {
            destination
            for destinations in profile(registry, profile_id).transitions.values()
            for destination in destinations
        }
    )


def initial_statuses(registry, profile_id: str) -> list[str]:
    """Return the statuses a new document may legitimately start at."""

    selected = profile(registry, profile_id)
    return sorted(
        set(selected.allowed_statuses) - set(reached_statuses(registry, profile_id))
    )


def movable_spec(registry, root: Path) -> tuple[Path, str]:
    """Return a committed Spec whose status still has an outgoing edge."""

    selected = profile(registry, SPEC_PROFILE)
    for target in selected.targets:
        for path in sorted(root.glob(target)):
            status = read_status(path)
            if status and selected.transitions.get(status):
                return path, status
    raise AssertionError(
        "no Spec in the fixture has an outgoing edge; the fixture "
        "preparation that commits one at its initial status did not run"
    )


def first_task(registry, root: Path) -> Path:
    selected = profile(registry, TASK_PROFILE)
    for target in selected.targets:
        for path in sorted(root.glob(target)):
            return path
    raise AssertionError("the fixture carries no Task")


# The three seeds ---------------------------------------------------------


def undeclared_statuses(registry, profile_id: str, status: str) -> list[str]:
    """Return every status one step from `status` that no edge declares."""

    selected = profile(registry, profile_id)
    undeclared = sorted(
        set(selected.allowed_statuses)
        - set(selected.transitions.get(status, ()))
        - {status}
    )
    if not undeclared:
        raise AssertionError(f"every {profile_id} status is reachable in one step")
    return undeclared


# Relocation ----------------------------------------------------------------


def _is_terminal(registry, profile_id: str, path: Path) -> bool:
    status = read_status(path) if path.is_file() else None
    if profile_id in {SPEC_PROFILE, PLAN_PROFILE} and status == "completed":
        return True  # A reciprocal supersession edge does not prevent disposition.
    return status is not None and not profile(registry, profile_id).transitions.get(
        status
    )


def archivable_package(registry, root: Path) -> Path:
    """Return a Stage 03 package whose every document is at a terminal status.

    That is the package Stage 98's `completed` disposition receives. A package
    carrying interface contracts is skipped: those profiles declare no
    `artifact_id`, and pairing their unstaged move is a stated non-goal.
    """

    stage_target = next(
        target
        for target in profile(registry, SPEC_PROFILE).targets
        if target.startswith("docs/03.specs/")
    )
    for spec in sorted(root.glob(stage_target)):
        package = spec.parent
        if (package / "contracts").exists():
            continue
        documents = [
            (SPEC_PROFILE, spec),
            (PLAN_PROFILE, package / "plan.md"),
            *((TASK_PROFILE, task) for task in sorted(package.glob("tasks/*.md"))),
        ]
        if all(_is_terminal(registry, pid, path) for pid, path in documents):
            return package
    raise AssertionError("the fixture carries no package at a terminal status")


def archive_destination(registry, root: Path, package: Path) -> Path:
    """Return where Stage 98 receives `package`, read from the Spec targets."""

    target = next(
        target
        for target in profile(registry, SPEC_PROFILE).targets
        if f"/{ARCHIVE_DISPOSITION}/" in target
    )
    return root / target.split("[", 1)[0] / package.name


def relocate(
    root: Path, source: Path, destination: Path, created: list[Path], *, staged: bool
) -> None:
    """Move a file or a package, staged the way `git mv` stages it or not at all.

    Both routes are real: an author who runs `mv` and one who runs `git mv`
    perform the same relocation, and Git reports them differently.
    """

    if source.is_dir():
        created.extend(
            destination / item.relative_to(source)
            for item in sorted(source.rglob("*"))
            if item.is_file()
        )
    else:
        created.append(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if staged:
        subprocess.run(
            [
                "git",
                "mv",
                str(source.relative_to(root)),
                str(destination.relative_to(root)),
            ],
            cwd=root,
            check=True,
        )
    else:
        source.rename(destination)


# The three seeds ---------------------------------------------------------


def seed_undeclared_movement(registry, root: Path, created: list[Path]) -> None:
    """Move a Spec along an edge its profile does not declare."""

    path, status = movable_spec(registry, root)
    undeclared = undeclared_statuses(registry, SPEC_PROFILE, status)
    path.write_text(
        replace_status(path.read_text(encoding="utf-8"), undeclared[0]),
        encoding="utf-8",
    )


def seed_undeclared_start(registry, root: Path, created: list[Path]) -> None:
    """Create a Task at a status only a declared edge should reach."""

    source = first_task(registry, root)
    seeded = source.parent / "tsk-0099-seeded.md"
    created.append(seeded)
    seeded.write_text(
        replace_status(
            source.read_text(encoding="utf-8"),
            reached_statuses(registry, TASK_PROFILE)[0],
        ),
        encoding="utf-8",
    )


def seed_unresolvable_path(registry, root: Path, created: list[Path]) -> None:
    """Add a governed path whose status cannot be read at all."""

    seeded = first_task(registry, root).parent / "tsk-0098-seeded.md"
    created.append(seeded)
    seeded.write_text("this file carries no Frontmatter\n", encoding="utf-8")


def restore(root: Path, created: list[Path]) -> None:
    """Return the fixture to `HEAD`, including any move a seed staged.

    The index is reset first: a staged move otherwise survives the checkout,
    and the next case would be judged against the previous one's rename.
    """

    subprocess.run(["git", "reset", "-q"], cwd=root, check=True)
    for path in created:
        path.unlink(missing_ok=True)
        parent = path.parent
        while parent != root and parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
    subprocess.run(["git", "checkout", "--", "."], cwd=root, check=True)


def reported_codes(seed: Callable[..., None]) -> Callable[[], list[str]]:
    """Return a runner that applies one seed and reports the codes it draws."""

    def run() -> list[str]:
        root, registry = fixture()
        created: list[Path] = []
        try:
            seed(registry, root, created)
            return [
                item.code for item in changed_transition_diagnostics(registry, root)
            ]
        finally:
            restore(root, created)

    return run
