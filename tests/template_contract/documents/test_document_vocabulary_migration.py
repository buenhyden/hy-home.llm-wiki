#!/usr/bin/env python3
"""Every governed document declares a normalized family and layer."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import json
import re
import unittest

from tests.template_contract.support.document_contract_support import *  # noqa: F401,F403

FAMILIES = {"archive", "common", "governance", "operation", "reference", "sdlc"}
LAYERS = {
    "requirements",
    "architecture",
    "specs",
    "operations",
    "references",
    "archive",
}
LAYERLESS_ROOTS = (".agents/", "docs/99.templates/")


class DocumentVocabularyTests(unittest.TestCase):
    def test_stage00_and_stage99_documents_declare_no_layer(self) -> None:
        """Decision D5. A `*.template.md` is a form, not a governed document:
        its frontmatter seeds a document in another stage, so it is exempt."""
        for path in sorted(
            p for base in (ROOT / "docs", ROOT / ".agents") for p in base.rglob("*.md")
        ):
            rel = path.relative_to(ROOT).as_posix()
            if not rel.startswith(LAYERLESS_ROOTS) or rel.endswith(".template.md"):
                continue
            text = path.read_text(encoding="utf-8")
            head = text.split("---", 2)[1] if text.startswith("---") else ""
            self.assertIsNone(
                re.search(r"^(?:  governance\.)?layer:", head, re.M),
                f"{rel} must not declare a layer",
            )

    def test_declared_families_and_layers_are_registered(self) -> None:
        for path in sorted(
            p for base in (ROOT / "docs", ROOT / ".agents") for p in base.rglob("*.md")
        ):
            text = path.read_text(encoding="utf-8")
            if not text.startswith("---"):
                continue
            head = text.split("---", 2)[1]
            rel = path.relative_to(ROOT)
            type_match = re.search(
                r'^(?:  governance\.)?type:\s*"?([^"\s]+)"?\s*$', head, re.M
            )
            if type_match and not type_match.group(1).startswith("{{"):
                self.assertIn(type_match.group(1).split("/")[0], FAMILIES, str(rel))
            layer_match = re.search(
                r'^(?:  governance\.)?layer:\s*"?([^"\s]+)"?\s*$', head, re.M
            )
            if layer_match and not layer_match.group(1).startswith("{{"):
                self.assertIn(layer_match.group(1), LAYERS, str(rel))


PROFILE_ID_TOKEN = re.compile(
    r"\b(?:archive|common|governance|operation|reference|sdlc"
    r"|requirements|architecture|specs|operations|content)"
    r":[a-z][a-z0-9-]*"
)


class ValidatorLiteralTests(unittest.TestCase):
    """No validator module may name a profile id the Registry does not know.

    An earlier revision listed the retired ids by hand and drifted: it was
    seeded with the *new* ids, so it demanded that every migrated module stop
    naming the very profiles it had just been migrated to. Asking the Registry
    cannot drift, and it also catches ids retired by future work rather than
    only the ones known dead when this was written.
    """

    def test_every_profile_id_named_in_a_module_resolves(self) -> None:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        live = {profile["id"] for profile in registry["profiles"]}
        roots = (ROOT / "scripts" / "lib", ROOT / "scripts" / "validation")
        named = 0
        for root in roots:
            for path in sorted(root.rglob("*.py")):
                if "__pycache__" in path.parts or path.parent.name == "tests":
                    continue
                text = path.read_text(encoding="utf-8")
                for token in sorted(set(PROFILE_ID_TOKEN.findall(text))):
                    named += 1
                    with self.subTest(module=str(path.relative_to(ROOT)), id=token):
                        self.assertIn(token, live)
        self.assertTrue(named, "no profile id found in any validator module")


class SetupScriptProfileIdTests(unittest.TestCase):
    """Bootstrap resolves profiles by id at runtime and aborts when one is gone.

    No functional test covers that path, so a rename can retire an id the
    setup scripts still name and leave bootstrap broken in silence. Assert
    instead that every profile id named anywhere under `scripts/setup/`
    resolves in the Registry.
    """

    def test_every_profile_id_named_in_setup_resolves_in_the_registry(self) -> None:
        registered = {
            profile["id"]
            for profile in json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))[
                "profiles"
            ]
        }
        setup_root = ROOT / "scripts" / "setup"
        named = {
            (path.relative_to(ROOT).as_posix(), line_number, match.group(0))
            for path in sorted(setup_root.rglob("*"))
            if path.is_file() and "__pycache__" not in path.parts
            for line_number, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1
            )
            for match in PROFILE_ID_TOKEN.finditer(line)
        }
        self.assertTrue(named, "no profile id found under scripts/setup/")
        unresolved = sorted(entry for entry in named if entry[2] not in registered)
        self.assertEqual(
            unresolved,
            [],
            "setup scripts name profile ids absent from the Registry: "
            + ", ".join(f"{rel}:{line} {token}" for rel, line, token in unresolved),
        )
