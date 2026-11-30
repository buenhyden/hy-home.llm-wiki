#!/usr/bin/env python3
"""Verify the reserved transition vocabulary and its exact allowlist."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.governance_support import *  # noqa: F401,F403


class TransitionVocabularyTests(GovernanceRuntimeContractTestsBase):
    def test_automated_surfaces_reserve_transition_vocabulary(self) -> None:
        self.assertEqual((), reserved_transition_vocabulary_findings())

    def test_gate_sentence_view_preserves_markdown_offsets(self) -> None:
        text = "tools/check.py automates\nScope Gate.\n\nNext paragraph."
        view = gate_sentence_scan_view(text)
        self.assertEqual(len(text), len(view))
        self.assertEqual(text.index("Scope"), view.index("Scope"))
        self.assertIn("automates Scope Gate", view)
        self.assertIn("\n\n", view)

    def test_transition_vocabulary_uses_an_exact_occurrence_allowlist(self) -> None:
        allowed = {
            "docs/00.agent-governance/policy.md": (
                "Scope Gate; Authorization Gate; Integration Gate.\n"
                "SCOPE_GATE AUTHORIZATION_GATE INTEGRATION_GATE\n"
                "Checks and hooks are not SDLC Gates.\n"
                "See [SDLC Gates](./policies/sdlc-gates.md).\n"
            ),
            CANONICAL_GATE_OWNER: (
                "# SDLC Gates\n"
                "| Gate | Transition | Entry criteria | Exit evidence |\n"
                "`gate`: one transition in the table above\n"
            ),
            "scripts/noise.py": "aggregate propagate investigate\n",
            "scripts/sentence-boundary.py": (
                "Automated deployment ended. Scope Gate remains canonical.\n"
            ),
            "scripts/directional.py": (
                "Scope Gate requires validation evidence.\n"
                "Scope Gate requires machine-readable evidence.\n"
                "Scope Gate records CI evidence.\n"
                "Authorization Gate records workflow evidence.\n"
                "Authorization Gate requires security review.\n"
                "Integration Gate records coverage evidence.\n"
            ),
            "scripts/direct-negatives.py": (
                "Scope Gate is not automated.\n"
                "Scope\n Gate is not automated.\n"
                "Authorization Gate is not automated.\n"
                "Authorization Gate\nis not automated.\n"
                "Integration Gate is not automated.\n"
            ),
            "scripts/paragraph-boundary.md": (
                "Automated checks run separately.\n\nScope Gate records evidence.\n"
            ),
            "scripts/scripture.py": "Scripture explains Scope Gate.\n",
            "scripts/scriptural.py": (
                "Scriptural guidance describes Authorization Gate.\n"
            ),
            "scripts/scriptwriter.py": ("A scriptwriter explains Integration Gate.\n"),
            "scripts/program.py": "Program guidance describes Scope Gate.\n",
            "scripts/programming.py": (
                "Programming guidance describes Integration Gate.\n"
            ),
        }
        rejected = {
            ".claude/settings.md": "validation gate\n",
            ".codex/policy.toml": "validation-gate = true\n",
            "scripts/snake-reverse.py": "GATE_VALIDATION = True\n",
            "scripts/camel-suffix.py": "validationGate = True\n",
            "scripts/camel-prefix.py": "GateValidation = True\n",
            "scripts/pascal-suffix.py": "ValidationGate = True\n",
            "scripts/reversed.py": "label = 'gate for validation'\n",
            "scripts/automated.py": "label = 'automated gate'\n",
            "scripts/automated-title.py": "label = 'automated SDLC Gates'\n",
            "scripts/automated-scope.py": "label = 'Automated Scope Gate'\n",
            "scripts/soft-validation.md": "Validation\nScope Gate\n",
            "scripts/soft-automated.md": "Automated\nScope Gate\n",
            "scripts/soft-suffix.md": "Scope Gate\nis automated.\n",
            "scripts/decorated-automated-scope.md": "Automated **Scope Gate**\n",
            "scripts/colon-automated-scope.md": "Automated: Scope Gate\n",
            "scripts/code-automated-scope.md": "`Automated` Scope Gate\n",
            "scripts/hyphen-automated-scope.md": "Automated-Scope Gate\n",
            "scripts/deployment-automated-scope.md": (
                "Automated deployment Scope Gate\n"
            ),
            "scripts/automatic-authorization.py": (
                "label = 'Automatic Authorization Gate'\n"
            ),
            "scripts/programmatic-integration.py": (
                "label = 'Programmatic Integration Gate'\n"
            ),
            "scripts/auto-adverb.py": "Automatically Scope Gate\n",
            "scripts/prog-adverb.py": "Programmatically Authorization Gate\n",
            "scripts/automation.py": "Automation Scope Gate\n",
            "scripts/automates.py": "Automates Scope Gate\n",
            "scripts/automate.py": "Systems automate Scope Gate\n",
            "scripts/automating.py": "Automating Scope Gate\n",
            "scripts/automations.py": "Automations Scope Gate\n",
            "scripts/automation-related.py": (
                "Automation-related Scope Gate behavior.\n"
            ),
            "scripts/programmed.py": "A programmed Scope Gate controls release.\n",
            "scripts/script.py": "Script Scope Gate\n",
            "scripts/scripts.py": "Scope Gate uses scripts\n",
            "scripts/scripted.py": "Scripted Scope Gate\n",
            "scripts/scripting.py": "Scripting Scope Gate\n",
            "scripts/long-prefix.py": "Automated continuous deployment pipeline Scope Gate\n",
            "scripts/decorated.md": "`Automatically`: **Scope Gate**\n",
            "scripts/punctuated.md": "Programmatically—Authorization Gate\n",
            "scripts/owner.py": "Stage 00 owns validation gates.\n",
            "scripts/semicolon.py": (
                "Checks are not release mechanisms; validation gates are required.\n"
            ),
            "scripts/mixed.py": "Scope Gate and validation gate\n",
            "scripts/suffix-automated.py": "Scope Gate is automated.\n",
            "scripts/suffix-automates.py": "Authorization Gate automates release.\n",
            "scripts/suffix-scripting.py": "Integration Gate uses scripting.\n",
            "scripts/validation-scope.py": "Validation Scope Gate\n",
            "scripts/security-authorization.py": "Security Authorization Gate\n",
            "scripts/coverage-integration.py": "Coverage Integration Gate\n",
            "scripts/linked-suffix.py": (
                "[Scope Gate](https://example.test/v1.0) is automated.\n"
            ),
            "scripts/version-prefix.py": (
                "Release v1.0 automates Authorization Gate.\n"
            ),
            "scripts/ie-prefix.py": "I.e. software controls Integration Gate.\n",
            "scripts/path-prefix.py": ("tools/check.py automates Scope Gate.\n"),
            "scripts/soft-path-prefix.py": ("tools/check.py automates\nScope Gate.\n"),
            "scripts/path-suffix.py": (
                "Authorization Gate uses tools/check.py scripting.\n"
            ),
            "scripts/eg-prefix.py": "E.g. CI controls Integration Gate.\n",
            "scripts/paragraph-split-name.md": "Scope\n\nGate\n",
            "scripts/imitation.md": (
                "| Gate | Transition | Entry criteria | Exit evidence |\n"
            ),
            "scripts/bypass.py": "validation gate  # assertNotIn(\n",
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative, text in {**allowed, **rejected}.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")

            test_probe = root / "tests/template_contract/runtime/probe.py"
            test_probe.parent.mkdir(parents=True, exist_ok=True)
            test_probe.write_text("validation gate\n", encoding="utf-8")
            self.assertNotIn(test_probe, active_control_text_files(root))

            findings = reserved_transition_vocabulary_findings(root)

        self.assertEqual(len(rejected), len(findings), findings)
        self.assertEqual(
            set(rejected),
            {finding.split(":", 1)[0] for finding in findings},
        )


if __name__ == "__main__":
    unittest.main()
