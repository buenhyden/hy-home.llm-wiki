#!/usr/bin/env python3
"""Verify loop termination path tracking in the Python contract."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import (  # noqa: F401
    WorkspacePathTestCase,
    _build_workspace,
    _fixture_inventory,
)


class PythonLoopOrderTests(WorkspacePathTestCase):
    def test_python_output_contract_tracks_loop_termination_paths(self) -> None:
        events: list[str] = []
        runtime_source = (
            "for _ in [0]:\n"
            "    events.append('break')\n"
            "    break\n"
            "    events.append('unreachable-after-break')\n"
            "else:\n"
            "    events.append('break-else')\n"
            "for _ in [0]:\n"
            "    events.append('continue')\n"
            "    continue\n"
            "    events.append('unreachable-after-continue')\n"
            "else:\n"
            "    events.append('continue-else')\n"
        )
        exec(
            compile(runtime_source, "<loop-termination>", "exec", dont_inherit=True),
            {"events": events},
        )
        self.assertEqual(["break", "continue", "continue-else"], events)

        runtime_states: list[str] = []
        runtime_carry_source = (
            "state = 'safe'\n"
            "for index in range(2):\n"
            "    if index:\n"
            "        break\n"
            "    state = 'continue-bad'\n"
            "    continue\n"
            "else:\n"
            "    state = 'continue-restored'\n"
            "runtime_states.append(state)\n"
            "state = 'safe'\n"
            "for index in range(2):\n"
            "    if index:\n"
            "        break\n"
            "    state = 'fallthrough-bad'\n"
            "else:\n"
            "    state = 'fallthrough-restored'\n"
            "runtime_states.append(state)\n"
            "state = 'safe'\n"
            "index = 0\n"
            "while index < 2:\n"
            "    if index:\n"
            "        break\n"
            "    state = 'while-continue-bad'\n"
            "    index += 1\n"
            "    continue\n"
            "else:\n"
            "    state = 'while-restored'\n"
            "runtime_states.append(state)\n"
            "state = 'safe'\n"
            "for index in range(1):\n"
            "    state = 'exhaustion-bad'\n"
            "else:\n"
            "    state = 'exhaustion-restored'\n"
            "runtime_states.append(state)\n"
            "state = 'safe'\n"
            "for index in range(2):\n"
            "    if index:\n"
            "        state = 'safe-reset'\n"
            "        break\n"
            "    state = 'reset-before-break-bad'\n"
            "    continue\n"
            "runtime_states.append(state)\n"
        )
        exec(
            compile(
                runtime_carry_source,
                "<loop-iteration-carry>",
                "exec",
                dont_inherit=True,
            ),
            {"runtime_states": runtime_states},
        )
        self.assertEqual(
            [
                "continue-bad",
                "fallthrough-bad",
                "while-continue-bad",
                "exhaustion-restored",
                "safe-reset",
            ],
            runtime_states,
        )

        bad = "OUT_DIR = Path('tracked-output')\n"
        sink = 'OUT_DIR.write_text("{}")\n'
        cases = {
            "for-break-unreachable-restore": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0]:\n"
                f"    {bad}"
                "    break\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                True,
            ),
            "for-break-skips-else-restore": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0]:\n"
                f"    {bad}"
                "    break\n"
                "else:\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                True,
            ),
            "for-continue-unreachable-restore": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0]:\n"
                f"    {bad}"
                "    continue\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                True,
            ),
            "while-break-unreachable-restore": (
                "CANONICAL = OUT_DIR\n"
                "while runtime_condition():\n"
                f"    {bad}"
                "    break\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                True,
            ),
            "conditional-break-before-restore": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0]:\n"
                f"    {bad}"
                "    if runtime_condition():\n"
                "        break\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                True,
            ),
            "match-break-before-restore": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0]:\n"
                f"    {bad}"
                "    match runtime_mode():\n"
                "        case 'stop':\n"
                "            break\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                True,
            ),
            "irrefutable-match-break-before-rebind": (
                "for _ in [0]:\n"
                "    match runtime_mode():\n"
                "        case _:\n"
                "            break\n"
                f"    {bad}"
                f"{sink}",
                False,
            ),
            "break-before-rebind": (
                f"for _ in [0]:\n    break\n    {bad}{sink}",
                False,
            ),
            "normal-exhaustion-else-restores": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0]:\n"
                f"    {bad}"
                "else:\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                False,
            ),
            "continue-bad-next-iteration-break-skips-else": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0, 1]:\n"
                "    if runtime_condition():\n"
                "        break\n"
                f"    {bad}"
                "    continue\n"
                "else:\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                True,
            ),
            "fallthrough-bad-next-iteration-break-skips-else": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0, 1]:\n"
                "    if runtime_condition():\n"
                "        break\n"
                f"    {bad}"
                "else:\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                True,
            ),
            "while-continue-bad-next-iteration-break-skips-else": (
                "CANONICAL = OUT_DIR\n"
                "while runtime_condition():\n"
                "    if runtime_break():\n"
                "        break\n"
                f"    {bad}"
                "    continue\n"
                "else:\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                True,
            ),
            "fallthrough-alias-reaches-bad-state-on-third-iteration": (
                "ALIAS = OUT_DIR\n"
                "TARGET = OUT_DIR\n"
                "for _ in records():\n"
                "    if runtime_condition():\n"
                "        TARGET.write_text('{}')\n"
                "        break\n"
                "    TARGET = ALIAS\n"
                "    ALIAS = Path('tracked-output')\n",
                True,
            ),
            "continue-alias-reaches-bad-state-on-third-iteration": (
                "ALIAS = OUT_DIR\n"
                "TARGET = OUT_DIR\n"
                "for _ in records():\n"
                "    if runtime_condition():\n"
                "        TARGET.write_text('{}')\n"
                "        break\n"
                "    TARGET = ALIAS\n"
                "    ALIAS = Path('tracked-output')\n"
                "    continue\n",
                True,
            ),
            "while-test-walrus-is-reapplied-before-future-break": (
                "NEXT = OUT_DIR\n"
                "while (OUT_DIR := NEXT):\n"
                "    if runtime_condition():\n"
                "        break\n"
                "    NEXT = Path('tracked-output')\n"
                "    continue\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "fallthrough-alias-converges-to-canonical-owner": (
                "CANONICAL = OUT_DIR\n"
                "ALIAS = CANONICAL\n"
                "TARGET = CANONICAL\n"
                "for _ in records():\n"
                "    if runtime_condition():\n"
                "        break\n"
                "    TARGET = ALIAS\n"
                "    ALIAS = CANONICAL\n"
                "TARGET.write_text('{}')\n",
                False,
            ),
            "continue-alias-converges-to-canonical-owner": (
                "CANONICAL = OUT_DIR\n"
                "ALIAS = CANONICAL\n"
                "TARGET = CANONICAL\n"
                "for _ in records():\n"
                "    if runtime_condition():\n"
                "        break\n"
                "    TARGET = ALIAS\n"
                "    ALIAS = CANONICAL\n"
                "    continue\n"
                "TARGET.write_text('{}')\n",
                False,
            ),
            "while-test-walrus-converges-to-canonical-owner": (
                "CANONICAL = OUT_DIR\n"
                "NEXT = CANONICAL\n"
                "while (OUT_DIR := NEXT):\n"
                "    if runtime_condition():\n"
                "        break\n"
                "    NEXT = CANONICAL\n"
                "    continue\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "no-break-continue-exhaustion-else-restores": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0, 1]:\n"
                f"    {bad}"
                "    continue\n"
                "else:\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                False,
            ),
            "future-break-safely-resets-carried-state": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0, 1]:\n"
                "    if runtime_condition():\n"
                "        OUT_DIR = CANONICAL\n"
                "        break\n"
                f"    {bad}"
                "    continue\n"
                "else:\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                False,
            ),
            "continue-with-safe-state": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0]:\n"
                "    OUT_DIR = CANONICAL\n"
                "    continue\n"
                f"    {bad}"
                f"{sink}",
                False,
            ),
            "loop-without-break-preserves-current-merge": (
                f"for _ in [0]:\n    OUT_DIR = OUT_DIR\n{sink}",
                False,
            ),
            "conditional-break-before-rebind": (
                "for _ in [0]:\n"
                "    if runtime_condition():\n"
                "        break\n"
                f"    {bad}"
                "    OUT_DIR = OUT_DIR / 'nested'\n"
                f"{sink}",
                True,
            ),
            "nested-loop-owns-break": (
                "for outer in [0]:\n"
                "    for inner in [0]:\n"
                "        break\n"
                f"        {bad}"
                "    OUT_DIR = OUT_DIR\n"
                f"{sink}",
                False,
            ),
            "try-finally-break-fails-closed": (
                "CANONICAL = OUT_DIR\n"
                "for _ in [0]:\n"
                "    try:\n"
                f"        {bad}"
                "        break\n"
                "    finally:\n"
                "        pass\n"
                "    OUT_DIR = CANONICAL\n"
                f"{sink}",
                True,
            ),
            "try-finally-continue-fails-closed": (
                "for _ in [0]:\n"
                "    try:\n"
                "        continue\n"
                "    finally:\n"
                "        pass\n"
                f"    {bad}"
                f"{sink}",
                True,
            ),
        }
        for case_name, (source, rejected) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(source, rejected=rejected)


if __name__ == "__main__":
    unittest.main()
