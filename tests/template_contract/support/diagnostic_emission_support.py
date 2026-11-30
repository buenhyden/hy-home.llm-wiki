#!/usr/bin/env python3
"""Discover every emitted diagnostic code and run one seeded break per code."""

from __future__ import annotations

import ast
import json
import sys
import tempfile
import unittest
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"

for entry in (ROOT, ROOT / "scripts/lib", ROOT / "scripts/validation"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from scripts.lib import document_contracts as contracts  # noqa: E402
from scripts.lib import document_lifecycle as lifecycle  # noqa: E402, F401
from scripts.validation import root_router_contracts as routers  # noqa: E402

DIAGNOSTIC_TYPES = (
    "Diagnostic",
    "IdentityDiagnostic",
    "RouterDiagnostic",
    "LifecycleDiagnostic",
)
VALIDATOR_ROOTS = ("scripts/lib", "scripts/validation")
DIAGNOSTIC_SPEC_PATH = "docs/03.specs/9998-diagnostic/spec.md"
DIAGNOSTIC_PLAN_PATH = "docs/03.specs/9998-diagnostic/plan.md"
DIAGNOSTIC_TASK_PATH = "docs/03.specs/9998-diagnostic/tasks/tsk-0001-diagnostic.md"


def _code_argument(call: ast.Call, index: int) -> ast.expr | None:
    for keyword in call.keywords:
        if keyword.arg == "code":
            return keyword.value
    return call.args[index] if len(call.args) > index else None


def discover_emitted_codes(root: Path = ROOT) -> dict[str, str]:
    """Return every diagnostic code a validator can emit, and its module.

    The set is derived from the calls that build a diagnostic rather than from
    a name pattern, because a pattern is a list an author picked: an earlier
    prefix guess silently omitted the Frontmatter, lifecycle, and flow codes.
    """

    sources = [
        path
        for name in VALIDATOR_ROOTS
        for path in sorted((root / name).rglob("*.py"))
        if "__pycache__" not in path.parts and "tests" not in path.parts
    ]
    functions: list[tuple[str, list[str], list[ast.Call]]] = []
    calls: list[tuple[str, ast.Call]] = []
    local_values: dict[int, dict[str, list[ast.expr]]] = {}
    for path in sources:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                parameters = [item.arg for item in node.args.args]
                parameters += [item.arg for item in node.args.kwonlyargs]
                assignments: dict[str, list[ast.expr]] = {}
                for item in ast.walk(node):
                    if isinstance(item, (ast.Assign, ast.AnnAssign)):
                        targets = (
                            item.targets
                            if isinstance(item, ast.Assign)
                            else [item.target]
                        )
                        for target in targets:
                            if isinstance(target, ast.Name) and item.value is not None:
                                assignments.setdefault(target.id, []).append(item.value)
                inner_calls = [
                    item for item in ast.walk(node) if isinstance(item, ast.Call)
                ]
                for call in inner_calls:
                    local_values[id(call)] = assignments
                functions.append(
                    (
                        node.name,
                        parameters,
                        inner_calls,
                    )
                )
            if isinstance(node, ast.Call):
                calls.append((path.name, node))

    carriers = {name: 0 for name in DIAGNOSTIC_TYPES}
    for _ in range(len(functions)):
        grew = False
        for name, parameters, inner in functions:
            for call in inner:
                called = getattr(call.func, "id", None) or getattr(
                    call.func, "attr", None
                )
                if called not in carriers:
                    continue
                target = _code_argument(call, carriers[called])
                if not isinstance(target, ast.Name) or target.id not in parameters:
                    continue
                position = parameters.index(target.id)
                if carriers.get(name) != position:
                    carriers[name] = position
                    grew = True
        if not grew:
            break

    codes: dict[str, str] = {}
    for module, call in calls:
        called = getattr(call.func, "id", None) or getattr(call.func, "attr", None)
        if called not in carriers:
            continue
        target = _code_argument(call, carriers[called])
        if target is None:
            continue

        assigned_values = local_values.get(id(call), {})

        def values(
            expr: ast.expr,
            seen: frozenset[str] = frozenset(),
            assignments: dict[str, list[ast.expr]] = assigned_values,
        ):
            if isinstance(expr, ast.Name) and expr.id not in seen:
                for assigned in assignments.get(expr.id, ()):
                    yield from values(assigned, seen | {expr.id})
            elif isinstance(expr, ast.IfExp):
                yield from values(expr.body, seen)
                yield from values(expr.orelse, seen)
            elif isinstance(expr, ast.Constant):
                yield expr
            # Computed fragments (for example "REG_" + suffix) are not codes.

        nodes = values(target)
        for node in nodes:
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value.isupper()
                and "_" in node.value
            ):
                codes.setdefault(node.value, module)
    return codes


@dataclass(frozen=True)
class Case:
    """One seeded break and how to run it."""

    kind: str
    mutate: Callable[..., object]


def registry_payload() -> dict[str, object]:
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def _diagnostic_spec_document() -> str:
    """Build a current-path Spec from the live Registry contract."""

    registry = _registry()
    profile = next(item for item in registry.profiles if item.id == "sdlc:spec")
    values = {
        "title": "Diagnostic Spec",
        "version": "1.0.0",
        "type": "sdlc/spec",
        "status": "in-progress",
        "owner": "Governance Architect",
        "updated": "2026-09-04",
        "layer": profile.layer,
        "artifact_id": "SPEC-9998",
    }
    keys = [key for key in registry.canonical_key_order if key in profile.required_keys]
    frontmatter = ["---", *(f'{key}: "{values[key]}"' for key in keys), "---"]
    sections = [
        f"## {heading}\n\nDiagnostic contract evidence."
        for heading in profile.required_sections
    ]
    return "\n".join([*frontmatter, "", "# Diagnostic Spec", "", *sections, ""])


