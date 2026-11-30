"""Registry-driven WIP, incident-package, and supersession validation."""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path, PurePosixPath

try:
    from .document_contract_types import Diagnostic, DocumentRegistry
    from .document_path_binding import _profile_path_binding
    from .lifecycle_transitions import _issued_task_findings
    from .lifecycle_types import LifecycleDocument, lifecycle_diagnostic
    from .task_effective import (
        approved_cancelled_scope,
        effective_package,
        effective_task,
        parent_summary,
    )
    from .spec_plan_authority import (
        package_execution_view,
        select_contract_generation,
        ContractSelectionError,
    )
    from .frontmatter_parsing import parse_frontmatter
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import Diagnostic, DocumentRegistry
    from document_path_binding import _profile_path_binding
    from lifecycle_transitions import _issued_task_findings
    from lifecycle_types import LifecycleDocument, lifecycle_diagnostic
    from task_effective import (
        approved_cancelled_scope,
        effective_package,
        effective_task,
        parent_summary,
    )
    from spec_plan_authority import (
        package_execution_view,
        select_contract_generation,
        ContractSelectionError,
    )
    from frontmatter_parsing import parse_frontmatter


def validate_incident_package_contracts(
    registry: DocumentRegistry,
    documents: tuple[LifecycleDocument, ...],
) -> list[Diagnostic]:
    """Require incident components declared by the Registry at each state."""

    incident_profiles = {
        profile.id: profile
        for profile in registry.profiles
        if profile.stable_identity.kind == "package"
        # Membership, not an exact tuple: an incident component is any package
        # profile that carries a component discriminator beside its identity.
        # Comparing the whole key tuple made this selector resolve nothing the
        # moment the profile's key set changed, which silently disabled every
        # incident package check.
        and {"artifact_id", "component"}.issubset(profile.stable_identity.keys)
    }
    execution_components = {
        profile.profile
        for profile in incident_profiles.values()
        if profile.lifecycle_class == "execution"
    }
    packages: dict[str, list[LifecycleDocument]] = {}
    package_parents: dict[str, str] = {}
    diagnostics: list[Diagnostic] = []

    for document in documents:
        profile = incident_profiles.get(document.profile_id)
        if profile is None or document.stable_identity is None:
            continue
        expected_component = profile.profile
        # A Postmortem qualifies its own owner key with `-PM`, so the raw value
        # no longer names the package both components share. Normalising that
        # one qualifier keeps the package whole without moving membership off
        # the declared identity, which the split and path checks still need.
        package_identity = document.stable_identity.removesuffix("-PM")
        packages.setdefault(package_identity, []).append(document)
        if document.component != expected_component:
            diagnostics.append(
                lifecycle_diagnostic(
                    "LIFECYCLE_INCIDENT_COMPONENT_MISMATCH",
                    path=document.path,
                    actual=document.component,
                    expected=expected_component,
                    message="Incident component must match its registered profile.",
                )
            )
        # The package number is the four-digit group `inc-<year>-####` carries
        # after the year the package lives under.
        identity_match = re.fullmatch(
            r"inc-[0-9]{4}-(?P<number>[0-9]{4})", package_identity
        )
        expected_number = identity_match.group("number") if identity_match else None
        path_number, package_parent = _profile_path_binding(
            profile,
            document.path,
        )
        if package_parent is not None:
            package_parents[document.path] = package_parent
        if path_number is None or path_number != expected_number:
            diagnostics.append(
                lifecycle_diagnostic(
                    "LIFECYCLE_INCIDENT_PACKAGE_PATH_MISMATCH",
                    path=document.path,
                    actual={
                        "identity": document.stable_identity,
                        "component": document.component,
                    },
                    expected={
                        "registered_targets": list(profile.targets),
                        "identity_number": expected_number or "####",
                        "component": expected_component,
                    },
                    message=(
                        "Incident path must match its Registry target and "
                        "incident identity number."
                    ),
                )
            )

    for identity, members in sorted(packages.items()):
        parents = {
            package_parents.get(
                member.path,
                PurePosixPath(member.path).parent.as_posix(),
            )
            for member in members
        }
        if len(parents) != 1:
            first = min(members, key=lambda item: item.path)
            diagnostics.append(
                lifecycle_diagnostic(
                    "LIFECYCLE_INCIDENT_PACKAGE_SPLIT",
                    path=first.path,
                    actual=sorted(parents),
                    expected="one normalized incident package parent",
                    message=f"Incident package {identity} is split across parents.",
                )
            )

        by_component: dict[str, list[LifecycleDocument]] = {}
        for member in members:
            expected = incident_profiles[member.profile_id].profile
            by_component.setdefault(expected, []).append(member)
        required = execution_components
        missing = sorted(required - set(by_component))
        if missing:
            first = min(members, key=lambda item: item.path)
            diagnostics.append(
                lifecycle_diagnostic(
                    "LIFECYCLE_INCIDENT_PACKAGE_INCOMPLETE",
                    path=first.path,
                    actual=sorted(by_component),
                    expected=sorted(required),
                    message=(
                        f"Incident package {identity} is missing: {', '.join(missing)}."
                    ),
                )
            )
        incident_members = by_component.get("incident", [])
        for postmortem in by_component.get("postmortem", []):
            if (
                postmortem.status == "published"
                and incident_members
                # Closure evidence, kept through a reopen, marks a resolved incident.
                and not any(
                    any(_authored(value) for _key, value in incident.conditional_values)
                    for incident in incident_members
                )
            ):
                diagnostics.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_INCIDENT_POSTMORTEM_PREMATURE",
                        path=postmortem.path,
                        actual=sorted(incident.status for incident in incident_members),
                        expected="resolved incident",
                        message="Published Postmortem requires a resolved incident.",
                    )
                )
        for component, members_for_component in sorted(by_component.items()):
            if len(members_for_component) <= 1:
                continue
            duplicate = sorted(
                members_for_component,
                key=lambda item: item.path,
            )[1]
            diagnostics.append(
                lifecycle_diagnostic(
                    "LIFECYCLE_INCIDENT_COMPONENT_DUPLICATE",
                    path=duplicate.path,
                    actual=len(members_for_component),
                    expected=1,
                    message=(
                        f"Incident package {identity} contains duplicate "
                        f"{component} components."
                    ),
                )
            )

    return sorted(diagnostics, key=lambda item: (item.path, item.code, item.message))


