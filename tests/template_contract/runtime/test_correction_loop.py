#!/usr/bin/env python3
"""Contract tests for the bounded correction-loop helper.

The harness rule states four stopping conditions, and the budget rule may
record a limit as enforced only where a mechanism applies it. These tests are
what makes that enforced row true: each condition is exercised against the
helper, so the row names a behaviour under test rather than an intention.

They also hold the two boundaries that keep the claim honest. The helper must
refuse to treat a change to a declared check definition as progress, and a
restart must not clear a limit the loop already reached.
"""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_SPEC = importlib.util.spec_from_file_location(
    "correction_loop", ROOT / "scripts/harness/correction-loop.py"
)
assert _SPEC is not None and _SPEC.loader is not None
loop = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = loop
_SPEC.loader.exec_module(loop)


class FailureIdentityTests(unittest.TestCase):
    """The identity survives wording changes and stays defined without a code."""

    def test_keyed_diagnostic_uses_code_and_path(self) -> None:
        line = 'code="DOC_UNKNOWN_SECTION" path="docs/a.md" message="anything at all"'
        self.assertEqual("DOC_UNKNOWN_SECTION@docs/a.md", loop.failure_identity(line))

    def test_bracket_diagnostic_uses_code_and_path(self) -> None:
        line = "[STAGE00_TOPOLOGY] .agents/x: unregistered Stage 00 entry"
        self.assertEqual("STAGE00_TOPOLOGY@.agents/x", loop.failure_identity(line))

    def test_reworded_message_keeps_one_identity(self) -> None:
        first = 'code="X_Y" path="p" message="first wording"'
        second = 'code="X_Y" path="p" message="entirely different wording"'
        self.assertEqual(loop.failure_identity(first), loop.failure_identity(second))

    def test_uncoded_output_falls_back_to_the_first_line(self) -> None:
        self.assertEqual(
            "line:something broke", loop.failure_identity("\n\nsomething broke\nmore\n")
        )

    def test_empty_output_still_has_an_identity(self) -> None:
        self.assertEqual("line:<no output>", loop.failure_identity(""))

    def test_absolute_repository_paths_are_normalized_out(self) -> None:
        self.assertEqual(
            loop.failure_identity("boom at ./a.py"),
            loop.failure_identity(f"boom at {ROOT}/a.py"),
        )


