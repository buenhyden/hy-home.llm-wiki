#!/usr/bin/env python3
"""Prove every Registry parser rejection names the field it refused.

A parser that answers only "no" forces its caller to report a position, so this
suite pairs each rejecting branch in the parser sources with a seed that reaches
it and asserts the field path the branch reports. A branch added without a seed
is reported by the same comparison, so the coverage claim is proven rather than
declared.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib import registry_parsing as PARSING
from scripts.lib import registry_profile_parsing as PROFILE
from scripts.lib.document_contract_types import CANONICAL_KEYS
from scripts.lib.registry_profile_parsing import Rejection
from tests.template_contract.support.legacy_registry import generation_four_registry

REGISTRY = json.loads(
    (ROOT / "docs/99.templates/registry.json").read_text(encoding="utf-8")
)
LEGACY_CONTROLS = json.loads(generation_four_registry(ROOT))["lifecycle_controls"]


def registry_profile(profile_id: str) -> dict:
    """Read a live profile so a seed follows the Registry rather than a copy."""

    return next(item for item in REGISTRY["profiles"] if item["id"] == profile_id)


ADR = registry_profile("sdlc:architecture-decision")
IDENTITY = ADR["stable_identity"]
LIFECYCLE_PROFILE = REGISTRY["lifecycle_controls"]["profiles"][0]
HISTORICAL_CONTROLS = json.loads(
    (
        ROOT / "tests/template_contract/fixtures/document-contracts/registry-v3.json"
    ).read_text(encoding="utf-8")
)["lifecycle_controls"]
SUPERSESSION = ADR["supersession"]


@dataclass(frozen=True, order=True)
class Branch:
    """One rejecting return, named by the source it is written as."""

    function: str
    field: str
    expected: str


def discover_branches() -> dict[Branch, object]:
    """Return every branch that builds a rejection, read from the sources.

    The set follows the calls that construct a `Rejection` rather than a list an
    author maintains, so a branch cannot be added without appearing here. Each
    branch maps to its owning module so a seed can be pinned to the exact
    expectation that branch writes, not merely to the field it names.
    """

    found: dict[Branch, object] = {}
    for module in (PROFILE, PARSING):
        source = Path(module.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef):
                continue
            for node in ast.walk(function):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "Rejection"
                ):
                    branch = Branch(
                        function.name,
                        ast.get_source_segment(source, node.args[0]),
                        ast.get_source_segment(source, node.args[1]),
                    )
                    found[branch] = module
    return found


def merged(base: dict, **changes: object) -> dict:
    return {**base, **changes}


AUTHORITY = REGISTRY["lifecycle_controls"]["authority"]
BINDINGS = {
    "profile_id": ADR["id"],
    "identity_keys": tuple(IDENTITY["keys"]),
    "arrays": {
        "allowed_statuses": tuple(ADR["allowed_statuses"]),
        "optional_keys": tuple(ADR["optional_keys"]),
        "required_keys": tuple(ADR["required_keys"]),
        "forbidden_keys": tuple(ADR["forbidden_keys"]),
    },
    "transitions": {key: tuple(value) for key, value in ADR["transitions"].items()},
    "scalar_formats": dict(ADR["scalar_formats"]),
}
RELATION_KEY = SUPERSESSION["supersedes_key"]
OTHER_RELATION_KEY = SUPERSESSION["superseded_by_key"]


def bindings(data: dict, **overrides: object) -> Rejection | None:
    return PROFILE._reject_supersession_bindings(data, **{**BINDINGS, **overrides})


def arrays(**overrides: object) -> dict:
    return {"arrays": {**BINDINGS["arrays"], **overrides}}


CASES: dict[Branch, tuple[str, object]] = {
    Branch(
        "profile_from_data",
        '"frontmatter"',
        '"absent for native-format; agent-skill only for governance:skill"',
    ): (
        "frontmatter",
        lambda: PROFILE.profile_from_data(merged(ADR, frontmatter={"mode": "absent"})),
    ),
    Branch(
        "profile_from_data",
        '"frontmatter"',
        '"agent-skill retains the governed document contract"',
    ): (
        "frontmatter",
        lambda: PROFILE.profile_from_data(
            merged(
                registry_profile("governance:skill"),
                frontmatter={"mode": "agent-skill"},
                exception_class="native-format",
            )
        ),
    ),
    Branch(
        "profile_from_data", "field", '"unique statuses declared in allowed_statuses"'
    ): (
        "current_allowed_statuses",
        lambda: PROFILE.profile_from_data(
            merged(ADR, current_allowed_statuses=["draft", "draft"])
        ),
    ),
    Branch(
        "profile_from_data",
        '"current_allowed_statuses"',
        '"supersession profile declaration"',
    ): (
        "current_allowed_statuses",
        lambda: PROFILE.profile_from_data(
            merged(
                registry_profile("common:readme-root"),
                current_allowed_statuses=["active"],
            )
        ),
    ),
    Branch("_reject_identity_forms", "field", '"object"'): (
        "stable_identity.identity_forms",
        lambda: PROFILE._reject_identity_forms((), None),
    ),
    Branch(
        "_reject_identity_forms", "field", '"keys declared by stable_identity.keys"'
    ): (
        "stable_identity.identity_forms",
        lambda: PROFILE._reject_identity_forms((), {"artifact_id": "x"}),
    ),
    Branch("_reject_identity_forms", "field", '"non-empty string form"'): (
        "stable_identity.identity_forms",
        lambda: PROFILE._reject_identity_forms(("artifact_id",), {"artifact_id": ""}),
    ),
    Branch(
        "_reject_identity_forms",
        "field",
        'f"tokens drawn from {sorted(IDENTITY_FORM_TOKENS)}"',
    ): (
        "stable_identity.identity_forms",
        lambda: PROFILE._reject_identity_forms(
            ("artifact_id",), {"artifact_id": "{invented}"}
        ),
    ),
    Branch("_reject_profile_scalars", '"authored_type"', '"family/kind string"'): (
        "authored_type",
        lambda: PROFILE._reject_profile_scalars(merged(ADR, authored_type="invalid")),
    ),
    Branch(
        "_reject_profile_scalars",
        '"lifecycle_class"',
        'f"one of {sorted(LIFECYCLE_CLASSES)}"',
    ): (
        "lifecycle_class",
        lambda: PROFILE._reject_profile_scalars(
            merged(ADR, lifecycle_class="invented")
        ),
    ),
    Branch(
        "_reject_profile_scalars",
        '"retention_mode"',
        'f"one of {sorted(RETENTION_MODES)}"',
    ): (
        "retention_mode",
        lambda: PROFILE._reject_profile_scalars(merged(ADR, retention_mode="invented")),
    ),
    Branch(
        "_reject_profile_scalars",
        '"prose_language"',
        'f"one of {sorted(PROSE_LANGUAGES)}"',
    ): (
        "prose_language",
        lambda: PROFILE._reject_profile_scalars(merged(ADR, prose_language="invented")),
    ),
    Branch(
        "_profile_section_rules",
        '"section_rules"',
        '"ordered and substantive boolean fields"',
    ): (
        "section_rules",
        lambda: PROFILE._profile_section_rules({"section_rules": {"ordered": True}}),
    ),
    Branch("_reject_profile_scalars", "field", '"string"'): (
        "id",
        lambda: PROFILE._reject_profile_scalars({}),
    ),
    Branch("_profile_arrays", "field", '"array of strings"'): (
        "targets",
        lambda: PROFILE._profile_arrays({}),
    ),
    Branch(
        "_profile_scalar_formats",
        '"scalar_formats"',
        '"object of string keys to string formats"',
    ): (
        "scalar_formats",
        lambda: PROFILE._profile_scalar_formats({"scalar_formats": {"version": 5}}),
    ),
    Branch("_profile_transitions", '"transitions"', '"object"'): (
        "transitions",
        lambda: PROFILE._profile_transitions({"transitions": []}),
    ),
    Branch(
        "_profile_transitions",
        '"transitions"',
        '"string status keys to arrays of statuses"',
    ): (
        "transitions",
        lambda: PROFILE._profile_transitions({"transitions": {"draft": "review"}}),
    ),
    Branch("_profile_conditional_keys", '"required_keys_by_status"', '"object"'): (
        "required_keys_by_status",
        lambda: PROFILE._profile_conditional_keys({"required_keys_by_status": []}),
    ),
    Branch(
        "_profile_conditional_keys",
        '"required_keys_by_status"',
        '"string status keys to non-empty arrays of distinct keys"',
    ): (
        "required_keys_by_status",
        lambda: PROFILE._profile_conditional_keys(
            {"required_keys_by_status": {"draft": []}}
        ),
    ),
}


def identity(**overrides: object) -> dict:
    return {"stable_identity": merged(IDENTITY, **overrides)}


CASES.update(
    {
        Branch("_profile_stable_identity", '"stable_identity"', '"object"'): (
            "stable_identity",
            lambda: PROFILE._profile_stable_identity({"stable_identity": []}),
        ),
        Branch(
            "_profile_stable_identity",
            '"stable_identity"',
            'f"fields {sorted(STABLE_IDENTITY_FIELDS)}"',
        ): (
            "stable_identity",
            lambda: PROFILE._profile_stable_identity(identity(unregistered=1)),
        ),
        Branch("_profile_stable_identity", '"stable_identity.kind"', '"string"'): (
            "stable_identity.kind",
            lambda: PROFILE._profile_stable_identity(identity(kind=1)),
        ),
        Branch(
            "_profile_stable_identity",
            '"stable_identity.path_number_source"',
            '"string"',
        ): (
            "stable_identity.path_number_source",
            lambda: PROFILE._profile_stable_identity(identity(path_number_source=1)),
        ),
        Branch(
            "_profile_stable_identity", '"stable_identity.keys"', '"array of strings"'
        ): (
            "stable_identity.keys",
            lambda: PROFILE._profile_stable_identity(identity(keys="artifact_id")),
        ),
        Branch(
            "_profile_stable_identity", '"stable_identity.keys"', '"distinct keys"'
        ): (
            "stable_identity.keys",
            lambda: PROFILE._profile_stable_identity(
                identity(keys=[*IDENTITY["keys"], *IDENTITY["keys"]])
            ),
        ),
        Branch(
            "_profile_stable_identity",
            '"stable_identity.keys"',
            'f"subset of {sorted(STABLE_IDENTITY_KEYS)}"',
        ): (
            "stable_identity.keys",
            lambda: PROFILE._profile_stable_identity(identity(keys=["unregistered"])),
        ),
        Branch(
            "_profile_stable_identity",
            '"stable_identity.prefixes"',
            '"an uppercase prefix for every declared key without a form"',
        ): (
            "stable_identity.prefixes",
            lambda: PROFILE._profile_stable_identity(identity(prefixes={})),
        ),
        Branch(
            "_profile_stable_identity",
            '"stable_identity.kind"',
            'f"one of {sorted(STABLE_IDENTITY_KINDS)}"',
        ): (
            "stable_identity.kind",
            lambda: PROFILE._profile_stable_identity(identity(kind="invented")),
        ),
        Branch(
            "_profile_stable_identity",
            '"stable_identity.path_number_source"',
            'f"one of {sorted(PATH_NUMBER_SOURCES)}"',
        ): (
            "stable_identity.path_number_source",
            lambda: PROFILE._profile_stable_identity(
                identity(path_number_source="invented")
            ),
        ),
    }
)


CASES.update(
    {
        Branch("_reject_layer", '"layer"', '"string"'): (
            "layer",
            lambda: PROFILE._reject_layer(None, ()),
        ),
        Branch(
            "_reject_layer",
            '"layer"',
            '"a value only when required_keys declares `layer`"',
        ): (
            "layer",
            lambda: PROFILE._reject_layer("area", ()),
        ),
        Branch("_reject_readme", '"readme"', '"object"'): (
            "readme",
            lambda: PROFILE._reject_readme([]),
        ),
        Branch("_reject_readme", '"readme"', 'f"fields {sorted(README_FIELDS)}"'): (
            "readme",
            lambda: PROFILE._reject_readme({"documents_table": False}),
        ),
        Branch("_reject_readme", '"readme.documents_table"', '"boolean"'): (
            "readme.documents_table",
            lambda: PROFILE._reject_readme(merged(ADR["readme"], documents_table="no")),
        ),
        Branch("_reject_readme", '"readme.index"', '"boolean"'): (
            "readme.index",
            lambda: PROFILE._reject_readme(merged(ADR["readme"], index="yes")),
        ),
        Branch("_reject_readme", '"readme.related_section"', '"string"'): (
            "readme.related_section",
            lambda: PROFILE._reject_readme(merged(ADR["readme"], related_section=1)),
        ),
        Branch("_reject_placeholders", '"placeholders"', '"object"'): (
            "placeholders",
            lambda: PROFILE._reject_placeholders([]),
        ),
        Branch(
            "_reject_placeholders",
            '"placeholders"',
            'f"fields {sorted(PLACEHOLDER_FIELDS)}"',
        ): (
            "placeholders",
            lambda: PROFILE._reject_placeholders({"tokens": []}),
        ),
        Branch("_reject_placeholders", '"placeholders.tokens"', '"array of strings"'): (
            "placeholders.tokens",
            lambda: PROFILE._reject_placeholders(
                merged(ADR["placeholders"], tokens="one")
            ),
        ),
        Branch(
            "_reject_placeholders",
            '"placeholders.reject_authoring_comments"',
            '"boolean"',
        ): (
            "placeholders.reject_authoring_comments",
            lambda: PROFILE._reject_placeholders(
                merged(ADR["placeholders"], reject_authoring_comments="yes")
            ),
        ),
        Branch(
            "_reject_conditional_relations",
            "field",
            '"statuses drawn from allowed_statuses"',
        ): (
            "required_keys_by_status",
            lambda: PROFILE._reject_conditional_relations(
                {"invented": ("title",)}, ("draft",), ("title",)
            ),
        ),
        Branch(
            "_reject_conditional_relations",
            "field",
            '"statuses in allowed_statuses order"',
        ): (
            "required_keys_by_status",
            lambda: PROFILE._reject_conditional_relations(
                {"review": ("title",), "draft": ("title",)},
                ("draft", "review"),
                ("title",),
            ),
        ),
        Branch(
            "_reject_conditional_relations", "field", '"keys drawn from optional_keys"'
        ): (
            "required_keys_by_status",
            lambda: PROFILE._reject_conditional_relations(
                {"draft": ("unregistered",)}, ("draft",), ("title",)
            ),
        ),
        Branch("_reject_conditional_relations", "field", '"keys in canonical order"'): (
            "required_keys_by_status",
            lambda: PROFILE._reject_conditional_relations(
                {"draft": (CANONICAL_KEYS[1], CANONICAL_KEYS[0])},
                ("draft",),
                CANONICAL_KEYS[:2],
            ),
        ),
    }
)

CASES.update(
    {
        Branch("_reject_supersession_shape", '"supersession"', '"object"'): (
            "supersession",
            lambda: PROFILE._reject_supersession_shape([]),
        ),
        Branch(
            "_reject_supersession_shape",
            '"supersession"',
            'f"fields {sorted(SUPERSESSION_FIELDS)}"',
        ): (
            "supersession",
            lambda: PROFILE._reject_supersession_shape(
                merged(SUPERSESSION, unregistered=1)
            ),
        ),
        Branch(
            "_reject_supersession_shape", '"supersession.bidirectional"', '"true"'
        ): (
            "supersession.bidirectional",
            lambda: PROFILE._reject_supersession_shape(
                merged(SUPERSESSION, bidirectional=False)
            ),
        ),
        Branch("_reject_supersession_shape", 'f"supersession.{field}"', '"string"'): (
            "supersession.identity_key",
            lambda: PROFILE._reject_supersession_shape(
                merged(SUPERSESSION, identity_key=1)
            ),
        ),
        Branch(
            "_reject_supersession_bindings",
            '"supersession.identity_key"',
            '"a key declared by stable_identity.keys"',
        ): (
            "supersession.identity_key",
            lambda: bindings(merged(SUPERSESSION, identity_key="unregistered")),
        ),
        Branch(
            "_reject_supersession_bindings",
            '"supersession.superseded_status"',
            '"a status in allowed_statuses"',
        ): (
            "supersession.superseded_status",
            lambda: bindings(merged(SUPERSESSION, superseded_status="invented")),
        ),
        Branch(
            "_reject_supersession_bindings",
            '"supersession.superseded_status"',
            '"a terminal status in transitions"',
        ): (
            "supersession.superseded_status",
            lambda: bindings(
                merged(
                    SUPERSESSION,
                    superseded_status=next(
                        status
                        for status, onward in ADR["transitions"].items()
                        if onward
                    ),
                )
            ),
        ),
        Branch(
            "_reject_supersession_bindings",
            '"supersession.supersedes_key"',
            '"a key distinct from superseded_by_key"',
        ): (
            "supersession.supersedes_key",
            lambda: bindings(
                merged(SUPERSESSION, supersedes_key=SUPERSESSION["superseded_by_key"])
            ),
        ),
        Branch(
            "_reject_supersession_bindings",
            '"supersession"',
            '"relation keys declared by optional_keys"',
        ): (
            "supersession",
            lambda: bindings(SUPERSESSION, **arrays(optional_keys=())),
        ),
        Branch(
            "_reject_supersession_bindings",
            '"supersession"',
            '"relation keys absent from forbidden_keys"',
        ): (
            "supersession",
            lambda: bindings(
                SUPERSESSION, **arrays(forbidden_keys=(OTHER_RELATION_KEY,))
            ),
        ),
        Branch(
            "_reject_supersession_bindings",
            '"supersession"',
            '"typed relation arrays or stable-artifact-id scalar format"',
        ): (
            "supersession",
            lambda: bindings(SUPERSESSION, scalar_formats={RELATION_KEY: "date"}),
        ),
        Branch(
            "_reject_supersession_bindings",
            '"supersession.target_profile"',
            '"this profile\'s own id"',
        ): (
            "supersession.target_profile",
            lambda: bindings(merged(SUPERSESSION, target_profile="other:profile")),
        ),
        Branch(
            "_reject_supersession_bindings",
            '"supersession"',
            'f"relation keys {sorted(SUPERSESSION_METADATA_KEYS)}"',
        ): (
            "supersession",
            lambda: bindings(
                merged(SUPERSESSION, superseded_by_key="a", supersedes_key="b"),
                scalar_formats={"a": "stable-artifact-id", "b": "stable-artifact-id"},
                **arrays(optional_keys=("a", "b")),
            ),
        ),
        Branch(
            "_reject_supersession_bindings",
            '"required_keys"',
            '"no supersession relation key"',
        ): (
            "required_keys",
            lambda: bindings(SUPERSESSION, **arrays(required_keys=(RELATION_KEY,))),
        ),
        Branch(
            "_profile_supersession",
            '"supersession"',
            '"a declaration whenever a supersession relation key is used"',
        ): (
            "supersession",
            lambda: PROFILE._profile_supersession(
                {},
                identity_keys=BINDINGS["identity_keys"],
                arrays=BINDINGS["arrays"],
                transitions=BINDINGS["transitions"],
                scalar_formats={},
            ),
        ),
    }
)

CASES.update(
    {
        Branch(
            "_lifecycle_control_profile",
            "field",
            'f"fields {sorted(LIFECYCLE_PROFILE_CONTROL_FIELDS)}"',
        ): (
            "profiles[0]",
            lambda: PARSING._lifecycle_control_profile({}, field="profiles[0]"),
        ),
        Branch("_lifecycle_control_profile", 'f"{field}.profile_id"', '"string"'): (
            "profiles[0].profile_id",
            lambda: PARSING._lifecycle_control_profile(
                merged(LIFECYCLE_PROFILE, profile_id=1), field="profiles[0]"
            ),
        ),
        Branch(
            "_lifecycle_control_profile",
            'f"{field}.wip_statuses"',
            '"array of strings"',
        ): (
            "profiles[0].wip_statuses",
            lambda: PARSING._lifecycle_control_profile(
                merged(LIFECYCLE_PROFILE, wip_statuses="draft"), field="profiles[0]"
            ),
        ),
        Branch(
            "_lifecycle_control_profile",
            'f"{field}.identity"',
            'f"one of {sorted(LIFECYCLE_CONTROL_IDENTITIES)}"',
        ): (
            "profiles[0].identity",
            lambda: PARSING._lifecycle_control_profile(
                merged(LIFECYCLE_PROFILE, identity="invented"), field="profiles[0]"
            ),
        ),
        Branch("_lifecycle_control_profile", 'f"{field}.limit"', '"integer"'): (
            "profiles[0].limit",
            lambda: PARSING._lifecycle_control_profile(
                merged(LIFECYCLE_PROFILE, limit=True), field="profiles[0]"
            ),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            '""',
            'f"fields {sorted(expected_fields)}"',
        ): (
            "",
            lambda: PARSING._lifecycle_controls_from_data([], schema_version="3.0.0"),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            '"authority"',
            'f"fields {sorted(AUTHORITY_CONTROL_FIELDS)}"',
        ): (
            "authority",
            lambda: PARSING._lifecycle_controls_from_data(
                {"authority": [], "profiles": []}
            ),
        ),
        Branch("_lifecycle_controls_from_data", '"profiles"', '"array"'): (
            "profiles",
            lambda: PARSING._lifecycle_controls_from_data(
                {"authority": AUTHORITY, "profiles": {}}
            ),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            'f"authority.{field}"',
            '"array of strings"',
        ): (
            "authority.decision_profiles",
            lambda: PARSING._lifecycle_controls_from_data(
                {
                    "authority": merged(AUTHORITY, decision_profiles="one"),
                    "profiles": [],
                }
            ),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            '"previous_generation"',
            '"schema_version, cutover, aliases"',
        ): (
            "previous_generation",
            lambda: PARSING._lifecycle_controls_from_data(
                merged(HISTORICAL_CONTROLS, previous_generation={}),
                schema_version="3.0.0",
            ),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            '"previous_generation"',
            '"supported historical generation and Git-derived cutover"',
        ): (
            "previous_generation",
            lambda: PARSING._lifecycle_controls_from_data(
                merged(
                    HISTORICAL_CONTROLS,
                    previous_generation=merged(
                        HISTORICAL_CONTROLS["previous_generation"],
                        cutover="unregistered",
                    ),
                ),
                schema_version="3.0.0",
            ),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            '"previous_generation.aliases"',
            '"array of profile_id/from/to strings"',
        ): (
            "previous_generation.aliases",
            lambda: PARSING._lifecycle_controls_from_data(
                merged(
                    HISTORICAL_CONTROLS,
                    previous_generation=merged(
                        HISTORICAL_CONTROLS["previous_generation"],
                        aliases=[{"profile_id": "sdlc:spec", "from": "review"}],
                    ),
                ),
                schema_version="3.0.0",
            ),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            '"authorization"',
            '"task_profile, heading, columns, key"',
        ): (
            "authorization",
            lambda: PARSING._lifecycle_controls_from_data(
                merged(HISTORICAL_CONTROLS, authorization={}),
                schema_version="3.0.0",
            ),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            '"authorization"',
            '"non-empty task_profile, heading, key"',
        ): (
            "authorization",
            lambda: PARSING._lifecycle_controls_from_data(
                merged(
                    HISTORICAL_CONTROLS,
                    authorization=merged(
                        HISTORICAL_CONTROLS["authorization"],
                        heading="",
                    ),
                ),
                schema_version="3.0.0",
            ),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            '"authorization.columns"',
            '"non-empty unique string array"',
        ): (
            "authorization.columns",
            lambda: PARSING._lifecycle_controls_from_data(
                merged(
                    HISTORICAL_CONTROLS,
                    authorization=merged(
                        HISTORICAL_CONTROLS["authorization"],
                        columns=[],
                    ),
                ),
                schema_version="3.0.0",
            ),
        ),
    }
)

CASES.update(
    {
        Branch(
            "_lifecycle_controls_from_data",
            '"spec_plan_authority_adoption"',
            '"exact generation-4 to generation-6 Git-derived marker"',
        ): (
            "spec_plan_authority_adoption",
            lambda: PARSING._lifecycle_controls_from_data(
                merged(
                    REGISTRY["lifecycle_controls"],
                    spec_plan_authority_adoption={"from_schema_version": "5.0.0"},
                ),
                schema_version="6.0.0",
            ),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            '"document_contract_cutover"',
            '"Registry 3 to 4 Git-derived cutover"',
        ): (
            "document_contract_cutover",
            lambda: PARSING._lifecycle_controls_from_data(
                merged(LEGACY_CONTROLS, document_contract_cutover={}),
                schema_version="4.0.0",
            ),
        ),
        Branch(
            "_lifecycle_controls_from_data",
            '"document_contract_cutover.transitions"',
            '"array of path/profile_id/from/to strings"',
        ): (
            "document_contract_cutover.transitions",
            lambda: PARSING._lifecycle_controls_from_data(
                merged(
                    LEGACY_CONTROLS,
                    document_contract_cutover=merged(
                        LEGACY_CONTROLS["document_contract_cutover"],
                        transitions=[{"path": "docs/spec.md"}],
                    ),
                ),
                schema_version="4.0.0",
            ),
        ),
    }
)


class RegistryRejectionBranchTests(unittest.TestCase):
    """Every rejecting branch is reached by a seed that names its field."""

    def setUp(self) -> None:
        self.branches = discover_branches()

    def test_every_discovered_branch_has_a_seeded_case(self) -> None:
        self.assertEqual(sorted(self.branches), sorted(CASES))

    def test_a_new_branch_without_a_case_is_reported(self) -> None:
        """The completeness claim is proven, not assumed."""
        seeded = set(self.branches)
        seeded.add(Branch("_seeded_helper", '"seeded_field"', '"seeded expectation"'))
        self.assertEqual(
            [Branch("_seeded_helper", '"seeded_field"', '"seeded expectation"')],
            sorted(seeded - set(CASES)),
        )

    def test_every_case_reaches_its_own_branch(self) -> None:
        """A seed must reach the branch it claims, not one that reads alike.

        Three branches report `stable_identity.keys` and four report
        `supersession`, so asserting the field alone would let a seed drift onto
        a neighbour and keep passing. The branch also writes its expectation, so
        the case is pinned by resolving that expression in the owning module.
        """
        for branch, (field, seed) in sorted(CASES.items()):
            with self.subTest(branch=branch):
                rejection = seed()
                self.assertIsInstance(rejection, Rejection, branch)
                self.assertEqual(field, rejection.field)
                expected = eval(  # noqa: S307 - the module's own source expression
                    compile(branch.expected, "<branch>", "eval"),
                    {
                        **vars(self.branches[branch]),
                        "expected_fields": PARSING.LIFECYCLE_CONTROL_FIELDS
                        | {"previous_generation", "authorization"},
                    },
                )
                self.assertEqual(expected, rejection.expected)

    def test_a_valid_supersession_binding_is_accepted(self) -> None:
        """The bindings seeds break one rule each, so the base must pass."""
        self.assertIsNone(bindings(SUPERSESSION))

    def test_parser_function_names_do_not_collide(self) -> None:
        """A branch is keyed by its function, so two modules may not share one."""
        names = [
            node.name
            for module in (PROFILE, PARSING)
            for node in ast.parse(
                Path(module.__file__).read_text(encoding="utf-8")
            ).body
            if isinstance(node, ast.FunctionDef)
        ]
        self.assertEqual(sorted(set(names)), sorted(names))


if __name__ == "__main__":
    unittest.main()
