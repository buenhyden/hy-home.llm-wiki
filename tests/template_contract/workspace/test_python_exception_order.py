#!/usr/bin/env python3
"""Verify exception boundary and finally composition ordering."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import WorkspacePathTestCase  # noqa: F401


class PythonExceptionOrderTests(WorkspacePathTestCase):
    def test_python_output_contract_uses_feasible_try_prefixes(self) -> None:
        cases = {
            "normal-completion-is-not-handler-entry": (
                "try:\n"
                "    OUT_DIR = OUT_DIR / 'nested'\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n',
                False,
            ),
            "later-statement-exception-sees-prior-rebind": (
                "CANONICAL = OUT_DIR\n"
                "try:\n"
                "    OUT_DIR = Path('tracked-output')\n"
                "    might_raise()\n"
                "    OUT_DIR = CANONICAL\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n',
                True,
            ),
            "intra-expression-exception-sees-prefix": (
                "CANONICAL = OUT_DIR\n"
                "try:\n"
                "    ((OUT_DIR := Path('tracked-output')), "
                "might_raise(), (OUT_DIR := CANONICAL))\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n',
                True,
            ),
            "orelse-effects-are-not-handler-entry": (
                "try:\n"
                "    pass\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n'
                "else:\n"
                "    OUT_DIR = OUT_DIR / 'nested'\n",
                False,
            ),
            "handler-effects-do-not-seed-sibling-handler": (
                "try:\n"
                "    might_raise()\n"
                "except ValueError:\n"
                "    OUT_DIR = Path('tracked-output')\n"
                "except TypeError:\n"
                '    OUT_DIR.write_text("{}")\n',
                False,
            ),
        }
        for case_name, (source, rejected) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(source, rejected=rejected)

    def test_python_output_contract_tracks_parent_operation_exception_boundaries(
        self,
    ) -> None:
        cases = {
            "unary-operation": "+(OUT_DIR := Path('tracked-output'))\n",
            "call-invocation": "(OUT_DIR := Path('tracked-output'))()\n",
            "binary-operation": "1 / (OUT_DIR := Path('tracked-output'))\n",
            "call-final-argument": "invoke(OUT_DIR := Path('tracked-output'))\n",
            "attribute-lookup": (
                "(OUT_DIR := Path('tracked-output')).missing_attribute\n"
            ),
            "subscript-operation": "(OUT_DIR := Path('tracked-output'))[0]\n",
            "final-comparator": "0 < (OUT_DIR := Path('tracked-output'))\n",
            "bool-truth-test": (
                "if True and (OUT_DIR := Path('tracked-output')):\n        pass\n"
            ),
            "set-insertion-hash": "{(OUT_DIR := Path('tracked-output'))}\n",
            "dict-insertion-hash": "{(OUT_DIR := Path('tracked-output')): 1}\n",
        }
        for case_name, expression in cases.items():
            with self.subTest(case_name=case_name):
                source = (
                    "try:\n"
                    f"    {expression}"
                    "except Exception:\n"
                    '    OUT_DIR.write_text("{}")\n'
                )
                self.assert_python_contract_fixture(source, rejected=True)

    def test_python_parent_operations_raise_after_child_effects_at_runtime(
        self,
    ) -> None:
        class ParentOperationProbe:
            label = "rebound"

            def __pos__(self):
                raise RuntimeError("unary")

            def __call__(self):
                raise RuntimeError("call")

            def __getattr__(self, _name: str):
                raise RuntimeError("attribute")

            def __getitem__(self, _key: object):
                raise RuntimeError("subscript")

            def __gt__(self, _other: object):
                raise RuntimeError("compare")

            def __bool__(self):
                raise RuntimeError("truth")

            def __hash__(self):
                raise RuntimeError("hash")

        expressions = {
            "unary": "+(OUT_DIR := ParentOperationProbe())",
            "call": "(OUT_DIR := ParentOperationProbe())()",
            "attribute": "(OUT_DIR := ParentOperationProbe()).missing",
            "subscript": "(OUT_DIR := ParentOperationProbe())[0]",
            "compare": "0 < (OUT_DIR := ParentOperationProbe())",
            "truth": ("None if True and (OUT_DIR := ParentOperationProbe()) else None"),
            "set-hash": "{(OUT_DIR := ParentOperationProbe())}",
            "dict-hash": "{(OUT_DIR := ParentOperationProbe()): 1}",
        }
        for case_name, expression in expressions.items():
            with self.subTest(case_name=case_name):
                namespace: dict[str, object] = {
                    "ParentOperationProbe": ParentOperationProbe,
                    "seen": [],
                }
                source = (
                    "OUT_DIR = 'canonical'\n"
                    "try:\n"
                    f"    {expression}\n"
                    "except RuntimeError:\n"
                    "    seen.append(OUT_DIR.label)\n"
                )
                exec(compile(source, "<parent-operation>", "exec"), namespace)
                self.assertEqual(["rebound"], namespace["seen"])

    def test_python_output_contract_tracks_inter_child_exception_prefixes(
        self,
    ) -> None:
        cases = {
            "call-argument-prefix": (
                "invoke((OUT_DIR := Path('tracked-output')), missing_name, "
                "(OUT_DIR := CANONICAL))\n"
            ),
            "dict-key-prefix": (
                "{(OUT_DIR := Path('tracked-output')): "
                "(missing_name, (OUT_DIR := CANONICAL))[-1]}\n"
            ),
            "binary-left-prefix": (
                "(OUT_DIR := Path('tracked-output')) + "
                "(missing_name, (OUT_DIR := CANONICAL))[-1]\n"
            ),
            "subscript-value-prefix": (
                "(OUT_DIR := Path('tracked-output'))["
                "(missing_name, (OUT_DIR := CANONICAL))[-1]]\n"
            ),
        }
        for case_name, expression in cases.items():
            with self.subTest(case_name=case_name):
                source = (
                    "CANONICAL = OUT_DIR\n"
                    "try:\n"
                    f"    {expression}"
                    "except Exception:\n"
                    '    OUT_DIR.write_text("{}")\n'
                )
                self.assert_python_contract_fixture(source, rejected=True)

    def test_python_output_contract_tracks_cross_phase_exception_prefixes(
        self,
    ) -> None:
        cases = {
            "next-statement-name-load": (
                "OUT_DIR = Path('tracked-output')\nmissing_name\nOUT_DIR = CANONICAL\n",
                True,
            ),
            "list-elements": (
                "[(OUT_DIR := Path('tracked-output')), missing_name, "
                "(OUT_DIR := CANONICAL)]\n",
                True,
            ),
            "tuple-elements": (
                "((OUT_DIR := Path('tracked-output')), missing_name, "
                "(OUT_DIR := CANONICAL))\n",
                True,
            ),
            "dict-comprehension-key-value": (
                "{(OUT_DIR := Path('tracked-output')): "
                "(missing_name, (OUT_DIR := CANONICAL))[-1] for _ in [0]}\n",
                True,
            ),
            "lambda-defaults": (
                "(lambda first=(OUT_DIR := Path('tracked-output')), "
                "second=missing_name, third=(OUT_DIR := CANONICAL): None)\n",
                True,
            ),
            "function-defaults": (
                "def render(first=(OUT_DIR := Path('tracked-output')), "
                "second=missing_name, third=(OUT_DIR := CANONICAL)):\n"
                "    pass\n",
                True,
            ),
            "assign-rhs-before-target": (
                "HOLDER[(missing_name, (OUT_DIR := CANONICAL))[-1]] = "
                "(OUT_DIR := Path('tracked-output'))\n",
                True,
            ),
            "standalone-named-expression-completes": (
                "(OUT_DIR := Path('tracked-output'))\n",
                False,
            ),
            "pass-after-rebind-is-harmless": (
                "OUT_DIR = Path('tracked-output')\npass\n",
                False,
            ),
        }
        for case_name, (body, rejected) in cases.items():
            with self.subTest(case_name=case_name):
                source = (
                    "CANONICAL = OUT_DIR\n"
                    "try:\n"
                    + "".join(f"    {line}\n" for line in body.splitlines())
                    + "except Exception:\n"
                    + '    OUT_DIR.write_text("{}")\n'
                )
                self.assert_python_contract_fixture(source, rejected=rejected)

    def test_python_output_contract_composes_finally_on_all_exit_paths(self) -> None:
        cases = {
            "body-rebind-raise-finally-sink": (
                "try:\n"
                "    OUT_DIR = Path('tracked-output')\n"
                "    raise RuntimeError()\n"
                "finally:\n"
                '    OUT_DIR.write_text("{}")\n',
                True,
            ),
            "parent-raise-finally-sink": (
                "CANONICAL = OUT_DIR\n"
                "try:\n"
                "    (OUT_DIR := Path('tracked-output'))()\n"
                "    OUT_DIR = CANONICAL\n"
                "finally:\n"
                '    OUT_DIR.write_text("{}")\n',
                True,
            ),
            "handler-rebind-raise-finally-sink": (
                "try:\n"
                "    might_raise()\n"
                "except Exception:\n"
                "    OUT_DIR = Path('tracked-output')\n"
                "    raise\n"
                "finally:\n"
                '    OUT_DIR.write_text("{}")\n',
                True,
            ),
            "finalbody-mutation-reaches-outer-handler": (
                "try:\n"
                "    try:\n"
                "        raise RuntimeError()\n"
                "    finally:\n"
                "        OUT_DIR = Path('tracked-output')\n"
                "except RuntimeError:\n"
                '    OUT_DIR.write_text("{}")\n',
                True,
            ),
            "normal-body-canonical-finally-sink": (
                "try:\n"
                "    OUT_DIR = OUT_DIR / 'nested'\n"
                "finally:\n"
                '    OUT_DIR.write_text("{}")\n',
                False,
            ),
            "handled-exception-restores-canonical": (
                "CANONICAL = OUT_DIR\n"
                "try:\n"
                "    raise RuntimeError()\n"
                "except RuntimeError:\n"
                "    OUT_DIR = CANONICAL\n"
                "finally:\n"
                '    OUT_DIR.write_text("{}")\n',
                False,
            ),
            "finalbody-mutation-reaches-normal-continuation": (
                "try:\n"
                "    pass\n"
                "finally:\n"
                "    TARGET = OUT_DIR / 'result.json'\n"
                'TARGET.write_text("{}")\n',
                False,
            ),
            "finalbody-restoration-reaches-outer-handler": (
                "CANONICAL = OUT_DIR\n"
                "try:\n"
                "    try:\n"
                "        OUT_DIR = Path('tracked-output')\n"
                "        raise RuntimeError()\n"
                "    finally:\n"
                "        OUT_DIR = CANONICAL\n"
                "except RuntimeError:\n"
                '    OUT_DIR.write_text("{}")\n',
                False,
            ),
        }
        for case_name, (source, rejected) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(source, rejected=rejected)


if __name__ == "__main__":
    unittest.main()
