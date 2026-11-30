#!/usr/bin/env python3
"""Share the registry, fixture, and profile handles the document contract tests use."""

from __future__ import annotations


from copy import deepcopy

from dataclasses import replace

import json

from pathlib import Path

import re

import sys

import tempfile

import unittest

from unittest import mock

ROOT = Path(__file__).resolve().parents[3]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"


HARDENING_CASES_FIXTURE = (
    ROOT
    / "tests/template_contract/fixtures/document-contracts/registry-hardening-cases.json"
)

DUPLICATE_JSON_FIXTURE = (
    ROOT
    / "tests/template_contract/fixtures/document-contracts/registry-duplicate-json-key.invalid.json"
)

from scripts.lib import document_contracts as contracts  # noqa: E402

from scripts.validation import documents  # noqa: E402


def registered_target_cases(
    registry: contracts.DocumentRegistry,
) -> tuple[tuple[str, str], ...]:
    """Derive positive profile coverage directly from Registry targets."""

    return tuple(
        (profile.id, target)
        for profile in registry.profiles
        for target in profile.targets
    )
