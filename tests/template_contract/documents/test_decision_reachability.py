#!/usr/bin/env python3
"""Require every accepted decision to be reachable from current authority.

SPEC-0087 amended REQ-0001-FR-0012 and recorded ADR-0020, then wired the two new
documents to the surfaces that read them. It did not carry the decision into the
records that trace a requirement to its governing decision, so an accepted ADR sat
unreachable from every current Stage 01 and Stage 02 document while the full
validation profile exited 0. Nothing connected the two facts, so nothing reported
the gap.

These tests supply that connection. The first resolves each accepted decision and
fails when no current requirement or architecture document names it, excluding the
decision's own body and the stage index that merely lists every file in the
directory. The second reads the enumerations of what the common authority root
owns and fails when one falls behind the entry set the structural check enforces,
which is how the same drift began.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DECISIONS = ROOT / "docs/02.architecture/decisions"
DECISION_ID = re.compile(r"\bADR-(\d{4})\b")
DECLARED_STATUS = re.compile(r'^status:\s*"?([A-Za-z-]+)"?\s*$', re.MULTILINE)

# A stage index lists every file in its directory, so naming a decision there is
# not evidence that any authority depends on it. Both indexes are excluded for
# that reason, and a decision's own body cannot make itself reachable.
INDEX_EXCLUSIONS = (
    "docs/02.architecture/README.md",
    "docs/01.requirements/README.md",
)

# Current authority that may establish reachability. The decisions directory is
# deliberately absent: decisions cite each other as history, and a "refined by"
# link between two ADRs says nothing about whether current authority depends on
# either. What makes a decision current is that a requirement or an architecture
# description rests on it.
AUTHORITY_ROOTS = (
    "docs/01.requirements",
    "docs/02.architecture/descriptions",
)

# Each package the common authority root must carry, mapped to the vocabulary a
# current enumeration uses for it. A document earns a match by naming any listed
# term; the terms come from REQ-0001-FR-0012's own wording so the enumerations
# and the requirement stay in one language.
ROOT_PACKAGE_VOCABULARY: dict[str, tuple[str, ...]] = {
    "governance": ("governance",),
    "roles": ("role",),
    "skills": ("skill",),
    "knowledge": ("knowledge",),
    "prompts": ("delegation contract", "prompt"),
}

# The current documents that enumerate what the common authority root owns. Each
# states the set for a different reader, and all three drifted together.
ROOT_ENUMERATIONS = (
    ".agents/governance/documentation-protocol.md",
    "docs/02.architecture/descriptions/0001-agentic-sdlc-documentation-architecture.md",
    ".agents/skills/agent-instruction-surface/SKILL.md",
)


def declared_status(path: Path) -> str:
    match = DECLARED_STATUS.search(path.read_text(encoding="utf-8"))
    return match.group(1) if match else ""


def accepted_decisions() -> dict[str, Path]:
    """Return accepted decision identifiers mapped to their own body."""

    found: dict[str, Path] = {}
    for path in sorted(DECISIONS.glob("[0-9][0-9][0-9][0-9]-*.md")):
        if declared_status(path) != "accepted":
            continue
        found[f"ADR-{path.name[:4]}"] = path
    return found


def current_authority_documents() -> list[Path]:
    """Return current Stage 01 and Stage 02 documents that may cite a decision."""

    documents: list[Path] = []
    for root in AUTHORITY_ROOTS:
        for path in sorted((ROOT / root).rglob("*.md")):
            relative = path.relative_to(ROOT).as_posix()
            if relative in INDEX_EXCLUSIONS:
                continue
            documents.append(path)
    return documents


class DecisionReachabilityTests(unittest.TestCase):
    def test_every_accepted_decision_is_named_by_current_authority(self) -> None:
        decisions = accepted_decisions()
        self.assertTrue(decisions, "no accepted decision resolved; the glob is wrong")
        documents = current_authority_documents()

        unreachable = []
        for identifier, own_body in decisions.items():
            citing = [
                path.relative_to(ROOT).as_posix()
                for path in documents
                if path != own_body and identifier in path.read_text(encoding="utf-8")
            ]
            if not citing:
                unreachable.append(identifier)

        self.assertEqual(
            [],
            unreachable,
            "an accepted decision that no current Stage 01 or Stage 02 document "
            "names is indistinguishable from one never adopted "
            "(.agents/governance/documentation-protocol.md)",
        )

    def test_a_decision_is_not_made_reachable_by_a_stage_index_alone(self) -> None:
        """The index lists every file, so it must not establish reachability."""

        for excluded in INDEX_EXCLUSIONS:
            self.assertNotIn(
                ROOT / excluded,
                current_authority_documents(),
                f"{excluded} must stay excluded or the check proves nothing",
            )


class CommonRootEnumerationTests(unittest.TestCase):
    def test_the_vocabulary_covers_every_required_package(self) -> None:
        """The mapping must track the structural check, not drift beside it."""

        from scripts.validation.runtime_scan import validate_common_authority  # noqa: F401
        import inspect

        source = inspect.getsource(validate_common_authority)
        for package in ROOT_PACKAGE_VOCABULARY:
            self.assertIn(
                f'"{package}"',
                source,
                f"{package} is no longer a required common-root entry; update the "
                "vocabulary with the check rather than beside it",
            )

    def test_every_enumeration_names_every_required_package(self) -> None:
        missing: list[str] = []
        for relative in ROOT_ENUMERATIONS:
            text = (ROOT / relative).read_text(encoding="utf-8").casefold()
            for package, terms in ROOT_PACKAGE_VOCABULARY.items():
                if not any(term in text for term in terms):
                    missing.append(f"{relative}: does not name `{package}`")

        self.assertEqual(
            [],
            missing,
            "an enumeration of what the common authority root owns fell behind "
            "the entry set the structural check enforces",
        )


if __name__ == "__main__":
    unittest.main()
