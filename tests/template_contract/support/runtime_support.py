#!/usr/bin/env python3
"""Share the runtime module handles the runtime test files use."""

from __future__ import annotations

import copy
import importlib.util
import io
import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]

VALIDATOR_PATH = ROOT / "scripts/validation/runtime.py"

SPEC = importlib.util.spec_from_file_location(
    "validate_runtime_contracts", VALIDATOR_PATH
)

if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"unable to load {VALIDATOR_PATH}")

RUNTIME = importlib.util.module_from_spec(SPEC)

sys.modules[SPEC.name] = RUNTIME
SPEC.loader.exec_module(RUNTIME)

RUNTIME_CONTRACTS = RUNTIME.runtime_contracts

RUNTIME_BOUNDARIES = RUNTIME.runtime_boundaries

SKILL_QUALITY = RUNTIME.skill_quality

RUNTIME_SCAN = RUNTIME_CONTRACTS.runtime_scan

PROFILE_OWNER_PATH = ROOT / "scripts/validation/profiles.py"

PROFILE_SPEC = importlib.util.spec_from_file_location(
    "validation_profiles_runtime_contracts", PROFILE_OWNER_PATH
)

if PROFILE_SPEC is None or PROFILE_SPEC.loader is None:
    raise RuntimeError(f"unable to load {PROFILE_OWNER_PATH}")

PROFILES = importlib.util.module_from_spec(PROFILE_SPEC)

sys.modules[PROFILE_SPEC.name] = PROFILES
PROFILE_SPEC.loader.exec_module(PROFILES)
