#!/usr/bin/env python3
"""Stage 99 registry ownership contract coverage."""

from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
import unittest

import sys

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib import document_contracts
from scripts.lib.document_contracts import (
    load_registry,
    resolve_profile,
)

REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"


class Stage99RegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry_data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))

    def test_every_registered_profile_declares_identity_and_lifecycle(self) -> None:
        for profile in self.registry_data["profiles"]:
            self.assertIn(
                profile["lifecycle_class"],
                {"authority", "execution", "evidence", "archive"},
            )
            # `identity_forms` is the optional declaration a family carries
            # when its identifier composes an owner rather than a literal
            # prefix, so a profile states either the base fields or those plus
            # the form map.
            self.assertIn(
                set(profile["stable_identity"]),
                (
                    {"kind", "keys", "path_number_source", "prefixes"},
                    {
                        "kind",
                        "keys",
                        "path_number_source",
                        "prefixes",
                        "identity_forms",
                    },
                ),
            )

    def test_governed_skill_catalog_is_registered(self) -> None:
        profile = next(
            item
            for item in self.registry_data["profiles"]
            if item["id"] == "governance:readme-runtime-governance"
        )
        self.assertIn(
            ".agents/skills/README.md",
            profile["targets"],
        )

    def test_architecture_adr_targets_use_the_shared_numbered_path_form(self) -> None:
        """ADR resolution comes from a path form, not an enumerated file list.

        The enumerated list guaranteed that only a current decision resolved
        and that a deleted body could not silently become governed again. That
        guarantee now comes from a derived check instead: SPEC-0055 made every
        Registry-indexed README validate the documents it owns, so a decision
        file with no index row fails. Enumerating the files as well made the
        Registry an inventory that had to be edited for each new decision,
        which is the shape every other governed family already avoids.
        """
        profile = next(
            item
            for item in self.registry_data["profiles"]
            if item["id"] == "sdlc:architecture-decision"
        )
        self.assertEqual(
            [
                "docs/02.architecture/decisions/[0-9][0-9][0-9][0-9]-*.md",
                "docs/98.archive/superseded/02.architecture/decisions/"
                "[0-9][0-9][0-9][0-9]-*.md",
                "docs/98.archive/retired/02.architecture/decisions/"
                "[0-9][0-9][0-9][0-9]-*.md",
            ],
            profile["targets"],
        )

    def test_a_new_decision_path_resolves_without_a_registry_edit(self) -> None:
        registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        self.assertEqual([], list(diagnostics))
        for path in (
            "docs/02.architecture/decisions/0015-provider-native-runtime-boundaries.md",
            "docs/02.architecture/decisions/0099-a-decision-no-target-enumerated.md",
        ):
            with self.subTest(path=path):
                profile, profile_diagnostics = resolve_profile(
                    registry,
                    path=path,
                    fields={"type": "sdlc/architecture-decision"},
                )
                self.assertEqual([], list(profile_diagnostics))
                self.assertIsNotNone(profile)
                self.assertEqual("sdlc:architecture-decision", profile.id)

    def test_registry_parser_carries_profile_owned_contract_data(self) -> None:
        registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)

        self.assertEqual([], diagnostics)
        self.assertIsNotNone(registry)
        assert registry is not None
        profile = next(item for item in registry.profiles if item.id == "sdlc:task")
        self.assertEqual("execution", profile.lifecycle_class)
        self.assertEqual("component", profile.stable_identity.kind)
        self.assertEqual(("artifact_id",), profile.stable_identity.keys)
        self.assertEqual("directory", profile.stable_identity.path_number_source)
        # A Task identifier composes its owning package, so it declares a form
        # instead of a literal prefix of its own.
        self.assertEqual({}, profile.stable_identity.prefixes)
        self.assertEqual(
            {"artifact_id": "SPEC-{directory_number}-TSK-{filename_number}"},
            profile.stable_identity.identity_forms,
        )
        self.assertFalse(hasattr(profile, "required_companions"))
        self.assertFalse(hasattr(profile, "fixtures"))
        self.assertFalse(hasattr(profile, "target_group"))

        adr = next(
            item
            for item in registry.profiles
            if item.id == "sdlc:architecture-decision"
        )
        self.assertIsNotNone(adr.supersession)
        assert adr.supersession is not None
        self.assertEqual("artifact_id", adr.supersession.identity_key)
        self.assertEqual("superseded", adr.supersession.superseded_status)
        self.assertEqual("superseded_by", adr.supersession.superseded_by_key)
        self.assertEqual("supersedes", adr.supersession.supersedes_key)
        self.assertEqual("sdlc:architecture-decision", adr.supersession.target_profile)
        self.assertTrue(adr.supersession.bidirectional)

    def test_identity_controls_declare_issued_high_water(self) -> None:
        registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)

        self.assertEqual([], diagnostics)
        self.assertIsNotNone(registry)
        assert registry is not None and registry.identity_controls is not None
        observed = {}
        for path in (ROOT / "docs").rglob("*.md"):
            match = re.search(
                r'^artifact_id: "([A-Z]+)-([0-9]{4})"$',
                path.read_text(encoding="utf-8"),
                re.M,
            )
            if match:
                prefix, number = match.groups()
                observed[prefix] = max(observed.get(prefix, 0), int(number))
        self.assertTrue(observed)
        for prefix, number in observed.items():
            self.assertGreaterEqual(
                registry.identity_controls.issued_high_water[prefix], number
            )

    def test_lowered_issued_high_water_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = json.loads(json.dumps(self.registry_data))
            data["identity_controls"]["issued_high_water"]["SPEC"] = 76
            path = Path(directory) / "registry.json"
            path.write_text(json.dumps(data), encoding="utf-8")

            registry, diagnostics = load_registry(path, repo_root=ROOT)

        self.assertIsNone(registry)
        self.assertIn(
            "REG_INVALID_IDENTITY_HIGH_WATER",
            {item.code for item in diagnostics},
        )

    def test_issued_high_water_rejects_unknown_and_non_positive_values(self) -> None:
        cases = {
            "unknown-prefix": lambda values: values.update({"UNKNOWN": 1}),
            "zero": lambda values: values.update({"SPEC": 0}),
            "boolean": lambda values: values.update({"SPEC": True}),
        }
        for name, mutate in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                data = json.loads(json.dumps(self.registry_data))
                mutate(data["identity_controls"]["issued_high_water"])
                path = Path(directory) / "registry.json"
                path.write_text(json.dumps(data), encoding="utf-8")

                registry, diagnostics = load_registry(path, repo_root=ROOT)

                self.assertIsNone(registry)
                self.assertIn(
                    "REG_INVALID_IDENTITY_HIGH_WATER",
                    {item.code for item in diagnostics},
                )

    def test_invalid_or_missing_profile_owned_contract_data_is_rejected(self) -> None:
        cases = (
            ("missing-lifecycle", lambda profile: profile.pop("lifecycle_class")),
            (
                "invalid-lifecycle",
                lambda profile: profile.update(lifecycle_class="invalid"),
            ),
            (
                "missing-identity-key",
                lambda profile: profile["stable_identity"].pop("keys"),
            ),
            (
                "unknown-identity-key",
                lambda profile: profile["stable_identity"].update(extra="nope"),
            ),
        )
        for name, mutate in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                data = json.loads(json.dumps(self.registry_data))
                mutate(data["profiles"][0])
                path = Path(directory) / "registry.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                registry, diagnostics = document_contracts.load_registry_structure(path)

                self.assertIsNone(registry)
                self.assertTrue(diagnostics)

    def _profile_without_supersession(self) -> str:
        """Return a profile that could declare a relation and does not.

        Naming one made these cases rot: they used
        `sdlc:architecture-description` as the stand-in until SPEC-0069 gave it
        the relation, and both then passed a registry they were written to
        refuse. The subject is derived so gaining a relation moves the case to
        another profile instead of silently voiding it.

        The subject is not required to reach `superseded`. Since SPEC-0074 only
        a profile declaring the relation does, so requiring it here left the
        cases with no subject at all; the case that needs the terminal supplies
        it instead.
        """

        relation_keys = {"supersedes", "superseded_by"}
        for profile in self.registry_data["profiles"]:
            if "supersession" in profile:
                continue
            declared = (
                set(profile.get("required_keys", ()))
                | set(profile.get("optional_keys", ()))
                | set(profile.get("forbidden_keys", ()))
                | set(profile.get("scalar_formats", {}))
            )
            if relation_keys & declared:
                continue
            return profile["id"]
        raise AssertionError("no profile can host the unsupported-relation cases")

    def test_supersession_declaration_is_closed_and_profile_scoped(self) -> None:
        cases = (
            (
                "extra-field",
                lambda profile: profile["supersession"].update(extra="nope"),
            ),
            (
                "unpaired-keys",
                lambda profile: profile["supersession"].update(
                    supersedes_key="superseded_by"
                ),
            ),
            (
                # The terminal comes with the case so the single defect under
                # test is the profile's silence about the relation keys.
                "unsupported-profile",
                lambda profile: (
                    profile["allowed_statuses"].append("superseded"),
                    profile["transitions"].update(superseded=[]),
                    profile.update(
                        supersession={
                            "identity_key": "artifact_id",
                            "superseded_status": "superseded",
                            "superseded_by_key": "superseded_by",
                            "supersedes_key": "supersedes",
                            "target_profile": profile["id"],
                            "bidirectional": True,
                        }
                    ),
                ),
            ),
        )
        for name, mutate in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                data = json.loads(json.dumps(self.registry_data))
                if name == "unsupported-profile":
                    unsupported = self._profile_without_supersession()
                    target = next(
                        profile
                        for profile in data["profiles"]
                        if profile["id"] == unsupported
                    )
                else:
                    target = next(
                        profile
                        for profile in data["profiles"]
                        if profile["id"] == "sdlc:architecture-decision"
                    )
                mutate(target)
                path = Path(directory) / "registry.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                registry, diagnostics = document_contracts.load_registry_structure(path)

                self.assertIsNone(registry)
                self.assertTrue(diagnostics)

    def test_profiles_without_supersession_cannot_advertise_relation_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = json.loads(json.dumps(self.registry_data))
            subject = self._profile_without_supersession()
            target = next(
                profile for profile in data["profiles"] if profile["id"] == subject
            )
            target["optional_keys"].append("supersedes")
            target["scalar_formats"]["supersedes"] = "stable-artifact-id"
            path = Path(directory) / "registry.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            registry, diagnostics = document_contracts.load_registry_structure(path)

            self.assertIsNone(registry)
            self.assertEqual(
                [{"profile": subject, "field": "supersession"}],
                [item.actual for item in diagnostics],
            )

    def test_registry_declares_normalized_families(self) -> None:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        self.assertEqual(
            sorted(registry["types"]),
            ["archive", "common", "governance", "operation", "reference", "sdlc"],
        )
        self.assertEqual(
            sorted(registry["family_contracts"]), sorted(registry["types"])
        )
        for profile in registry["profiles"]:
            family, _, kind = profile["id"].partition(":")
            self.assertIn(family, registry["types"], profile["id"])
            self.assertEqual(family, profile["type"], profile["id"])
            self.assertEqual(kind, profile["profile"], profile["id"])

    def test_sdlc_stage_readme_profile_is_merged_without_layer_pin(self) -> None:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        matches = [
            p for p in registry["profiles"] if p["id"] == "sdlc:readme-docs-stage"
        ]
        self.assertEqual(len(matches), 1)
        profile = matches[0]
        self.assertNotIn("layer", profile)
        self.assertEqual(
            sorted(profile["targets"]),
            [
                "docs/01.requirements/README.md",
                "docs/02.architecture/README.md",
                "docs/03.specs/README.md",
            ],
        )

    def test_stage_rooted_governance_and_template_profiles_declare_no_layer(
        self,
    ) -> None:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        for profile in registry["profiles"]:
            targets = profile["targets"]
            stage_scoped = all(
                t.startswith(".agents/") or t.startswith("docs/99.templates/")
                for t in targets
            )
            if not stage_scoped:
                continue
            self.assertNotIn("layer", profile, profile["id"])
            self.assertNotIn("layer", profile["required_keys"], profile["id"])

    def test_every_pinned_layer_value_is_in_the_closed_set(self) -> None:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        allowed_layers = {
            "requirements",
            "architecture",
            "specs",
            "operations",
            "references",
            "archive",
        }
        for profile in registry["profiles"]:
            if "layer" not in profile:
                continue
            self.assertIn(profile["layer"], allowed_layers, profile["id"])

    def test_every_profile_template_asset_exists(self) -> None:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        for profile in registry["profiles"]:
            asset = profile["template"]
            self.assertIsNotNone(asset, profile["id"])
            self.assertTrue((ROOT / asset).is_file(), f"{profile['id']} -> {asset}")

    def test_new_forms_are_registered(self) -> None:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        ids = {p["id"] for p in registry["profiles"]}
        self.assertIn("sdlc:data-model", ids)
        self.assertNotIn("governance:reference", ids)
        self.assertIn("governance:claude-skill", ids)
        self.assertIn("governance:codex-skill", ids)

    def test_template_catalog_has_exactly_one_readme(self) -> None:
        catalog = ROOT / "docs/99.templates/templates"
        readmes = sorted(
            p.relative_to(ROOT).as_posix() for p in catalog.rglob("README.md")
        )
        self.assertEqual(readmes, ["docs/99.templates/templates/README.md"])

    def test_template_package_profile_targets_only_the_root_catalog(self) -> None:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        profile = next(
            p
            for p in registry["profiles"]
            if p["id"] == "common:readme-template-package"
        )
        self.assertEqual(profile["targets"], ["docs/99.templates/templates/README.md"])


