#!/usr/bin/env python3
"""Shared workspace path, publication, and diagnostic constants."""

from __future__ import annotations

from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/lib"))

from diagnostic_secrets import (  # noqa: E402
    GITHUB_TOKEN_RE,
    contains_unredacted_credential,
)
from detect_secrets_policy import (  # noqa: E402
    DETECT_SECRETS_ARGS,
    DETECT_SECRETS_EXCLUDE,
    PRECOMMIT_GLOBAL_EXCLUDE,
)
from stack_discovery import active_stack_manifests, active_stack_roots  # noqa: E402

WORKSPACE_PREFIX = "_workspace"
REGISTERED_SUPPORT = {
    "analysis",
    "audit",
    "dispatch",
    "dry-run",
    "intelligence",
    "previews",
}
REGISTERED_DIAGNOSTICS = {"ci", "hooks", "validation"}
# The two branch roots the transient tree may carry, plus the one tracked
# file admitted at its root. `documentation-protocol.md` rule 6 states why a
# document declaring the tree transient is not itself transient content.
REGISTERED_BRANCH_ROOTS = {"repo-support", "diagnostics"}
WORKSPACE_INDEX_NAME = "README.md"
GENERIC_BOUNDARIES = {"_workspace/*", "_workspace/**"}
# The tree's index is a tracked document, not command output, so no producer
# owns it and no ownership contract can be demanded of a file that names it.
OWNERLESS_WORKSPACE_TOKENS = GENERIC_BOUNDARIES | {
    f"{WORKSPACE_PREFIX}/{WORKSPACE_INDEX_NAME}"
}
STAGE00_ALLOWED_ENTRIES = frozenset(
    {
        "README.md",
        "evaluations",
        "governance",
        "knowledge",
        "prompts",
        "roles",
        "skills",
    }
)
WORKSPACE_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_])_workspace"
    r"(?:/[A-Za-z0-9_.$*{}<>?()\-/]+)*/?"
    r"(?![A-Za-z0-9_])"
)
WORKSPACE_START_RE = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(WORKSPACE_PREFIX)}")
PATH_LITERAL_QUOTES = frozenset({"'", '"', "`"})
SHELL_SUFFIXES = frozenset({".bash", ".sh", ".zsh"})
COMPLETE_LITERAL_SUFFIXES = SHELL_SUFFIXES | {".yaml", ".yml"}
UNQUOTED_PATH_DELIMITERS = frozenset(" \t\r\n,;:!?'\"`)]}>")
UNQUOTED_TRAILING_PUNCTUATION = ",;:!?\"'`.)]}>"
QUOTED_WORKSPACE_PREFIXES: dict[str, tuple[str, ...]] = {
    "scripts/qa/generate-sbom.sh": ("$REPO_ROOT/", "${REPO_ROOT}/"),
    "scripts/setup/lib/bootstrap-documents.sh": ("*/",),
    "scripts/setup/prepare-release-template.sh": (
        "$REPO_ROOT/",
        "${REPO_ROOT}/",
    ),
    ".github/workflows/release-template-pr.yml": (
        "bash scripts/ws.sh release-prep --output-dir ",
    ),
}
SECRET_NAME_RE = re.compile(
    r"(?:^\.env(?:[._-].+)?$|"
    r"^\.(?:netrc|npmrc|pypirc|ssh)(?:[._-].+)?$|"
    r"^\.(?:bash|zsh|fish)_history(?:[._-].+)?$|"
    r"(?:^|[._-])(?:credentials?|access[-_]?tokens?|auth(?:entication)?|"
    r"private[-_]?keys?|id_(?:rsa|dsa|ecdsa|ed25519)|"
    r"shell[-_]?history)(?:[._-]|$))",
    re.IGNORECASE,
)
PRIVATE_KEY_HEADER_RE = re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")
SECRET_CONTENT_PATTERNS = (
    re.compile(r"(?i)(?:postgres(?:ql)?|mysql|mongodb|redis)://(?P<value>[^\s\"'`]+)"),
)
BARE_ACCESS_KEY_RE = re.compile(r"(?:AKIA|ASIA)[A-Z0-9]{16}")
SUPPORT_NAME_RE = re.compile(
    r"(?:sbom|repo[_-]?map|architecture\.mmd|dispatch\.md)",
    re.IGNORECASE,
)
DIAGNOSTIC_NAME_RE = re.compile(
    r"(?:hook[-_]?errors|pre[-_]?compact|ci[-_]?failure|app[-_]?logs|"
    r"docker[-_]?logs|system[-_]?top|network[-_]?ports|git[-_]?history|"
    r"uncommitted[-_]?changes)",
    re.IGNORECASE,
)

