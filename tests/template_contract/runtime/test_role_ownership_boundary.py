#!/usr/bin/env python3
"""Static contract tests for ownership of a multiply-claimed path.

SPEC-0109 gave each Allowed Changes glob a single owning role. The Spec Package
container `docs/03.specs/*/` is the declared exception, because each role
enters it through the ownership slice a package assigns. SPEC-0105's shared
operations trees, which these tests were first written for, no longer exist.
What a reader still cannot recover from an unqualified claim on a
multiply-claimed path is the condition under which *this* role edits there,
and a condition that is never written is settled at edit time by whoever
arrived first.

The claim is therefore measured per bullet, not per section. Measured at
section granularity the ownership adjective in a role's `docs/03.specs/*/`
bullet leaks across and vouches for an unrelated Stage 05 claim in the bullet
above it, which admits every role and reports nothing.

These tests read the canonical bodies under `.agents/roles/`. The rendered
adapters carry a description and, for Claude, a tool allowlist, never the
ownership prose, so an unqualified claim is a canonical defect wherever it is
projected.
"""

from __future__ import annotations

import fnmatch
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CANONICAL_ROLES = ROOT / ".agents/roles"

# A claim is a backticked path expression. Prose that names a tree without
# quoting it ("assigned Stage 05 policies") is a scope sentence, not a claim,
# and is left to the reader rather than counted as one.
PATH_CLAIM = re.compile(r"`([^`]*/[^`]*)`")

# An ownership adjective binds the claim to a named concern: `Backend-owned`,
# `Reliability-owned`, `product-owned`. The hyphenated form is what every
# qualified claim in the corpus already uses.
OWNERSHIP_ADJECTIVE = re.compile(r"\b[A-Za-z]+-owned\b", re.IGNORECASE)


def canonical_role_paths() -> list[Path]:
    return sorted(
        path for path in CANONICAL_ROLES.glob("*.md") if path.name != "README.md"
    )


def role_title(role_path: Path) -> str:
    """Return the role's declared title, read from the body it governs.

    The check never carries its own list of role names. A renamed role must
    lose its qualification visibly rather than pass because a copy of the old
    name still sits in this file.
    """

    match = re.search(
        r'^title:\s*"(.+)"\s*$',
        role_path.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    if match is None:
        raise AssertionError(f"{role_path.name} declares no title")
    return match.group(1)


def allowed_changes_bullets(role_path: Path) -> list[str]:
    """Return each `Allowed Changes` bullet as one joined string.

    A bullet wraps onto indented continuation lines, so splitting on newlines
    would cut `docs/05.operations/policies/**` away from the sentence that
    qualifies it.
    """

    text = role_path.read_text(encoding="utf-8")
    match = re.search(
        r"^## Allowed Changes\n(.*?)^## ",
        text,
        flags=re.MULTILINE | re.DOTALL,
    )
    if match is None:
        raise AssertionError(f"{role_path.name} has no Allowed Changes section")

    bullets: list[str] = []
    for line in match.group(1).splitlines():
        if line.startswith("- "):
            bullets.append(line[2:].strip())
        elif line.strip() and bullets:
            bullets[-1] = f"{bullets[-1]} {line.strip()}"
    return bullets


def claims() -> list[tuple[str, str, str]]:
    """Return every `(role id, path claim, claiming bullet)` in the corpus."""

    found: list[tuple[str, str, str]] = []
    for role_path in canonical_role_paths():
        for bullet in allowed_changes_bullets(role_path):
            for path in PATH_CLAIM.findall(bullet):
                found.append((role_path.stem, path, bullet))
    return found


def multiply_claimed_paths() -> set[str]:
    """Return the paths that more than one canonical role claims."""

    owners: dict[str, set[str]] = {}
    for role_id, path, _ in claims():
        owners.setdefault(path, set()).add(role_id)
    return {path for path, roles in owners.items() if len(roles) > 1}


def qualifies(bullet: str, own_title: str, other_titles: set[str]) -> bool:
    """Report whether the bullet says under what condition this role edits.

    Two forms count. An ownership adjective binds the claim to a concern, and
    naming another canonical role states the boundary directly. Both are read
    inside the claiming bullet, so a qualification written two bullets away
    does not vouch for this one.
    """

    if OWNERSHIP_ADJECTIVE.search(bullet):
        return True
    return any(title in bullet for title in other_titles - {own_title})


class MultiplyClaimedPathTests(unittest.TestCase):
    """A path two roles claim carries its condition in each claiming bullet."""

    def test_every_multiply_claimed_path_is_qualified_in_its_own_bullet(
        self,
    ) -> None:
        titles = {path.stem: role_title(path) for path in canonical_role_paths()}
        shared = multiply_claimed_paths()

        offenders: list[str] = []
        for role_id, path, bullet in claims():
            if path not in shared:
                continue
            if qualifies(bullet, titles[role_id], set(titles.values())):
                continue
            offenders.append(f"{role_id}: `{path}` claimed without a condition")
        self.assertEqual(sorted(set(offenders)), [])

    def test_domain_readmes_have_one_expected_default_writer(self) -> None:
        for path, owner in (
            ("docs/01.requirements/README.md", "product-manager"),
            ("docs/02.architecture/README.md", "system-architect"),
            ("docs/05.operations/README.md", "ops-manager"),
        ):
            with self.subTest(path=path):
                self.assertEqual(default_writers_for(path), {owner})

    def test_security_does_not_claim_another_owners_sections(self) -> None:
        security = " ".join(
            allowed_changes_bullets(CANONICAL_ROLES / "security-engineer.md")
        )
        self.assertNotRegex(security, r"Security-owned Requirement, Architecture")

    def test_evaluations_has_one_default_writer_and_no_instruction_authority(
        self,
    ) -> None:
        evaluator = (CANONICAL_ROLES / "agent-evaluator.md").read_text()
        governance = (CANONICAL_ROLES / "governance-architect.md").read_text()
        evaluator_allowed = evaluator.split("## Allowed Changes\n", 1)[1].split(
            "## ", 1
        )[0]
        governance_prohibited = governance.split("## Prohibited Changes\n", 1)[1].split(
            "## ", 1
        )[0]
        self.assertIn("`.agents/evaluations/**`", evaluator_allowed)
        self.assertIn("`.agents/evaluations/**`", governance_prohibited)
        self.assertIn("Agent Evaluator", governance_prohibited)
        governance_allowed = governance.split("## Allowed Changes\n", 1)[1].split(
            "## ", 1
        )[0]
        self.assertIn("except the evaluation evidence subtree", governance_allowed)
        evaluation_readme = (ROOT / ".agents/evaluations/README.md").read_text()
        self.assertIn("평가", evaluation_readme)

    def test_named_file_exception_keeps_one_default_writer(self) -> None:
        activation = (ROOT / ".agents/governance/role-activation.md").read_text()
        self.assertRegex(activation, r"(?i)named file")
        self.assertRegex(activation, r"(?i)default owner")
        self.assertRegex(activation, r"(?i)temporary|bounded")


def default_writers_for(path: str) -> set[str]:
    """Resolve concrete domain README examples, including the known prose claim."""

    writers: set[str] = set()
    for role_path in canonical_role_paths():
        for bullet in allowed_changes_bullets(role_path):
            quoted = PATH_CLAIM.findall(bullet)
            if any(fnmatch.fnmatchcase(path, claim) for claim in quoted):
                writers.add(role_path.stem)
            if path.endswith("/README.md") and "document README indexes" in bullet:
                writers.add(role_path.stem)
    return writers


if __name__ == "__main__":
    unittest.main()