class HumanContractIdentityStatementTests(unittest.TestCase):
    """SPEC-0056: the document contract states every identifier grammar.

    The Registry is the identity authority, but it is JSON. The README it names
    as its human contract is where a person reads that contract, and it stated
    no grammar at all. A prose table can drift from the data it describes, so
    the table is derived here rather than maintained by hand: the expected rows
    come from `registry.json` at test time.
    """

    HUMAN_CONTRACT = ROOT / "docs/99.templates/README.md"
    IDENTITY_TABLE = re.compile(
        r"^\| `(?P<profile>[a-z-]+:[a-z-]+)` \| `(?P<grammar>[^`]+)` \|$",
        re.M,
    )

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry_data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        cls.text = cls.HUMAN_CONTRACT.read_text(encoding="utf-8")

    @classmethod
    def expected_rows(cls, registry_data: dict) -> dict[str, str]:
        rows: dict[str, str] = {}
        for profile in registry_data["profiles"]:
            identity = profile["stable_identity"]
            form = identity.get("identity_forms", {}).get("artifact_id")
            prefix = identity.get("prefixes", {}).get("artifact_id")
            if form is not None:
                rows[profile["id"]] = form
            elif prefix is not None:
                rows[profile["id"]] = f"{prefix}-####"
        return rows

    def stated_rows(self) -> dict[str, str]:
        return {
            match.group("profile"): match.group("grammar")
            for match in self.IDENTITY_TABLE.finditer(self.text)
        }

    def test_stable_identity_description_names_every_declared_field(self) -> None:
        for field in (
            "kind",
            "keys",
            "path_number_source",
            "prefixes",
            "identity_forms",
        ):
            with self.subTest(field=field):
                self.assertIn(f"`{field}`", self.text)

    def test_every_registered_identifier_grammar_is_stated(self) -> None:
        self.assertEqual(self.expected_rows(self.registry_data), self.stated_rows())

    def test_a_grammar_change_without_a_table_change_is_detected(self) -> None:
        mutated = json.loads(json.dumps(self.registry_data))
        task = next(item for item in mutated["profiles"] if item["id"] == "sdlc:task")
        task["stable_identity"]["identity_forms"]["artifact_id"] = (
            "{spec_id}-JOB-{filename_number}"
        )
        self.assertNotEqual(self.expected_rows(mutated), self.stated_rows())

    def test_the_registry_stays_named_as_the_authority(self) -> None:
        self.assertIn("registry.json", self.text)