PATH_REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "scripts/docs/build-docs.sh": ("_workspace/repo-support/previews/docs-site",),
    "mkdocs.yml": ("_workspace/repo-support/previews/docs-site",),
    "scripts/harness/collect-context.sh": ("_workspace/diagnostics/ci",),
    "scripts/qa/generate-sbom.sh": ("_workspace/repo-support/audit",),
    "scripts/harness/dispatch-subagent.sh": ("_workspace/repo-support/dispatch",),
    "scripts/harness/validate-handoff.py": ("_workspace/repo-support/dispatch",),
    "scripts/harness/render-provider-projections.py": (
        "_workspace/repo-support/previews",
    ),
    "scripts/setup/prepare-release-template.sh": ("_workspace/repo-support/previews",),
    "scripts/lib/release_projection.py": (
        "_workspace/repo-support/previews/release-template",
    ),
    ".github/workflows/ai-remediation.yml": ("_workspace/diagnostics/ci",),
    ".github/workflows/release-template-pr.yml": (
        "_workspace/repo-support/previews/release-template",
    ),
    ".agents/governance/ci-cd-workflow.md": (
        "_workspace/repo-support/previews/release-template",
    ),
    "docs/02.architecture/decisions/0015-provider-native-runtime-boundaries.md": (
        "_workspace/repo-support/dispatch/",
    ),
    "docs/05.operations/runbooks/0002-release-procedure.md": (
        "_workspace/repo-support/previews/release-template",
    ),
}

PATH_ALLOWED_PREFIXES: dict[str, tuple[str, ...]] = {
    "scripts/docs/build-docs.sh": ("_workspace/repo-support/previews/docs-site",),
    "mkdocs.yml": ("_workspace/repo-support/previews/docs-site",),
    "scripts/harness/collect-context.sh": ("_workspace/diagnostics/ci",),
    "scripts/harness/generate-repo-intelligence.py": (
        "_workspace/repo-support/intelligence/repository",
    ),
    "scripts/qa/generate-sbom.sh": ("_workspace/repo-support/audit",),
    "scripts/harness/dispatch-subagent.sh": ("_workspace/repo-support/dispatch",),
    "scripts/harness/validate-handoff.py": ("_workspace/repo-support/dispatch",),
    "scripts/harness/render-provider-projections.py": (
        "_workspace/repo-support/previews",
    ),
    "scripts/harness/correction-loop.py": (
        "_workspace/diagnostics/validation/correction-loop",
    ),
    "scripts/setup/prepare-release-template.sh": ("_workspace/repo-support/previews",),
    "scripts/lib/release_projection.py": (
        "_workspace/repo-support/previews/release-template",
    ),
    ".github/workflows/ai-remediation.yml": ("_workspace/diagnostics/ci",),
    ".github/workflows/release-template-pr.yml": ("_workspace/repo-support/previews",),
    ".agents/governance/ci-cd-workflow.md": ("_workspace/repo-support/previews",),
    "docs/02.architecture/decisions/0015-provider-native-runtime-boundaries.md": (
        "_workspace/repo-support/dispatch",
    ),
    "docs/05.operations/runbooks/0002-release-procedure.md": (
        "_workspace/repo-support/previews",
    ),
    ".claude/README.md": ("_workspace/diagnostics/hooks",),
    ".agents/governance/documentation-protocol.md": (
        "_workspace/repo-support/intelligence/repository",
    ),
    ".agents/governance/harness-library.md": ("_workspace/diagnostics/hooks",),
    ".agents/skills/governance-audit/SKILL.md": (
        "_workspace/repo-support/analysis/governance-audit",
        "_workspace/repo-support/previews",
    ),
    ".agents/skills/ops-sop/SKILL.md": ("_workspace/repo-support/analysis/ops-sop",),
    ".agents/skills/research-brief/SKILL.md": (
        "_workspace/repo-support/analysis/research-brief",
    ),
    ".agents/skills/risk-report/SKILL.md": (
        "_workspace/repo-support/analysis/risk-report",
    ),
    "docs/05.operations/policies/0001-github-actions-scanner-suppression.md": (
        "_workspace/diagnostics/ci",
    ),
    "scripts/README.md": (
        "_workspace/repo-support/previews",
        "_workspace/repo-support/dispatch",
    ),
    ".agents/prompts/agent-handoff.md": ("_workspace/repo-support/dispatch",),
    "scripts/validation/workflow_roles.py": (
        "_workspace/diagnostics/ci",
        "_workspace/repo-support/intelligence/repository",
        "_workspace/repo-support/previews",
    ),
    "scripts/validation/workflow_shape.py": ("_workspace/diagnostics/ci",),
    "scripts/ws.sh": ("_workspace/repo-support/previews",),
}
PYTHON_OUTPUT_CONTRACTS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "scripts/harness/generate-repo-intelligence.py": (
        "OUT_DIR",
        "REPO_ROOT",
        ("_workspace", "repo-support", "intelligence", "repository"),
    ),
}