def _relation_identity(value: str | None) -> str | None:
    if value is None or not value.startswith("["):
        return value
    try:
        typed = json.loads(value)
    except ValueError:
        return value
    return (
        typed[0]
        if isinstance(typed, list) and len(typed) == 1 and isinstance(typed[0], str)
        else value
    )


def _validate_supersession_graph(
    registry: DocumentRegistry,
    documents: tuple[LifecycleDocument, ...],
) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    for profile in registry.profiles:
        relation = profile.supersession
        if relation is None:
            continue
        members = tuple(item for item in documents if item.profile_id == profile.id)
        targets = tuple(
            item for item in documents if item.profile_id == relation.target_profile
        )
        by_identity: dict[str, LifecycleDocument] = {}
        for item in targets:
            if item.stable_identity is None:
                continue
            if item.stable_identity in by_identity:
                diagnostics.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_SUPERSESSION_DUPLICATE_ID",
                        path=item.path,
                        actual=item.stable_identity,
                        expected="unique stable identity in the target profile",
                        message="Supersession identities must be unique.",
                    )
                )
                continue
            by_identity[item.stable_identity] = item

        edges: dict[str, str] = {}
        for item in members:
            values = dict(item.relationship_values)
            for relation_key in (relation.supersedes_key, relation.superseded_by_key):
                if relation_key in values:
                    values[relation_key] = _relation_identity(values[relation_key])
            superseded_by = values.get(relation.superseded_by_key)
            supersedes = values.get(relation.supersedes_key)
            if item.status == relation.superseded_status and superseded_by is None:
                diagnostics.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_SUPERSESSION_MISSING_REPLACEMENT",
                        path=item.path,
                        actual=None,
                        expected=relation.superseded_by_key,
                        message="A superseded authority must name its replacement.",
                    )
                )
            if superseded_by is not None and item.status != relation.superseded_status:
                diagnostics.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_SUPERSESSION_INVALID_REPLACEMENT_STATUS",
                        path=item.path,
                        actual=item.status,
                        expected=relation.superseded_status,
                        message="Only a superseded authority may name a replacement.",
                    )
                )

            for key, target_id, reciprocal_key in (
                (
                    relation.superseded_by_key,
                    superseded_by,
                    relation.supersedes_key,
                ),
                (
                    relation.supersedes_key,
                    supersedes,
                    relation.superseded_by_key,
                ),
            ):
                if target_id is None:
                    continue
                if item.stable_identity == target_id:
                    diagnostics.append(
                        lifecycle_diagnostic(
                            "LIFECYCLE_SUPERSESSION_SELF_REFERENCE",
                            path=item.path,
                            actual=target_id,
                            expected="different stable identity",
                            message="Supersession cannot target itself.",
                        )
                    )
                    continue
                target = by_identity.get(target_id)
                if target is None:
                    diagnostics.append(
                        lifecycle_diagnostic(
                            "LIFECYCLE_SUPERSESSION_TARGET_MISSING",
                            path=item.path,
                            actual=target_id,
                            expected=f"existing {relation.target_profile} identity",
                            message="Supersession target does not resolve.",
                        )
                    )
                    continue
                reciprocal = _relation_identity(
                    dict(target.relationship_values).get(reciprocal_key)
                )
                if relation.bidirectional and reciprocal != item.stable_identity:
                    diagnostics.append(
                        lifecycle_diagnostic(
                            "LIFECYCLE_SUPERSESSION_ONE_SIDED",
                            path=item.path,
                            actual={key: target_id},
                            expected={reciprocal_key: item.stable_identity},
                            message="Supersession must be reciprocal.",
                        )
                    )
                if (
                    key == relation.superseded_by_key
                    and item.stable_identity is not None
                ):
                    edges[item.stable_identity] = target_id

        for start in sorted(edges):
            visited: set[str] = set()
            current = start
            cycle = False
            while current in edges:
                if current in visited:
                    diagnostics.append(
                        lifecycle_diagnostic(
                            "LIFECYCLE_SUPERSESSION_CYCLE",
                            path=by_identity[start].path,
                            actual=sorted(visited),
                            expected="acyclic supersession graph",
                            message="Supersession relationships cannot form a cycle.",
                        )
                    )
                    cycle = True
                    break
                visited.add(current)
                current = edges[current]
            if cycle or current not in by_identity:
                continue
            owner = by_identity[current]
            allowed = getattr(profile, "current_allowed_statuses", ())
            if allowed and (
                owner.status not in allowed or owner.path.startswith("docs/98.archive/")
            ):
                diagnostics.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_SUPERSESSION_NO_CURRENT_OWNER",
                        path=by_identity[start].path,
                        actual={
                            "successor": current,
                            "status": owner.status,
                            "path": owner.path,
                        },
                        expected={
                            "statuses": list(allowed),
                            "location": "current stage",
                        },
                        message="Supersession chain must end at a current governing owner.",
                    )
                )

    return diagnostics


