#!/usr/bin/env python3
"""Require every adopted knowledge and prompt document to have a live consumer.

ADR-0020 adopts the two categories on one condition: each document names the
surface that reads it, and a document whose consumer disappears is withdrawn
rather than kept as an unused form. That condition is only real if something
checks it, because an unread form looks identical to a read one.

These tests read the consumer, not a list. Each row below names a document and
the surfaces that must reference it; the test fails when a named consumer stops
referencing the document, which is the moment the document became unused.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

KNOWLEDGE = ROOT / ".agents/knowledge"
PROMPTS = ROOT / ".agents/prompts"

# document -> the surfaces that must read it. A surface earns a row by
# containing the read, and the test below opens the surface to confirm it.
CONSUMERS: dict[str, tuple[str, ...]] = {
    ".agents/knowledge/README.md": (".agents/governance/bootstrap.md",),
    ".agents/knowledge/project-map.md": (".agents/knowledge/README.md",),
    ".agents/knowledge/glossary.md": (".agents/knowledge/README.md",),
    ".agents/prompts/README.md": (".agents/governance/bootstrap.md",),
    ".agents/prompts/scoped-task.md": (
        ".agents/skills/research-brief/SKILL.md",
        "scripts/harness/dispatch-subagent.sh",
    ),
    ".agents/prompts/agent-handoff.md": (
        ".agents/governance/memory-and-context.md",
        ".agents/skills/spec-driven-sdlc/SKILL.md",
        "scripts/harness/collect-context.sh",
    ),
    ".agents/prompts/commit-message.md": (
        ".agents/skills/git-flow-pr-policy/SKILL.md",
    ),
}


def tracked_documents(directory: Path) -> list[str]:
    return sorted(
        path.relative_to(ROOT).as_posix()
        for path in directory.glob("*.md")
        if path.is_file()
    )


def body(relative: str) -> str:
    """Return the document without its own frontmatter.

    Every governed document declares its own `status`, so a body check that
    reads the whole file reports the document's own envelope as a finding. What
    matters here is whether the body carries a lifecycle claim about something
    else.
    """

    text = (ROOT / relative).read_text(encoding="utf-8")
    if text.startswith("---\n"):
        _, _, remainder = text.partition("---\n")
        _, _, remainder = remainder.partition("---\n")
        return remainder
    return text


class ConsumerTraceTests(unittest.TestCase):
    def test_every_adopted_document_declares_a_consumer(self) -> None:
        """A document with no row is an unused form, which the ADR forbids."""

        present = set(tracked_documents(KNOWLEDGE)) | set(tracked_documents(PROMPTS))
        self.assertEqual(
            [],
            sorted(present - set(CONSUMERS)),
            "an adopted document has no declared consumer; wire it or withdraw it",
        )

    def test_every_declared_document_still_exists(self) -> None:
        """A row that outlives its document is stale, not a passing check."""

        missing = [name for name in CONSUMERS if not (ROOT / name).is_file()]
        self.assertEqual([], sorted(missing))

    def test_every_named_consumer_contains_the_read(self) -> None:
        """The consumer must reference the document, not merely be listed here."""

        offenders: list[str] = []
        for document, consumers in sorted(CONSUMERS.items()):
            basename = Path(document).name
            directory = Path(document).parent.name
            for consumer in consumers:
                path = ROOT / consumer
                if not path.is_file():
                    offenders.append(f"{consumer}: consumer file is absent")
                    continue
                text = path.read_text(encoding="utf-8")
                # A consumer may name the repository path, a link ending in the
                # owning directory and filename, or - when it sits beside the
                # document - a bare sibling link.
                candidates = [document, f"{directory}/{basename}"]
                if Path(consumer).parent == Path(document).parent:
                    candidates.append(f"./{basename}")
                if any(candidate in text for candidate in candidates):
                    continue
                offenders.append(f"{consumer}: does not read {document}")
        self.assertEqual([], offenders)

    def test_every_document_names_the_consumers_that_read_it(self) -> None:
        """The other half of the contract: the document names its readers.

        The trace above proves a consumer reads the document. It says nothing
        about the reverse, so a document could list a consumer that never reads
        it while omitting the one that does - which is exactly the state this
        case was added after finding. A reader following the document's own
        links would be sent to the wrong surface.
        """

        offenders: list[str] = []
        for document, consumers in sorted(CONSUMERS.items()):
            if Path(document).name == "README.md":
                # A package index names its members, not its readers.
                continue
            text = (ROOT / document).read_text(encoding="utf-8")
            for consumer in consumers:
                name = Path(consumer).name
                if consumer in text or name in text:
                    continue
                offenders.append(f"{document}: does not name its consumer {consumer}")
        self.assertEqual([], offenders)

    def test_a_document_names_no_surface_that_does_not_read_it(self) -> None:
        """A named Skill or script must actually read the document.

        Linking a plausible-looking Skill that never reads the contract is the
        failure mode that survived the first version of these tests.
        """

        offenders: list[str] = []
        for document in sorted(CONSUMERS):
            if Path(document).name == "README.md":
                continue
            basename = Path(document).name
            text = (ROOT / document).read_text(encoding="utf-8")
            for candidate in re.findall(r"\((\.\./skills/[^)]+SKILL\.md)\)", text):
                target = (ROOT / ".agents/prompts" / candidate).resolve()
                if not target.is_file():
                    offenders.append(f"{document}: names a missing surface {candidate}")
                    continue
                if basename not in target.read_text(encoding="utf-8"):
                    offenders.append(
                        f"{document}: names {candidate}, which does not read it"
                    )
        self.assertEqual([], offenders)

    def test_knowledge_states_no_lifecycle_status_for_another_document(self) -> None:
        """Knowledge is a map; a status here would be a second progress system."""

        offenders: list[str] = []
        for name in tracked_documents(KNOWLEDGE):
            if name.endswith("/README.md"):
                # The package index carries its own members' rows by contract.
                continue
            text = body(name)
            for token in ("status:", "| draft |", "| active |", "| completed |"):
                if token in text:
                    offenders.append(f"{name}: carries a lifecycle token {token!r}")
        self.assertEqual([], offenders)

    def test_prompts_do_not_restate_a_registered_section_list(self) -> None:
        """A prompt names a Stage 99 profile; restating its sections forks the form."""

        registry = (ROOT / "docs/99.templates/registry.json").read_text(
            encoding="utf-8"
        )
        self.assertIn('"sdlc:spec"', registry)
        offenders: list[str] = []
        for name in tracked_documents(PROMPTS):
            text = body(name)
            if "required_sections" in text or '"sdlc:' in text:
                offenders.append(f"{name}: restates Registry internals")
        self.assertEqual([], offenders)


if __name__ == "__main__":
    unittest.main()
