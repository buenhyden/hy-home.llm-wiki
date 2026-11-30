#!/usr/bin/env python3
"""Prove the Registry diagnostics still fire for a real break."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import copy
import dataclasses
import json
import unittest

from tests.template_contract.support.diagnostic_emission_support import (  # noqa: F401
    governed_spec_document,
    ROOT,
    Case,
    DiagnosticEmissionTestCase,
    contracts,
    loaded_registry,
)

SPEC = governed_spec_document()


def profile(payload: dict, identifier: str) -> dict:
    return next(item for item in payload["profiles"] if item["id"] == identifier)


def spec(payload: dict) -> dict:
    return profile(payload, "sdlc:spec")


def edit(mutate):
    """Return a Registry case that applies one structural break."""

    def apply(payload: dict):
        result = mutate(payload)
        return payload if result is None else result

    return apply


def _replaced(identifier: str, **changes):
    """Seed the parsed Registry, for contracts the parser refuses to load."""

    registry = loaded_registry()
    target = next(item for item in registry.profiles if item.id == identifier)
    broken = dataclasses.replace(target, **changes)
    return dataclasses.replace(
        registry,
        profiles=tuple(
            broken if item.id == identifier else item for item in registry.profiles
        ),
    )


def _semantic_codes(identifier: str, **changes) -> list[str]:
    registry = _replaced(identifier, **changes)
    return [item.code for item in contracts.validate_registry(registry, repo_root=ROOT)]


def _conditional_keys_codes() -> list[str]:
    return _semantic_codes(
        "operation:postmortem", required_keys_by_status={"not-required": ("title",)}
    )


def _invalid_profile_id_codes() -> list[str]:
    return _semantic_codes("sdlc:spec", id="Not An Id")


def _invalid_transition_codes() -> list[str]:
    return _semantic_codes("sdlc:spec", transitions={"draft": ("nowhere",)})


CASES = {
    "REG_INVALID_JSON": Case("registry", lambda payload: "{ not json"),
    "REG_DUPLICATE_JSON_KEY": Case(
        "registry", lambda payload: json.dumps(payload)[:-1] + ', "profiles": []}'
    ),
    "REG_UNKNOWN_FIELD": Case(
        "registry", edit(lambda payload: payload.update({"unregistered": 1}))
    ),
    "REG_INVALID_SHAPE": Case("registry", lambda payload: "[]"),
    "REG_INVALID_SPEC_PLAN_AUTHORITY": Case(
        "registry",
        edit(lambda payload: spec(payload)["allowed_statuses"].append("completed")),
    ),
    "REG_INVALID_LIFECYCLE_CONTROL": Case(
        "registry",
        edit(lambda payload: payload.update({"lifecycle_controls": {"authority": 1}})),
    ),
    "REG_INVALID_TOPOLOGY_CONTROL": Case(
        "registry",
        edit(
            lambda payload: payload.update({"topology_controls": {"active_roots": "x"}})
        ),
    ),
    "REG_INVALID_IDENTITY_CONTROL": Case(
        "registry",
        edit(
            lambda payload: payload.update(
                {"identity_controls": {"declaration_key": 5}}
            )
        ),
    ),
    "REG_INVALID_IDENTITY_HIGH_WATER": Case(
        "registry",
        edit(
            lambda payload: payload["identity_controls"]["issued_high_water"].update(
                {"UNKNOWN": 1}
            )
        ),
    ),
    "REG_INVALID_ARCHIVE_CONTROL": Case(
        "registry",
        edit(
            lambda payload: payload["archive_controls"]["citation"].update(
                {"require_incident_context": "yes"}
            )
        ),
    ),
    "REG_INVALID_FAMILY_CONTRACTS": Case(
        "registry",
        edit(lambda payload: payload.update({"family_contracts": {"common": 5}})),
    ),
    "REG_DUPLICATE_PROFILE_ID": Case(
        "registry",
        edit(lambda payload: payload["profiles"].append(copy.deepcopy(spec(payload)))),
    ),
    "REG_DUPLICATE_PROFILE_IDENTITY": Case(
        "registry",
        edit(lambda payload: payload["profiles"].append(copy.deepcopy(spec(payload)))),
    ),
    "REG_AMBIGUOUS_TARGET": Case(
        "registry",
        edit(lambda payload: payload["profiles"].append(copy.deepcopy(spec(payload)))),
    ),
    "REG_INVALID_PROFILE_ID": Case("codes", _invalid_profile_id_codes),
    "REG_INVALID_ENUM": Case(
        "registry",
        edit(
            lambda payload: spec(payload)["scalar_formats"].update({"layer": "bogus"})
        ),
    ),
    "REG_INVALID_TRANSITION": Case("codes", _invalid_transition_codes),
    "REG_INVALID_TARGET": Case(
        "registry",
        edit(lambda payload: spec(payload).update({"targets": ["docs/03.specs"]})),
    ),
    "REG_MISSING_TARGET": Case(
        "registry",
        edit(
            lambda payload: spec(payload).update({"targets": ["docs/absent/spec.md"]})
        ),
    ),
    "REG_UNSAFE_PATH": Case(
        "registry",
        edit(lambda payload: spec(payload).update({"template": "../outside.md"})),
    ),
    "REG_MISSING_TEMPLATE": Case(
        "registry",
        edit(
            lambda payload: spec(payload).update(
                {"template": "docs/99.templates/templates/specs/absent.template.md"}
            )
        ),
    ),
    "REG_INVALID_KEY_ORDER": Case(
        "registry",
        edit(
            lambda payload: spec(payload).update(
                {
                    "required_keys": [
                        "version",
                        "title",
                        "owner",
                        "layer",
                        "status",
                        "updated",
                        "type",
                        "artifact_id",
                    ]
                }
            )
        ),
    ),
    "REG_MISSING_AUTHORITY": Case(
        "registry",
        edit(lambda payload: payload.update({"policy_authority": "docs/absent.md"})),
    ),
    "REG_INVALID_CONDITIONAL_KEYS": Case("codes", _conditional_keys_codes),
}


class RegistryDiagnosticEmissionTests(DiagnosticEmissionTestCase):
    def test_every_registered_case_emits_its_code(self) -> None:
        self.assertTrue(CASES)
        for code, case in sorted(CASES.items()):
            with self.subTest(code=code):
                self.assert_emits(code, case)


if __name__ == "__main__":
    unittest.main()