class LoopStateTestCase(unittest.TestCase):
    """Drive the helper against a temporary state root and a scripted check."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(__import__("tempfile").TemporaryDirectory()))
        patcher = mock.patch.object(loop, "STATE_ROOT", self.tmp / "state")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.digests = iter(f"digest-{index}" for index in range(100))
        digest_patch = mock.patch.object(
            loop, "change_set_digest", side_effect=lambda: next(self.digests)
        )
        digest_patch.start()
        self.addCleanup(digest_patch.stop)
        # The helper reports each decision on stdout. These tests call it in
        # process, so an uncaptured report reaches the aggregate validation log
        # and reads there as a finding about this workspace.
        stdout_patch = mock.patch("sys.stdout", io.StringIO())
        stdout_patch.start()
        self.addCleanup(stdout_patch.stop)

    def observe(self, check: str, **kwargs: object) -> int:
        argv = ["observe", "--check", check, "--task", "SPEC-0087-TSK-0004"]
        for key, value in kwargs.items():
            flag = "--" + key.replace("_", "-")
            for item in value if isinstance(value, list) else [value]:
                argv.extend([flag, str(item)])
        return loop.main(argv)

    def state(self, name: str = "default") -> dict:
        return json.loads((self.tmp / "state" / f"{name}.json").read_text())


class StoppingConditionTests(LoopStateTestCase):
    def test_default_allows_a_fourth_distinct_progressing_failure(self) -> None:
        failures = [
            subprocess.CompletedProcess(
                args="failing-check",
                returncode=1,
                stdout=f"[A_CODE] p{n}: x\n",
                stderr="",
            )
            for n in range(1, 5)
        ]
        with mock.patch.object(loop.subprocess, "run", side_effect=failures):
            decisions = [self.observe("failing-check") for _ in failures]

        self.assertEqual([loop.EXIT_CONTINUE] * 4, decisions)
        self.assertEqual(4, len(self.state()["iterations"]))
        self.assertIsNone(self.state()["stopped"])

    def test_open_legacy_default_state_does_not_reimpose_three(self) -> None:
        failures = [
            subprocess.CompletedProcess(
                args="failing-check",
                returncode=1,
                stdout=f"[A_CODE] p{n}: x\n",
                stderr="",
            )
            for n in range(1, 5)
        ]
        with mock.patch.object(loop.subprocess, "run", side_effect=failures):
            self.assertEqual(loop.EXIT_CONTINUE, self.observe("failing-check"))
            state = self.state()
            state.pop("limit_source", None)
            state["max_corrections"] = 3
            (self.tmp / "state/default.json").write_text(json.dumps(state))
            decisions = [self.observe("failing-check") for _ in range(3)]

        self.assertEqual([loop.EXIT_CONTINUE] * 3, decisions)
        self.assertEqual("none", self.state()["limit_source"])
        self.assertIsNone(self.state()["max_corrections"])

    def test_explicit_cap_persists_when_later_observations_omit_flag(self) -> None:
        failures = [
            subprocess.CompletedProcess(
                args="failing-check",
                returncode=1,
                stdout=f"[A_CODE] p{n}: x\n",
                stderr="",
            )
            for n in range(1, 4)
        ]
        with mock.patch.object(loop.subprocess, "run", side_effect=failures):
            first = self.observe("failing-check", max_corrections=3)
            second = self.observe("failing-check")
            third = self.observe("failing-check")

        self.assertEqual(
            [loop.EXIT_CONTINUE, loop.EXIT_CONTINUE, loop.EXIT_STOPPED],
            [first, second, third],
        )
        self.assertEqual("iteration-limit", self.state()["stopped"]["reason"])

    def test_legacy_stopped_limit_requires_recorded_reset(self) -> None:
        failure = subprocess.CompletedProcess(
            args="failing-check", returncode=1, stdout="[A_CODE] p1: x\n", stderr=""
        )
        with mock.patch.object(loop.subprocess, "run", return_value=failure):
            self.assertEqual(loop.EXIT_CONTINUE, self.observe("failing-check"))
        state = self.state()
        state.pop("limit_source", None)
        state["max_corrections"] = 3
        state["stopped"] = {
            "reason": "iteration-limit",
            "detail": "legacy default reached",
            "at": "2026-10-01T00:00:00+00:00",
        }
        (self.tmp / "state/default.json").write_text(json.dumps(state))

        self.assertEqual(loop.EXIT_STOPPED, self.observe("failing-check"))
        self.assertEqual("iteration-limit", self.state()["stopped"]["reason"])
        self.assertEqual(
            loop.EXIT_CONTINUE, loop.main(["reset", "--reason", "new hypothesis"])
        )
        self.assertEqual(
            "iteration-limit", self.state()["resets"][0]["cleared"]["reason"]
        )

    def test_a_passing_check_resolves_the_loop(self) -> None:
        self.assertEqual(loop.EXIT_RESOLVED, self.observe("true"))
        self.assertEqual("resolved", self.state()["stopped"]["reason"])

    def test_a_first_failure_permits_a_correction(self) -> None:
        check = "python3 -c \"import sys;print('[A_CODE] p1: x');sys.exit(1)\""
        self.assertEqual(loop.EXIT_CONTINUE, self.observe(check))
        self.assertIsNone(self.state()["stopped"])

    def test_the_iteration_limit_stops_the_loop(self) -> None:
        # Each run reports a different failure identity and a different change
        # set, so only the correction count can end this loop.
        check = (
            "python3 -c \"import sys,uuid;print('[A_CODE] '+uuid.uuid4().hex+': x');"
            'sys.exit(1)"'
        )
        self.assertEqual(loop.EXIT_CONTINUE, self.observe(check, max_corrections=3))
        self.assertEqual(loop.EXIT_CONTINUE, self.observe(check, max_corrections=3))
        self.assertEqual(loop.EXIT_STOPPED, self.observe(check, max_corrections=3))
        self.assertEqual("iteration-limit", self.state()["stopped"]["reason"])
        self.assertEqual(3, len(self.state()["iterations"]))

    def test_a_repeated_failure_identity_stops_before_the_limit(self) -> None:
        check = "python3 -c \"import sys;print('[A_CODE] same: x');sys.exit(1)\""
        self.assertEqual(loop.EXIT_CONTINUE, self.observe(check, max_corrections=9))
        self.assertEqual(loop.EXIT_STOPPED, self.observe(check, max_corrections=9))
        self.assertEqual("repeated-failure", self.state()["stopped"]["reason"])

    def test_an_unmoved_change_set_stops_the_loop(self) -> None:
        loop.change_set_digest.side_effect = lambda: "frozen"
        check = (
            "python3 -c \"import sys,uuid;print('[A_CODE] '+uuid.uuid4().hex+': x');"
            'sys.exit(1)"'
        )
        self.assertEqual(loop.EXIT_CONTINUE, self.observe(check, max_corrections=9))
        self.assertEqual(loop.EXIT_STOPPED, self.observe(check, max_corrections=9))
        self.assertEqual("stagnation", self.state()["stopped"]["reason"])

    def test_cancellation_stops_the_loop_and_is_recorded(self) -> None:
        check = "python3 -c \"import sys;print('[A_CODE] p: x');sys.exit(1)\""
        self.assertEqual(loop.EXIT_CONTINUE, self.observe(check))
        self.assertEqual(
            loop.EXIT_STOPPED,
            loop.main(["cancel", "--reason", "user interrupt"]),
        )
        stopped = self.state()["stopped"]
        self.assertEqual("cancelled", stopped["reason"])
        self.assertEqual("user interrupt", stopped["detail"])


class EvasionTests(LoopStateTestCase):
    """A limit already reached is not cleared by restarting or renaming."""

    def _exhaust(self) -> str:
        check = "python3 -c \"import sys;print('[A_CODE] p: x');sys.exit(1)\""
        self.observe(check, max_corrections=9)
        self.observe(check, max_corrections=9)
        self.assertEqual("repeated-failure", self.state()["stopped"]["reason"])
        return check

    def test_a_restart_returns_the_recorded_stop(self) -> None:
        check = self._exhaust()
        self.assertEqual(loop.EXIT_STOPPED, self.observe(check, max_corrections=9))
        self.assertEqual(1, len(self.state()["iterations"]) - 1)

    def test_a_reset_is_recorded_rather_than_silent(self) -> None:
        self._exhaust()
        self.assertEqual(
            loop.EXIT_CONTINUE, loop.main(["reset", "--reason", "new hypothesis"])
        )
        state = self.state()
        self.assertIsNone(state["stopped"])
        self.assertEqual(1, len(state["resets"]))
        self.assertEqual("new hypothesis", state["resets"][0]["reason"])
        self.assertEqual("repeated-failure", state["resets"][0]["cleared"]["reason"])

    def test_observing_a_different_check_does_not_inherit_the_budget(self) -> None:
        check = "python3 -c \"import sys;print('[A_CODE] p: x');sys.exit(1)\""
        self.assertEqual(loop.EXIT_CONTINUE, self.observe(check))
        self.assertEqual(loop.EXIT_STOPPED, self.observe("true"))
        self.assertEqual("check-changed", self.state()["stopped"]["reason"])


class GuardTests(LoopStateTestCase):
    """A change to a declared check definition is reported, not counted as progress."""

    def test_a_changed_guard_stops_the_loop(self) -> None:
        check = (
            "python3 -c \"import sys,uuid;print('[A_CODE] '+uuid.uuid4().hex+': x');"
            'sys.exit(1)"'
        )
        with mock.patch.object(loop, "guard_digest", return_value="before"):
            self.assertEqual(
                loop.EXIT_CONTINUE, self.observe(check, guard="scripts/validation")
            )
        with mock.patch.object(loop, "guard_digest", return_value="after"):
            self.assertEqual(
                loop.EXIT_STOPPED, self.observe(check, guard="scripts/validation")
            )
        self.assertEqual("guarded-path-changed", self.state()["stopped"]["reason"])

    def test_an_unchanged_guard_permits_the_loop_to_continue(self) -> None:
        check = (
            "python3 -c \"import sys,uuid;print('[A_CODE] '+uuid.uuid4().hex+': x');"
            'sys.exit(1)"'
        )
        with mock.patch.object(loop, "guard_digest", return_value="steady"):
            self.assertEqual(
                loop.EXIT_CONTINUE, self.observe(check, guard="scripts/validation")
            )
            self.assertEqual(
                loop.EXIT_CONTINUE, self.observe(check, guard="scripts/validation")
            )
        self.assertIsNone(self.state()["stopped"])


class ScopeTests(unittest.TestCase):
    """The helper's reach is the iterations it runs, and nothing wider."""

    def test_state_is_written_only_under_the_ignored_support_tree(self) -> None:
        self.assertTrue(
            loop.STATE_ROOT.is_relative_to(ROOT / "_workspace"),
            "loop state must stay transient; the owning Task is the record",
        )

    def test_no_public_workspace_command_is_added(self) -> None:
        help_text = (ROOT / "scripts/ws.sh").read_text(encoding="utf-8")
        self.assertNotIn("correction-loop", help_text)

    def test_a_loop_name_must_be_one_safe_segment(self) -> None:
        for unsafe in ("../escape", "a/b", "", "x" * 65):
            with self.subTest(unsafe=unsafe):
                with self.assertRaises(ValueError):
                    loop.state_path(unsafe)


if __name__ == "__main__":
    unittest.main()
