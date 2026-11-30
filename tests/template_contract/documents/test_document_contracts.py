#!/usr/bin/env python3
"""Verify the registry, frontmatter, and document validation contracts."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest
from unittest.mock import patch

from tests.template_contract.support.document_contract_support import *  # noqa: F401,F403


class RegistryContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = contracts.load_registry(
            REGISTRY_PATH,
            repo_root=ROOT,
        )
        if cls.registry is None or diagnostics:
            raise AssertionError(diagnostics)
        cls.registry_data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))

    def load_mutation(self, mutate) -> tuple[object | None, list[contracts.Diagnostic]]:
        data = deepcopy(self.registry_data)
        mutate(data)
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".json",
            encoding="utf-8",
        ) as stream:
            json.dump(data, stream)
            stream.flush()
            return contracts.load_registry(Path(stream.name), repo_root=ROOT)

    def assert_mutated_registry_error(self, mutate, code: str) -> None:
        registry, diagnostics = self.load_mutation(mutate)
        self.assertIsNone(registry)
        self.assertIn(code, {item.code for item in diagnostics})

    def assert_unsafe_path_case_collection(
        self,
        fixture_path: Path,
        collection: str,
    ) -> None:
        cases = json.loads(fixture_path.read_text(encoding="utf-8"))
        for case in cases[collection]:
            with self.subTest(case=case["name"]):

                def mutate(data, case=case):
                    if case["field"] in {"policy_authority", "human_contract"}:
                        data[case["field"]] = case["value"]
                    elif case["field"] == "template":
                        data["profiles"][0]["template"] = case["value"]
                    else:
                        data["profiles"][0]["targets"] = [case["value"]]

                self.assert_mutated_registry_error(mutate, case["code"])

    def placeholder_shapes(self, profile) -> tuple[frozenset[str], frozenset[str]]:
        """Return the tokens a profile's form carries, and what it declares.

        Authoring comments are removed first. The native changelog's release
        provenance marker is generated output, so its two tokens remain visible
        while unrelated authoring comments stay excluded.

        Markdown forms use `{{UPPER_SNAKE_CASE}}`; provider-native forms
        use `__UPPER_SNAKE_CASE__`. Reading both grammars here keeps declaration
        coverage aligned with the template validator.
        """

        form = ROOT / profile.template
        body = form.read_text("utf-8")
        if profile.id == "common:changelog":
            body = re.sub(
                r"<!--\s*(release-source:\s*__SOURCE_OID__;\s*"
                r"previous-tag:\s*__PREVIOUS_TAG__)\s*-->",
                r"\1",
                body,
            )
        body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
        # A native token cannot span `__`, so adjacent whole-line tokens such
        # as `__A____B__` read as two tokens; any other `__..__` run, such as
        # `__FOO___` or `__FOO__BAR__`, is malformed and reported whole.
        native = r"__[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*__"
        malformed = {
            span
            for span in re.findall(r"__[A-Z][A-Z0-9_]*__", body)
            if not re.fullmatch(f"(?:{native})+", span)
        }
        present = (
            frozenset(
                re.findall(r"\{\{(?:YYYY-MM-DD|[A-Z][A-Z0-9_]*)\}\}|" + native, body)
            )
            | malformed
        )
        return present, frozenset(profile.placeholders["tokens"])

    def test_native_release_provenance_tokens_survive_authoring_comment_filter(
        self,
    ) -> None:
        profile = next(
            item for item in self.registry.profiles if item.id == "common:changelog"
        )
        form = ROOT / profile.template
        original = _Path.read_text
        injected = form.read_text(encoding="utf-8") + "\n<!-- __AUTHORING_ONLY__ -->\n"

        def read(path: _Path, *args: object, **kwargs: object) -> str:
            return injected if path == form else original(path, *args, **kwargs)

        with patch.object(_Path, "read_text", read):
            present, declared = self.placeholder_shapes(profile)
        self.assertIn("__SOURCE_OID__", present)
        self.assertIn("__PREVIOUS_TAG__", present)
        self.assertNotIn("__AUTHORING_ONLY__", present)
        self.assertEqual(present, declared)

    def test_the_reader_found_forms_and_placeholders(self) -> None:
        """Refuse to pass on an empty read.

        The case below quantifies over what this reader returns. A form set that
        resolved to nothing, or a token pattern that matched nothing, would make
        it hold against no evidence — which is how the drift it now reports
        stayed invisible: a guard that is partly inert and a corpus that is clean
        report the same zero.
        """

        profiles = self.registry.profiles
        self.assertTrue(profiles, "no profile was read")
        total = 0
        for profile in profiles:
            present, _ = self.placeholder_shapes(profile)
            total += len(present)
        self.assertGreater(total, 0, "no placeholder was read from any form")

    def test_every_placeholder_is_declared_and_every_declaration_appears(self) -> None:
        """The declaration is derived from the form, not kept beside it.

        `archive:migration` carried the Tombstone token list verbatim, so
        `<Migration Title>` left unreplaced would have shipped: the profile
        declared a token the form does not contain and did not declare the one
        it does. The three reference pack profiles declared `<Package Name>`
        while their forms use `<Audit Pack Title>` and its siblings. No document
        leaked, which is why it stayed invisible.
        """

        for profile in self.registry.profiles:
            present, declared = self.placeholder_shapes(profile)
            with self.subTest(profile=profile.id):
                self.assertEqual(
                    sorted(present - declared), [], "placeholder is not declared"
                )
                self.assertEqual(
                    sorted(declared - present), [], "declaration is in no form"
                )

    def test_a_shared_type_selector_is_a_declared_placeholder(self) -> None:
        """Multi-profile forms delegate exact selection to Registry bindings."""

        selectors = [
            profile
            for profile in self.registry.profiles
            if 'type: "{{TYPE}}"' in (ROOT / profile.template).read_text("utf-8")
        ]
        self.assertTrue(self.registry.profiles)
        for profile in self.registry.profiles:
            if profile in selectors or profile.exception_class == "native-format":
                continue
            expected = (
                profile.authored_type or f"{profile.document_type}/{profile.profile}"
            )
            with self.subTest(profile=profile.id):
                self.assertIn(
                    f'type: "{expected}"', (ROOT / profile.template).read_text("utf-8")
                )
        for profile in selectors:
            present, declared = self.placeholder_shapes(profile)
            with self.subTest(profile=profile.id):
                self.assertIn("{{TYPE}}", present)
                self.assertIn("{{TYPE}}", declared)

    def test_readme_body_checks_follow_the_profile_not_the_filename(self) -> None:
        """A governed index keeps its body contract under any filename.

        The three README body checks used to be selected by the path ending in
        `README.md`. Every profile that governed an index happened to target
        that name, so the gate and `readme.index` agreed by coincidence rather
        than by construction. This is the first case where they disagree: a
        governed index whose filename cannot be `README.md`, because GitHub
        resolves a repository README from `.github/` and a second one there
        would compete with the root index.
        """

        renamed = ".claude/surface-index.md"

        def mutate(data):
            for profile in data["profiles"]:
                if profile["id"] == "governance:readme-repository-surface":
                    profile["targets"] = [
                        renamed if target == ".claude/README.md" else target
                        for target in profile["targets"]
                    ]

        registry, diagnostics = self.load_mutation(mutate)
        self.assertEqual([], diagnostics)
        self.assertIsNotNone(registry)

        body = (ROOT / ".claude/README.md").read_text(encoding="utf-8")
        self.assertIn("| Path | Purpose |", body)
        self.assertEqual(
            [],
            contracts.validate_document(registry, path=renamed, text=body),
        )

        without_table = (
            "\n".join(
                line for line in body.splitlines() if not line.startswith("|")
            ).replace(
                "## Documents\n",
                "## Documents\n\nThe directory carries no inventory.\n",
            )
            + "\n"
        )
        codes = {
            item.code
            for item in contracts.validate_document(
                registry, path=renamed, text=without_table
            )
        }
        self.assertIn("DOC_README_DOCUMENTS_TABLE", codes)

    def test_every_index_profile_declares_the_contract_it_is_read_by(self) -> None:
        """`readme.index` is the only thing that selects the README body checks.

        Without this case the declaration could drift to false on a profile
        that still governs an index, and the checks would go silent exactly as
        the filename gate did -- reporting nothing, and saying nothing about
        having reported nothing.
        """

        indexed = [
            profile for profile in self.registry.profiles if profile.readme["index"]
        ]
        self.assertTrue(indexed, "no profile declares that it governs an index")
        for profile in indexed:
            with self.subTest(profile=profile.id):
                self.assertIn(
                    profile.readme["related_section"],
                    profile.required_sections,
                    "an index must route through the section its contract names",
                )

    def test_registry_is_the_fixture_free_profile_authority(self) -> None:
        self.assertEqual(
            set(self.registry_data["types"]),
            set(self.registry_data["family_contracts"]),
        )
        for profile in self.registry_data["profiles"]:
            with self.subTest(profile=profile["id"]):
                self.assertEqual(
                    profile["id"],
                    f"{profile['type']}:{profile['profile']}",
                )
                self.assertTrue(profile["targets"])
                self.assertNotIn("fixtures", profile)
                self.assertNotIn("target_group", profile)
                self.assertNotIn("required_companions", profile)
        self.assertNotIn(
            "script_inventory",
            self.registry_data["lifecycle_controls"]["authority"],
        )

    def test_positive_coverage_follows_a_new_profile_without_fixture_edits(
        self,
    ) -> None:
        base = next(
            profile for profile in self.registry.profiles if profile.id == "sdlc:task"
        )
        added = replace(
            base,
            id="specs:contract-note",
            profile="contract-note",
            targets=("docs/03.specs/[0-9][0-9][0-9][0-9]-*/contracts/note.md",),
        )
        mutated = replace(
            self.registry,
            profiles=(*self.registry.profiles, added),
        )

        self.assertIn(
            ("specs:contract-note", added.targets[0]),
            registered_target_cases(mutated),
        )

    def test_unknown_profile_fields_fail_closed(self) -> None:
        registry, diagnostics = self.load_mutation(
            lambda data: data["profiles"][0].__setitem__("fixtures", [])
        )

        self.assertIsNone(registry)
        self.assertIn("REG_UNKNOWN_FIELD", {item.code for item in diagnostics})

    def test_declared_section_rules_enforce_order_and_visible_substance(self) -> None:
        """Only an opted-in current profile rejects ordered empty scaffolding."""

        def opt_in(data):
            profile = next(p for p in data["profiles"] if p["id"] == "operation:guide")
            profile["section_rules"] = {"ordered": True, "substantive": True}

        registry, diagnostics = self.load_mutation(opt_in)
        self.assertEqual([], diagnostics)
        self.assertIsNotNone(registry)
        assert registry is not None
        profile = next(p for p in registry.profiles if p.id == "operation:guide")
        path = "docs/05.operations/guides/0088-sample-guide.md"
        envelope = (
            '---\ntitle: "Sample Guide"\nversion: "1.0.0"\n'
            'type: "operation/guide"\nstatus: "active"\n'
            'owner: "Fixture Owner"\nupdated: "2026-10-08"\n'
            'layer: "operations"\nartifact_id: "GDE-0088"\n---\n'
        )

        def document(bodies, order=None):
            names = order or profile.required_sections
            return (
                envelope
                + "# Guide\n\n"
                + "".join(f"## {name}\n\n{bodies[name]}\n\n" for name in names)
            )

        def codes(text):
            return {
                d.code
                for d in contracts.validate_document(registry, path=path, text=text)
            }

        substantive = {
            name: "실제 안내 문장입니다." for name in profile.required_sections
        }
        self.assertNotIn(
            "DOC_NONSUBSTANTIVE_SECTION",
            codes(document(substantive)),
        )
        swapped = list(profile.required_sections)
        swapped[0], swapped[1] = swapped[1], swapped[0]
        self.assertIn(
            "DOC_SECTION_ORDER",
            codes(document(substantive, swapped)),
        )
        archive_path = (
            "docs/98.archive/superseded/05.operations/guides/0088-sample-guide.md"
        )
        archive_bodies = {**substantive, profile.required_sections[0]: "### Subheading"}
        archive_codes = {
            d.code
            for d in contracts.validate_document(
                registry, path=archive_path, text=document(archive_bodies, swapped)
            )
        }
        self.assertFalse(
            {"DOC_SECTION_ORDER", "DOC_NONSUBSTANTIVE_SECTION"} & archive_codes
        )
        for marker in (
            "### Subheading",
            "<!-- author note -->",
            "| --- | --- |",
            "-",
            "- [ ]",
            "- [x]",
            ">",
            "[ref]: ./target.md",
            "A | B\n--- | ---",
            "{{TODO}}",
        ):
            with self.subTest(marker=marker):
                bodies = {**substantive, profile.required_sections[0]: marker}
                self.assertIn(
                    "DOC_NONSUBSTANTIVE_SECTION",
                    codes(document(bodies)),
                )
        for content in (
            "```sh\necho ready\n```",
            "| Item | Meaning |\n| --- | --- |\n| X | usable |",
            "### Subheading\n\nActual explanation.",
            "- [ ] Review the result.",
            "> Actual explanation.",
            "[Readable guide](./guide.md)",
            "- Non-applicable: owner approved because the input is absent.",
        ):
            with self.subTest(content=content):
                bodies = {**substantive, profile.required_sections[0]: content}
                self.assertNotIn(
                    "DOC_NONSUBSTANTIVE_SECTION",
                    codes(document(bodies)),
                )

    def test_section_rules_accept_only_the_two_boolean_members(self) -> None:
        for rule in (
            {"ordered": True},
            {"ordered": True, "substantive": "true"},
            {"ordered": True, "substantive": True, "minimum_words": 3},
        ):
            with self.subTest(rule=rule):

                def mutate(data):
                    profile = next(
                        p for p in data["profiles"] if p["id"] == "operation:guide"
                    )
                    profile["section_rules"] = rule

                registry, diagnostics = self.load_mutation(mutate)
                self.assertIsNone(registry)
                self.assertTrue(diagnostics)

    def test_prose_language_rejects_unregistered_value(self) -> None:
        def mutate(data):
            profile = next(p for p in data["profiles"] if p["id"] == "governance:rule")
            profile["prose_language"] = "en-only"

        registry, diagnostics = self.load_mutation(mutate)
        self.assertIsNone(registry)
        self.assertTrue(diagnostics)

    def test_repository_paths_reject_unsafe_shapes(self) -> None:
        self.assert_unsafe_path_case_collection(
            HARDENING_CASES_FIXTURE,
            "unsafe_paths",
        )

    def test_duplicate_profile_identity_fails_closed(self) -> None:
        registry, diagnostics = self.load_mutation(
            lambda data: data["profiles"].append(deepcopy(data["profiles"][0]))
        )

        self.assertIsNone(registry)
        self.assertIn("REG_DUPLICATE_PROFILE_ID", {item.code for item in diagnostics})

    def test_duplicate_json_keys_are_rejected(self) -> None:
        registry, diagnostics = contracts.load_registry_structure(
            DUPLICATE_JSON_FIXTURE
        )

        self.assertIsNone(registry)
        self.assertIn("REG_DUPLICATE_JSON_KEY", {item.code for item in diagnostics})

    def test_governed_skill_catalog_resolves_through_one_profile(self) -> None:
        relative = ".agents/skills/README.md"
        path = ROOT / relative
        parsed, diagnostics = contracts.parse_frontmatter(
            path.read_text(encoding="utf-8"),
            path=relative,
        )
        self.assertEqual([], diagnostics)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        profile, diagnostics = contracts.resolve_profile(
            self.registry,
            path=relative,
            fields=parsed.fields,
        )
        self.assertEqual([], diagnostics)
        self.assertIsNotNone(profile)
        assert profile is not None
        self.assertEqual("governance:readme-runtime-governance", profile.id)
        matching_profiles = [
            candidate.id
            for candidate in self.registry.profiles
            if any(
                contracts._posix_glob_match(target, relative)
                for target in candidate.targets
            )
        ]
        self.assertEqual([profile.id], matching_profiles)


class FrontmatterContractTests(unittest.TestCase):
    def test_flat_scalar_frontmatter_is_accepted(self) -> None:
        text = """---