def _section(body: str, heading: str) -> str:
    match = re.search(rf"(?ms)^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)", body)
    return match.group(1) if match else ""


def _authored(value: str) -> bool:
    stripped = re.sub(r"(?s)<!--.*?-->", "", value).strip()
    return bool(stripped and not re.search(r"\{\{|\b(?:TODO|TBD)\b", stripped))


def _conditional_record_findings(
    registry: DocumentRegistry,
    documents: tuple[LifecycleDocument, ...],
    *,
    root: Path | None = None,
) -> list[Diagnostic]:
    """Check terminal evidence only on current, mutable records."""

    findings: list[Diagnostic] = []
    profiles = {profile.id: profile for profile in registry.profiles}
    tasks = {
        item.stable_identity: item
        for item in documents
        if item.profile_id == "sdlc:task" and item.path.startswith("docs/03.specs/")
    }
    for item in documents:
        profile = profiles.get(item.profile_id)
        if profile is None:
            continue
        if not item.path.startswith(("docs/03.specs/", "docs/05.operations/")):
            continue
        values = dict(item.conditional_values)
        for key in profile.required_keys_by_status.get(item.status, ()):
            if not _authored(values.get(key, "")):
                findings.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_CONDITIONAL_EVIDENCE_MISSING",
                        path=item.path,
                        actual={key: values.get(key)},
                        expected=f"authored {key} for {item.status}",
                        message=f"{item.status} requires substantive {key} evidence.",
                    )
                )
        if item.profile_id == "operation:incident" and item.status == "resolved":
            stamp = values.get("resolved_at", "")
            try:
                parsed = datetime.fromisoformat(stamp)
            except ValueError:
                parsed = None
            if parsed is None or parsed.tzinfo is None or parsed.utcoffset() is None:
                findings.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_RESOLUTION_TIME_INVALID",
                        path=item.path,
                        actual=stamp,
                        expected="real ISO 8601 timestamp with UTC offset",
                        message="Incident resolution needs a real timestamp with timezone.",
                    )
                )
        if item.profile_id == "operation:postmortem" and item.status == "published":
            for heading in (
                "Postmortem Summary",
                "Root Cause and Contributing Factors",
            ):
                if not _authored(_section(item.body, heading)):
                    findings.append(
                        lifecycle_diagnostic(
                            "LIFECYCLE_POSTMORTEM_ANALYSIS_MISSING",
                            path=item.path,
                            actual=heading,
                            expected="substantive authored analysis",
                            message=f"Published Postmortem needs {heading}.",
                        )
                    )
            actions = _section(item.body, "Learning and Corrective Actions")
            rows = [
                [cell.strip() for cell in line.strip().strip("|").split("|")]
                for line in actions.splitlines()
                if line.lstrip().startswith("|")
            ]
            action_rows = rows[2:]
            invalid_rows = []
            for row in action_rows:
                if len(row) != 5 or not all(_authored(cell) for cell in row):
                    invalid_rows.append(row)
                    continue
                tracking = row[3]
                task_id = re.search(r"\bSPEC-[0-9]{4}-TSK-[0-9]{4}\b", tracking)
                if task_id:
                    target = tasks.get(task_id.group())
                    if (
                        target is None
                        or target.status == "cancelled"
                        or target.owner.casefold() != row[1].casefold()
                    ):
                        invalid_rows.append(row)
                elif not re.fullmatch(r"\[.+\]\(https://[^\s)]+\)", tracking):
                    invalid_rows.append(row)
            if not action_rows or invalid_rows:
                findings.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_POSTMORTEM_ACTION_MISSING",
                        path=item.path,
                        actual=invalid_rows or action_rows,
                        expected="each action has owner, review trigger, current Task or external issue URL, and verification",
                        message="Published Postmortem needs every corrective action to be owned and traceable.",
                    )
                )
    return findings