class TemplateSharedValueTests(unittest.TestCase):
    """SPEC-0059: a shared template key carries one checked value."""

    @classmethod
    def setUpClass(cls) -> None:
        registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        assert registry is not None and not diagnostics
        cls.registry = registry
        cls.by_template: dict[str, list] = {}
        for profile in registry.profiles:
            cls.by_template.setdefault(profile.template, []).append(profile)

    def markdown_templates(self):
        """Yield only forms that render governed Frontmatter.

        A native-format form is provider-owned, so the shared template values
        and the governed classifier do not apply to it.
        """

        for template, profiles in sorted(self.by_template.items()):
            if not template.endswith(".template.md"):
                continue
            if any(item.exception_class == "native-format" for item in profiles):
                continue
            yield template, profiles

    def test_every_template_carries_the_shared_values(self) -> None:
        self.assertEqual(
            {
                "version": "0.1.0",
                "owner": "{{OWNER}}",
                "updated": "{{UPDATED}}",
            },
            dict(self.registry.template_defaults),
        )
        offenders: list[str] = []
        for template, profiles in self.markdown_templates():
            text = (ROOT / template).read_text(encoding="utf-8")
            parsed, diagnostics = document_contracts.parse_profile_frontmatter(
                text, path=template, profile=profiles[0], template=True
            )
            self.assertEqual([], diagnostics)
            self.assertIsNotNone(parsed)
            for key, expected in self.registry.template_defaults.items():
                scalar = parsed.fields.get(key)
                if scalar is None or scalar.value != expected:
                    offenders.append(f"{template}: {key}")
        self.assertEqual([], offenders)

    def test_every_template_projects_its_registry_profile_set(self) -> None:
        """Singleton forms pin values; shared forms expose declared selectors."""

        for template, profiles in self.markdown_templates():
            pairs = sorted(
                {
                    item.authored_type or f"{item.document_type}/{item.profile}"
                    for item in profiles
                }
            )
            expected_type = pairs[0] if len(pairs) == 1 else "{{TYPE}}"
            layers = sorted({item.layer for item in profiles if item.layer})
            expected_layer = layers[0] if len(layers) == 1 else "{{LAYER}}"
            text = (ROOT / template).read_text(encoding="utf-8")
            parsed, diagnostics = document_contracts.parse_profile_frontmatter(
                text, path=template, profile=profiles[0], template=True
            )
            with self.subTest(template=template):
                self.assertEqual([], diagnostics)
                self.assertIsNotNone(parsed)
                assert parsed is not None
                self.assertEqual(expected_type, parsed.fields["type"].value)
                if layers:
                    self.assertEqual(expected_layer, parsed.fields["layer"].value)

    def test_a_drifted_shared_value_fails_closed(self) -> None:
        template = "docs/99.templates/templates/architecture/decision.template.md"
        text = (ROOT / template).read_text(encoding="utf-8")
        seeded = text.replace('owner: "{{OWNER}}"', 'owner: "Governance Architect"', 1)
        self.assertNotEqual(text, seeded)

        diagnostics = document_contracts.validate_template_asset(
            self.registry, path=template, text=seeded
        )

        self.assertEqual(
            ["DOC_TEMPLATE_SHARED_VALUE"], [item.code for item in diagnostics]
        )

    def test_a_template_value_must_satisfy_its_scalar_format(self) -> None:
        template = "docs/99.templates/templates/architecture/decision.template.md"
        text = (ROOT / template).read_text(encoding="utf-8")
        seeded = re.sub(r'(?m)^updated: ".+"$', 'updated: "2026-02-30"', text, count=1)
        self.assertNotEqual(text, seeded)

        diagnostics = document_contracts.validate_template_asset(
            self.registry, path=template, text=seeded
        )

        self.assertEqual(
            ["DOC_TEMPLATE_SCALAR_FORMAT", "DOC_TEMPLATE_SHARED_VALUE"],
            [item.code for item in diagnostics],
        )

    def test_a_pinned_layer_is_always_a_required_layer(self) -> None:
        """Pinning implies requiring. Requiring does not imply pinning.

        Decision D4 merged the three Stage 01-03 stage-README profiles into one
        `sdlc:readme-docs-stage`, whose three targets sit in three different
        stages and therefore declare three different layers. That profile
        requires `layer` and pins none, which the earlier bi-directional form of
        this invariant forbade. The one-directional form is what the registry
        parser enforces since Task 2.
        """

        for profile in self.registry.profiles:
            with self.subTest(profile=profile.id):
                if profile.layer:
                    self.assertIn("layer", profile.required_keys)


