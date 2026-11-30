#!/usr/bin/env python3
"""Share the profile owner handles and fixtures the profile tests use."""

from __future__ import annotations


import contextlib
import errno
import importlib.util
import io
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]

VALIDATION_DIR = ROOT / "scripts/validation"
TEST_ROOT = ROOT / "tests/template_contract"
SUPPORT_DIR = TEST_ROOT / "support"


PROFILE_OWNER = ROOT / "scripts/validation/profiles.py"

CLI_OWNER = ROOT / "scripts/validation/cli.py"

GLOBAL_CI = ROOT / ".github/workflows/ci-global.yml"

READINESS_OWNER = ROOT / "scripts/validation/readiness.py"

WORKSPACE_OWNER = ROOT / "scripts/validation/workspace.py"

WS = ROOT / "scripts/ws.sh"

DELIVERY_OWNER = ROOT / "scripts/validation/delivery.py"

SECURITY_OWNER = ROOT / "scripts/validation/security.py"


def load_module(path: Path, name: str) -> ModuleType:
    """Load one validator module without changing the caller's CWD."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"cannot load module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def profile_owner() -> ModuleType:
    return load_module(PROFILE_OWNER, "validation_profiles_under_test")


def cli_owner() -> ModuleType:
    validation_dir = str(PROFILE_OWNER.parent)
    added = validation_dir not in sys.path
    if added:
        sys.path.insert(0, validation_dir)
    try:
        return load_module(CLI_OWNER, "validation_cli_under_test")
    finally:
        if added:
            sys.path.remove(validation_dir)


def profile_members(profile: str) -> list[str]:
    owner = profile_owner()
    try:
        return list(owner.PROFILES[profile])
    except KeyError as error:
        raise AssertionError(f"unknown validation profile: {profile}") from error
