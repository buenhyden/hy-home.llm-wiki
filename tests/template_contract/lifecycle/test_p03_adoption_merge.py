"""The generation-six adoption boundary must be unique across merge ancestry."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.lib.spec_plan_authority import (
    ContractSelectionError,
    _adoption_parent,
    _derived_history_unadopted,
)
from tests.template_contract.lifecycle.test_p03_execution_authority import (
    _candidate_six,
    _commit,
    ROOT,
)
from tests.template_contract.support.legacy_registry import generation_four_registry


class AdoptionMergeTests(unittest.TestCase):
    def test_adoption_rejects_malformed_immediate_generation_four_parent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            registry.write_text('{"schema_version":"4.0.0"}', encoding="utf-8")
            _commit(root, "malformed old Registry")
            registry.write_text(
                _candidate_six(generation_four_registry(ROOT)), encoding="utf-8"
            )
            _commit(root, "attempted adoption")
            with self.assertRaises(ContractSelectionError) as caught:
                _adoption_parent(root, "HEAD")
            self.assertEqual("AUTH_REGISTRY_INVALID", caught.exception.code)

    def test_markerless_shallow_derived_history_is_not_proven_unadopted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            registry = source / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=source, check=True)
            _commit(source, "generation four")
            markerless = json.loads(_candidate_six(baseline))
            markerless["lifecycle_controls"].pop("spec_plan_authority_adoption")
            registry.write_text(json.dumps(markerless), encoding="utf-8")
            _commit(source, "markerless derived declaration")
            shallow = Path(directory) / "shallow"
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", source.as_uri(), str(shallow)],
                check=True,
                capture_output=True,
            )
            head = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=shallow,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            self.assertFalse(_derived_history_unadopted(shallow, head))

    def test_parallel_generation_six_adoptions_are_ambiguous(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
            _commit(root, "generation four")
            subprocess.run(["git", "branch", "right"], cwd=root, check=True)
            registry.write_text(_candidate_six(baseline), encoding="utf-8")
            (root / "left.txt").write_text("left\n", encoding="utf-8")
            _commit(root, "left adoption")
            subprocess.run(["git", "checkout", "-q", "right"], cwd=root, check=True)
            registry.write_text(_candidate_six(baseline), encoding="utf-8")
            (root / "right.txt").write_text("right\n", encoding="utf-8")
            _commit(root, "right adoption")
            subprocess.run(["git", "checkout", "-q", "main"], cwd=root, check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.test",
                    "merge",
                    "-q",
                    "--no-ff",
                    "right",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            with self.assertRaises(ContractSelectionError) as caught:
                _adoption_parent(root, "HEAD")
            self.assertEqual("AUTH_CUTOVER_AMBIGUOUS", caught.exception.code)