title: Example
version: '1.0.0'
status: draft
---

# Example
"""

        parsed, diagnostics = contracts.parse_frontmatter(text, path="example.md")

        self.assertEqual([], diagnostics)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(("title", "version", "status"), parsed.key_order)
        self.assertEqual("1.0.0", parsed.fields["version"].value)

    def test_nested_collections_and_duplicate_keys_are_rejected(self) -> None:
        invalid_documents = {
            "nested": "---\ntitle: Example\nowner:\n  name: Agent\n---\n",
            "list": "---\ntitle: Example\ntags: [one, two]\n---\n",
            "duplicate": "---\ntitle: One\ntitle: Two\n---\n",
        }
        for case_id, text in invalid_documents.items():
            with self.subTest(case_id=case_id):
                parsed, diagnostics = contracts.parse_frontmatter(
                    text,
                    path=f"{case_id}.md",
                )
                self.assertIsNone(parsed)
                self.assertTrue(diagnostics)
                self.assertTrue(
                    all(
                        item.contract == contracts.FRONTMATTER_CONTRACT
                        for item in diagnostics
                    )
                )


class DocumentValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = contracts.load_registry(
            REGISTRY_PATH,
            repo_root=ROOT,
        )
        if cls.registry is None or diagnostics:
            raise AssertionError(diagnostics)

    def test_missing_spec_template_section_is_rejected(self) -> None:
        path = ROOT / "docs/99.templates/templates/specs/spec.template.md"
        relative = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8").replace(
            "## Failure Modes",
            "## Removed Failure Modes",
            1,
        )

        diagnostics = contracts.validate_template_asset(
            self.registry,
            path=relative,
            text=text,
        )

        self.assertIn(
            "DOC_TEMPLATE_MISSING_SECTION",
            {item.code for item in diagnostics},
        )

    def test_template_section_no_served_profile_admits_is_reported(self) -> None:
        path = ROOT / "docs/99.templates/templates/specs/spec.template.md"
        relative = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8").replace(
            "## Failure Modes",
            "## Failure Modes\n\n## Unadmitted Section",
            1,
        )

        diagnostics = contracts.validate_template_asset(
            self.registry,
            path=relative,
            text=text,
        )

        self.assertIn(
            "DOC_TEMPLATE_UNADMITTED_SECTION",
            {item.code for item in diagnostics},
        )


if __name__ == "__main__":
    unittest.main()
