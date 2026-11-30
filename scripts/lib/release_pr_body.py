#!/usr/bin/env python3
"""Render a release pull-request body from the current template and context."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PullRequestContext:
    """Current release-preparation facts supplied by the invoking boundary."""

    spec_path: str
    summary: tuple[str, ...]
    verification: tuple[str, ...]
    risks: tuple[str, ...]
    rollback: tuple[str, ...]


_SPEC_MARKER = (
    "- **Spec Package (Spec 패키지):** [Link to `docs/03.specs/####-*/spec.md`]"
)
_RATIONALE_MARKER = (
    "- **Reduced-Package Rationale (if applicable / 해당 시):** "
    "N/A — governance/docs-only; evidence: [link to change evidence]"
)
_ISSUE_MARKER = (
    "- **Issue (optional when known/available / 이슈, 확인 가능한 경우):** Resolves #"
)
_DESCRIPTION_MARKER = (
    "[Describe the changes made in this pull request]\n"
    "[이번 PR에서 변경된 사항을 설명해 주세요]"
)
_BREAKING_MARKER = (
    "[If breaking, describe migration path and impact]\n"
    "[호환성 변경이 있는 경우, 마이그레이션 경로와 영향을 설명해 주세요]"
)
_VERIFICATION_MARKER = """```bash
# Example:
# bash scripts/ws.sh validate
# COVERAGE_THRESHOLD=80 COVERAGE_FILE=coverage/coverage.xml bash .github/checks/check-coverage.sh
```"""
_RISK_MARKER = "- **Risk Level (위험 수준)**: [Low/Medium/High]"
_ROLLBACK_MARKER = (
    "- **Rollback Plan (롤백 계획)**: "
    "[Describe rollback or mitigation / 장애 시 복구 계획]"
)
_UNOBSERVED_LITERALS = (
    "SPEC-0076",
    "PR #40",
    "v0.3.0",
    "approved",
    "merged",
    "deployed",
    "released",
)


def _replace_once(text: str, marker: str, replacement: str) -> str:
    count = text.count(marker)
    if count != 1:
        raise ValueError(
            "pull-request template marker must appear exactly once: "
            f"{marker!r}; found {count}"
        )
    return text.replace(marker, replacement, 1)


def _items(values: tuple[str, ...]) -> str:
    normalized = tuple(value.strip() for value in values if value.strip())
    if not normalized:
        raise ValueError("release pull-request context lists must not be empty")
    return "\n".join(f"- {value}" for value in normalized)


def render_pull_request_body(
    template_text: str,
    context: PullRequestContext,
) -> str:
    """Return a template-shaped body without writing files or external state."""

    spec_path = context.spec_path.strip()
    if not spec_path:
        raise ValueError("release pull-request context requires a spec_path")

    body = template_text
    replacements = (
        (_SPEC_MARKER, f"- **Spec Package (Spec 패키지):** `{spec_path}`"),
        (
            _RATIONALE_MARKER,
            "- **Reduced-Package Rationale (if applicable / 해당 시):** "
            "N/A — generated release-template proposal; execution evidence "
            "remains in the invoking workflow run.",
        ),
        (
            _ISSUE_MARKER,
            "- **Issue (optional when known/available / 이슈, 확인 가능한 경우):** N/A",
        ),
        (_DESCRIPTION_MARKER, _items(context.summary)),
        (
            _BREAKING_MARKER,
            "Review the generated branch diff and the risk assessment below "
            "before integration.",
        ),
        (
            _VERIFICATION_MARKER,
            "The invoking workflow run is the execution record; this body does "
            "not independently assert command outcomes.\n\n"
            + _items(context.verification),
        ),
        (
            _RISK_MARKER,
            "- **Risk Level (위험 수준)**: Review required\n\n" + _items(context.risks),
        ),
        (
            _ROLLBACK_MARKER,
            "- **Rollback Plan (롤백 계획)**:\n" + _items(context.rollback),
        ),
    )
    for marker, replacement in replacements:
        body = _replace_once(body, marker, replacement)

    supplied = "\n".join(
        (
            context.spec_path,
            *context.summary,
            *context.verification,
            *context.risks,
            *context.rollback,
        )
    ).casefold()
    lowered_body = body.casefold()
    unobserved = [
        literal
        for literal in _UNOBSERVED_LITERALS
        if literal.casefold() in lowered_body and literal.casefold() not in supplied
    ]
    if unobserved:
        raise ValueError(
            "generated release pull-request body contains unobserved historical "
            f"literal(s): {', '.join(unobserved)}"
        )
    return body.rstrip() + "\n"