# Synthetic Plan and in-progress Task used only as mutation bases, so these
# cases never read a live Spec package that later moves to the Archive.
_DIAGNOSTIC_PLAN = """---
title: "Diagnostic Plan"
version: "1.0.0"
type: "sdlc/plan"
status: "approved"
owner: "Governance Architect"
updated: "2026-09-04"
layer: "specs"
artifact_id: "SPEC-9998-PLAN-0001"
parent_ids: ["SPEC-9998"]
initial_authorization: "SPEC-9998-TSK-0001"
---

# Diagnostic Plan

## Purpose

Diagnostic contract evidence.
"""

_DIAGNOSTIC_TASK = """---
title: "Diagnostic Task"
version: "1.0.0"
type: "sdlc/task"
status: "in-progress"
owner: "Governance Architect"
updated: "2026-09-04"
layer: "specs"
artifact_id: "SPEC-9998-TSK-0001"
parent_ids: ["SPEC-9998-PLAN-0001"]
initial_authorization: "SPEC-9998-TSK-0001"
---

# Diagnostic Task

## Objective

Diagnostic contract evidence.

## Authorization and Inputs

| Input | Required state | Source |
| --- | --- | --- |
| Change kind | documentation | Quality Standards |

## Lifecycle Authorizations

| Artifact | Path | Approving instruction | Authority | Evidence |
| --- | --- | --- | --- | --- |
| SPEC-9998-TSK-0001 | draft -> ready -> in-progress | Diagnostic instruction | Approval Boundaries | Diagnostic evidence |

## Changes

| Change | Owner | Disposition |
| --- | --- | --- |
| Diagnostic change | Governance Architect | changed |

## Acceptance Criteria

| ID | Criterion | Acceptance |
| --- | --- | --- |
| AC-1 | Diagnostic criterion | pending |

## Acceptance Evidence

| Acceptance | Checks |
| --- | --- |
| AC-1 | Diagnostic check |

## Verification Evidence

| Check | Command or review | Result | Evidence |
| --- | --- | --- | --- |
| Diagnostic check | `true` | NOT_RUN | Diagnostic evidence |

## Review and Completion

Pending.

## Related Documents

- Diagnostic
"""


def document(relative: str) -> str:
    if relative == DIAGNOSTIC_SPEC_PATH:
        return _diagnostic_spec_document()
    if relative == DIAGNOSTIC_PLAN_PATH:
        return _DIAGNOSTIC_PLAN
    if relative == DIAGNOSTIC_TASK_PATH:
        return _DIAGNOSTIC_TASK
    return (ROOT / relative).read_text(encoding="utf-8")


def loaded_registry():
    """Return the parsed Registry, for cases that seed a contract the parser refuses.

    The parser is stricter than the validator for a few contracts, so a document
    or profile that would exercise the validator's own diagnostic never reaches
    it through `load_registry`. Seeding the parsed object keeps those checks
    covered through the public validator entry point.
    """

    return _registry()


def _registry():
    registry, diagnostics = contracts.load_registry(REGISTRY_PATH, repo_root=ROOT)
    if registry is None or diagnostics:
        raise AssertionError(diagnostics)
    return registry


def run_case(case: Case) -> list[str]:
    """Apply one seeded break and return the codes the validators report."""

    if case.kind == "document":
        path, text = case.mutate()
        return [
            item.code
            for item in contracts.validate_document(_registry(), path=path, text=text)
        ]
    if case.kind == "template":
        path, text = case.mutate()
        return [
            item.code
            for item in contracts.validate_template_asset(
                _registry(), path=path, text=text
            )
        ]
    if case.kind == "registry":
        payload = case.mutate(registry_payload())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.json"
            path.write_text(
                payload if isinstance(payload, str) else json.dumps(payload),
                encoding="utf-8",
            )
            _, diagnostics = contracts.load_registry(path, repo_root=ROOT)
            return [item.code for item in diagnostics]
    if case.kind == "document_with_registry":
        payload = registry_payload()
        path, text = case.mutate(payload)
        with tempfile.TemporaryDirectory() as directory:
            registry_file = Path(directory) / "registry.json"
            registry_file.write_text(json.dumps(payload), encoding="utf-8")
            registry, diagnostics = contracts.load_registry(
                registry_file, repo_root=ROOT
            )
            if registry is None:
                raise AssertionError(diagnostics)
            return [
                item.code
                for item in contracts.validate_document(registry, path=path, text=text)
            ]
    if case.kind == "router":
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            case.mutate(root)
            return [item.code for item in routers.validate_root_router_contracts(root)]
    if case.kind == "codes":
        return list(case.mutate())
    raise AssertionError(f"unknown case kind {case.kind!r}")


class DiagnosticEmissionTestCase(unittest.TestCase):
    """Share the per-code assertion so no case asserts a non-empty list."""

    def assert_emits(self, code: str, case: Case) -> None:
        reported = run_case(case)
        self.assertIn(
            code,
            reported,
            f"the seeded break for {code} reported {sorted(set(reported))}",
        )


def governed_spec_document() -> str:
    """Return a stable current-path Spec used only as a mutation base.

    Completed packages use the frozen-body presentation exception, while these
    cases must exercise the current authoring contract even when Stage 03 is
    correctly empty. The document body is therefore generated from the live
    Registry instead of borrowing a retained historical artifact.
    """

    return DIAGNOSTIC_SPEC_PATH