class ContractSchemaCurrencyTests(unittest.TestCase):
    """SPEC-0059: the Stage 99 contract schemas name only governed keys."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.path = ROOT / "docs/99.templates/contracts/document-frontmatter.schema.json"
        cls.text = cls.path.read_text(encoding="utf-8")
        cls.schema = json.loads(cls.text)
        registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        assert registry is not None and not diagnostics
        cls.registry = registry

    def test_the_schema_declares_each_key_once(self) -> None:
        """A repeated JSON key silently overwrote an earlier declaration.

        The schema carried `"updated"` twice: once as the quoted-date property
        and once as `false`. `json.loads` kept the last, so the envelope
        required a key it also forbade and nothing could satisfy it.
        """

        duplicates: set[str] = set()

        def collect(pairs):
            keys = [key for key, _value in pairs]
            duplicates.update(key for key in keys if keys.count(key) > 1)
            return dict(pairs)

        json.loads(self.text, object_pairs_hook=collect)
        self.assertEqual([], sorted(duplicates))

    def test_the_governed_key_enum_matches_the_registry(self) -> None:
        self.assertEqual(
            list(self.registry.canonical_key_order),
            self.schema["$defs"]["frontmatter_key"]["enum"],
        )

    def test_every_forbidden_key_is_rejected_by_the_schema(self) -> None:
        for key in self.registry.forbidden_keys:
            if not key.isidentifier():
                continue
            with self.subTest(key=key):
                self.assertIs(False, self.schema["properties"].get(key))


if __name__ == "__main__":
    unittest.main()