def _spec_package_findings(
    documents: tuple[LifecycleDocument, ...], *, root: Path | None = None
) -> list[Diagnostic]:
    """Keep completed current packages coherent while retaining them for review."""

    findings: list[Diagnostic] = []
    packages: dict[str, list[LifecycleDocument]] = {}
    current_tasks: dict[str, list[LifecycleDocument]] = {}
    for item in documents:
        if item.path.startswith("docs/03.specs/"):
            parts = PurePosixPath(item.path).parts
            if len(parts) >= 4 and re.fullmatch(r"[0-9]{4}-[^/]+", parts[2]):
                packages.setdefault("/".join(parts[:3]), []).append(item)
            if item.profile_id == "sdlc:task" and item.stable_identity:
                current_tasks.setdefault(item.stable_identity, []).append(item)
    for package, members in packages.items():
        tasks_by_id = {
            item.stable_identity: item
            for item in members
            if item.profile_id == "sdlc:task" and item.stable_identity
        }
        for task in tasks_by_id.values():
            if root is None:
                continue
            task_path = root / task.path
            if not task_path.is_file() or task_path.is_symlink():
                continue
            try:
                generation = select_contract_generation(root, task_path)
            except ContractSelectionError:
                generation = "6.0.0"
            receipt = effective_task(
                task_path.read_text(encoding="utf-8"),
                generation=generation,
                root=root,
                path=task_path,
            )
            if task.status != "cancelled" and not any(
                state == "cancelled" for _, state in receipt.item_states
            ):
                continue
            if not approved_cancelled_scope(
                root, root / package, [task_path], require_completion=False
            ):
                findings.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_TASK_CANCELLATION_UNRESOLVED",
                        path=task.path,
                        actual="affected acceptance has no approved disposition",
                        expected="specific approved scope withdrawal or completed Task reassignment",
                        message="Cancelled Task must preserve acceptance ownership.",
                    )
                )
        specs = [item for item in members if item.profile_id == "sdlc:spec"]
        if root is not None and len(specs) == 1:
            index = root / "docs/03.specs/README.md"
            content = index.read_text(encoding="utf-8") if index.is_file() else ""
            slug = PurePosixPath(package).name
            rows = [
                line
                for line in content.splitlines()
                if line.startswith(f"| [{slug}](./{slug}/) |")
            ]
            if len(rows) != 1:
                findings.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_PACKAGE_INDEX_MISMATCH",
                        path="docs/03.specs/README.md",
                        actual=rows,
                        expected={slug: "one direct-child Path row"},
                        message="Stage 03 index must contain exactly one package Path row.",
                    )
                )
        plans = [item for item in members if item.profile_id == "sdlc:plan"]
        tasks = [item for item in members if item.profile_id == "sdlc:task"]
        if len(specs) != 1 or len(plans) != 1:
            findings.append(
                lifecycle_diagnostic(
                    "LIFECYCLE_PACKAGE_INCOHERENT",
                    path=package,
                    actual={"specs": len(specs), "plans": len(plans)},
                    expected="one Spec and one Plan",
                    message="Current package needs a unique Spec and Plan authority.",
                )
            )
            continue
        if root is None:
            if specs[0].status == "completed" and (
                plans[0].status != "completed"
                or not tasks
                or any(task.status not in {"completed", "cancelled"} for task in tasks)
            ):
                findings.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_PACKAGE_INCOHERENT",
                        path=specs[0].path,
                        actual=plans[0].status,
                        expected="completed Plan and terminal Tasks",
                        message="A completed package cannot retain running Task work.",
                    )
                )
            continue
        view = package_execution_view(root, root / package)
        if view.contract_generation == "6.0.0":
            for issue in view.diagnostics:
                findings.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_PACKAGE_INCOHERENT",
                        path=specs[0].path,
                        actual=issue,
                        expected="valid Task-owned execution view",
                        message=issue,
                    )
                )
            continue
        if view.contract_generation is None:
            for issue in view.diagnostics:
                findings.append(
                    lifecycle_diagnostic(
                        "LIFECYCLE_PACKAGE_INCOHERENT",
                        path=specs[0].path,
                        actual=issue,
                        expected="one available package contract",
                        message=issue,
                    )
                )
            continue
        try:
            from scripts.validation import spec_evidence
        except ImportError:  # pragma: no cover - scripts run directly
            import spec_evidence
        plan_path = root / plans[0].path
        valid_promotion = not spec_evidence.promotion_findings(
            plan_path, spec_evidence.stage12_declared_identifiers(root=root), root=root
        )
        cancellation_valid = not any(
            item.code == "LIFECYCLE_TASK_CANCELLATION_UNRESOLVED"
            and item.path.startswith(package + "/")
            for item in findings
        )
        expected, summary_issues = parent_summary(
            root,
            root / package,
            current=(specs[0].status, plans[0].status),
            promotion_valid=valid_promotion,
            cancellation_valid=cancellation_valid,
        )
        for issue in summary_issues:
            findings.append(
                lifecycle_diagnostic(
                    "LIFECYCLE_PACKAGE_INCOHERENT",
                    path=specs[0].path,
                    actual=issue,
                    expected="Task-derived accountable parent summary",
                    message=issue,
                )
            )
        if expected is not None and (
            specs[0].status != expected or plans[0].status != expected
        ):
            findings.append(
                lifecycle_diagnostic(
                    "LIFECYCLE_PACKAGE_INCOHERENT",
                    path=specs[0].path,
                    actual={"spec": specs[0].status, "plan": plans[0].status},
                    expected=expected,
                    message="Saved Spec and Plan statuses differ from Task-derived summary.",
                )
            )
    return findings


def _wip_identity(
    document: LifecycleDocument,
    *,
    identity_kind: str,
    by_path: dict[str, LifecycleDocument],
    current_profiles: frozenset[str],
    decision_profiles: frozenset[str],
    decision_statuses: frozenset[str],
) -> str | None:
    if identity_kind == "spec":
        return document.stable_identity
    if identity_kind == "owner":
        return " ".join(document.owner.split()).casefold() or None
    if document.profile_id == "sdlc:requirement":
        return document.path

    found: set[str] = set()
    pending = list(document.related_paths)
    visited: set[str] = set()
    while pending:
        path = pending.pop()
        if path in visited:
            continue
        visited.add(path)
        target = by_path.get(path)
        if target is None:
            continue
        if target.profile_id == "sdlc:requirement":
            found.add(target.path)
            continue
        traversable = target.profile_id in current_profiles or (
            target.profile_id in decision_profiles
            and target.status in decision_statuses
        )
        if traversable:
            pending.extend(target.related_paths)
    return next(iter(found)) if len(found) == 1 else None


def validate_lifecycle_snapshot(
    registry: DocumentRegistry,
    documents: tuple[LifecycleDocument, ...],
    *,
    as_of: date,
    root: Path | None = None,
) -> list[Diagnostic]:
    """Validate current lifecycle, package, incident, and authority invariants."""

    _ = as_of  # The current Registry has no age- or SHA-based closure policy.
    diagnostics = validate_incident_package_contracts(registry, documents)
    diagnostics.extend(_validate_supersession_graph(registry, documents))
    diagnostics.extend(_conditional_record_findings(registry, documents, root=root))
    diagnostics.extend(_spec_package_findings(documents, root=root))
    if root is not None:
        diagnostics.extend(_issued_task_findings(root, documents))

    controls = {
        control.profile_id: control for control in registry.lifecycle_controls.profiles
    }
    current = tuple(
        document
        for document in documents
        if (control := controls.get(document.profile_id)) is not None
        and document.status in control.wip_statuses
    )
    by_path = {document.path: document for document in documents}
    path_counts: dict[str, int] = {}
    for document in current:
        path_counts[document.path] = path_counts.get(document.path, 0) + 1
    for path, count in sorted(path_counts.items()):
        if count > 1:
            diagnostics.append(
                lifecycle_diagnostic(
                    "LIFECYCLE_AMBIGUOUS_SCOPE",
                    path=path,
                    actual=count,
                    expected=1,
                    message="A current lifecycle path must be unique.",
                )
            )

    current_profiles = frozenset(document.profile_id for document in current)
    authority = registry.lifecycle_controls.authority
    identities: dict[tuple[str, str], list[LifecycleDocument]] = {}
    for document in current:
        control = controls[document.profile_id]
        identity = _wip_identity(
            document,
            identity_kind=control.identity,
            by_path=by_path,
            current_profiles=current_profiles,
            decision_profiles=frozenset(authority.decision_profiles),
            decision_statuses=frozenset(authority.decision_statuses),
        )
        if identity is None:
            diagnostics.append(
                lifecycle_diagnostic(
                    "LIFECYCLE_AMBIGUOUS_SCOPE",
                    path=document.path,
                    actual=None,
                    expected=f"one {control.identity} WIP identity",
                    message="Current work does not resolve to one WIP identity.",
                )
            )
            continue
        identities.setdefault((document.profile_id, identity), []).append(document)

    for (profile_id, identity), group in sorted(identities.items()):
        control = controls[profile_id]
        if len(group) <= control.limit:
            continue
        first = min(group, key=lambda item: item.path)
        diagnostics.append(
            lifecycle_diagnostic(
                "LIFECYCLE_WIP_LIMIT",
                path=first.path,
                actual={
                    "identity": identity,
                    "paths": sorted(item.path for item in group),
                    "count": len(group),
                },
                expected=control.limit,
                message="Current work exceeds the Registry WIP limit.",
            )
        )

    return sorted(diagnostics, key=lambda item: (item.path, item.code, item.message))


__all__ = ("validate_incident_package_contracts", "validate_lifecycle_snapshot")
