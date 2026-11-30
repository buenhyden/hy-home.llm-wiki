#!/usr/bin/env python3
"""Verify generator consumption and unpack ordering in the Python contract."""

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


class PythonGeneratorOrderTests(WorkspacePathTestCase):
    def test_python_output_contract_tracks_direct_generator_consumers(self) -> None:
        events: list[str] = []

        def mark(label: str) -> str:
            events.append(label)
            return label

        def mark_byte(label: str) -> int:
            events.append(label)
            return 65

        runtime_source = (
            "for _ in (mark('for') for _ in [0]):\n"
            "    pass\n"
            "[*[mark('list-star') for _ in [0]]]\n"
            "(*[mark('tuple-star') for _ in [0]],)\n"
            "{*[mark('set-star') for _ in [0]]}\n"
            "consume(*(mark('call-star') for _ in [0]))\n"
            "list(mark('builtin-list') for _ in [0])\n"
            "next(mark('builtin-next') for _ in [0])\n"
            "dict((mark('builtin-dict'), 1) for _ in [0])\n"
            "frozenset(mark('builtin-frozenset') for _ in [0])\n"
            "bytes(mark_byte('builtin-bytes') for _ in [0])\n"
            "bytearray(mark_byte('builtin-bytearray') for _ in [0])\n"
            "enumerate(mark('lazy-enumerate') for _ in [0])\n"
            "zip((mark('lazy-zip') for _ in [0]), [0])\n"
            "map(str, (mark('lazy-map') for _ in [0]))\n"
            "filter(None, (mark('lazy-filter') for _ in [0]))\n"
            "iter(mark('lazy-iter') for _ in [0])\n"
        )
        exec(
            compile(runtime_source, "<generator-consumers>", "exec", dont_inherit=True),
            {
                "consume": lambda *values: values,
                "mark": mark,
                "mark_byte": mark_byte,
            },
        )
        self.assertEqual(
            [
                "for",
                "list-star",
                "tuple-star",
                "set-star",
                "call-star",
                "builtin-list",
                "builtin-next",
                "builtin-dict",
                "builtin-frozenset",
                "builtin-bytes",
                "builtin-bytearray",
            ],
            events,
        )

        ordered_events: list[str] = []

        def ordered(label: str, value: object) -> object:
            ordered_events.append(label)
            return value

        ordered_source = (
            "sum((ordered('sum-body', 0) for _ in "
            "ordered('sum-first', [0])), start=ordered('sum-start', 0))\n"
            "next((ordered('next-body', 0) for _ in "
            "ordered('next-first', [0])), ordered('next-default', None))\n"
            "dict((ordered('dict-body', ('key', 0)) for _ in "
            "ordered('dict-first', [0])), marker=ordered('dict-keyword', 0))\n"
            "sorted((ordered('sorted-body', 0) for _ in "
            "ordered('sorted-first', [0])), key=ordered('sorted-key', int))\n"
            "min((ordered('min-body', 0) for _ in "
            "ordered('min-first', [0])), default=ordered('min-default', 0))\n"
            "max((ordered('max-body', 0) for _ in "
            "ordered('max-first', [0])), default=ordered('max-default', 0))\n"
        )
        exec(
            compile(
                ordered_source,
                "<generator-call-order>",
                "exec",
                dont_inherit=True,
            ),
            {"ordered": ordered},
        )
        self.assertEqual(
            [
                "sum-first",
                "sum-start",
                "sum-body",
                "next-first",
                "next-default",
                "next-body",
                "dict-first",
                "dict-keyword",
                "dict-body",
                "sorted-first",
                "sorted-key",
                "sorted-body",
                "min-first",
                "min-default",
                "min-body",
                "max-first",
                "max-default",
                "max-body",
            ],
            ordered_events,
        )

        bad = "(OUT_DIR := Path('tracked-output'))"
        cases = {
            "direct-for": (
                f"for _ in ({bad} for _ in [0]):\n"
                "    pass\n"
                'OUT_DIR.write_text("{}")\n',
                True,
            ),
            "list-star": (
                f"[*({bad} for _ in [0])]\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "tuple-star": (
                f"(*({bad} for _ in [0]),)\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "set-star": (
                f"{{*({bad} for _ in [0])}}\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "call-star": (
                f"consume(*({bad} for _ in [0]))\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "builtin-list": (
                f"list({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "builtin-next": (
                f"next({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "builtin-dict": (
                f"dict({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "builtin-frozenset": (
                f"frozenset({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "builtin-bytes": (
                f"bytes({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "builtin-bytearray": (
                f"bytearray({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                True,
            ),
            "sum-consumes-after-start-evaluation": (
                "CANONICAL = OUT_DIR\n"
                "sum((((OUT_DIR := Path('tracked-output')), 0)[1] "
                "for _ in [0]), start=((OUT_DIR := CANONICAL), 0)[1])\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "next-consumes-after-default-evaluation": (
                "CANONICAL = OUT_DIR\n"
                "next(((OUT_DIR := Path('tracked-output')) for _ in [0]), "
                "(OUT_DIR := CANONICAL))\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "dict-consumes-after-keyword-evaluation": (
                "CANONICAL = OUT_DIR\n"
                "dict((('key', (OUT_DIR := Path('tracked-output'))) "
                "for _ in [0]), marker=(OUT_DIR := CANONICAL))\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "sorted-consumes-after-key-evaluation": (
                "CANONICAL = OUT_DIR\n"
                "sorted(((OUT_DIR := Path('tracked-output')) for _ in [0]), "
                "key=((OUT_DIR := CANONICAL) and str))\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "min-consumes-after-default-evaluation": (
                "CANONICAL = OUT_DIR\n"
                "min(((OUT_DIR := Path('tracked-output')) for _ in [0]), "
                "default=(OUT_DIR := CANONICAL))\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "max-consumes-after-default-evaluation": (
                "CANONICAL = OUT_DIR\n"
                "max(((OUT_DIR := Path('tracked-output')) for _ in [0]), "
                "default=(OUT_DIR := CANONICAL))\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "min-multiple-generator-arguments-stay-lazy": (
                f"min(({bad} for _ in [0]), ({bad} for _ in [0]))\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "max-multiple-generator-arguments-stay-lazy": (
                f"max(({bad} for _ in [0]), ({bad} for _ in [0]))\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "starred-generator-consumes-before-later-argument": (
                "CANONICAL = OUT_DIR\n"
                f"consume(*({bad} for _ in [0]), (OUT_DIR := CANONICAL))\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "generator-body-follows-later-argument": (
                "CANONICAL = OUT_DIR\n"
                "sum((((OUT_DIR := CANONICAL), 0)[1] for _ in [0]), "
                "start=((OUT_DIR := Path('tracked-output')), 0)[1])\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "lazy-enumerate": (
                f"enumerate({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                False,
            ),
            "lazy-zip": (
                f"zip(({bad} for _ in [0]), [0])\nOUT_DIR.write_text('{{}}')\n",
                False,
            ),
            "lazy-map": (
                f"map(str, ({bad} for _ in [0]))\nOUT_DIR.write_text('{{}}')\n",
                False,
            ),
            "lazy-filter": (
                f"filter(None, ({bad} for _ in [0]))\nOUT_DIR.write_text('{{}}')\n",
                False,
            ),
            "lazy-iter": (
                f"iter({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                False,
            ),
            "discarded-generator": (
                f"({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                False,
            ),
            "assigned-lazy-generator": (
                f"lazy = ({bad} for _ in [0])\nOUT_DIR.write_text('{{}}')\n",
                False,
            ),
            "empty-direct-for": (
                f"for _ in ({bad} for _ in []):\n"
                "    pass\n"
                'OUT_DIR.write_text("{}")\n',
                False,
            ),
            "empty-list-star": (
                f"[*({bad} for _ in [])]\nOUT_DIR.write_text('{{}}')\n",
                False,
            ),
            "empty-call-star": (
                f"consume(*({bad} for _ in []))\nOUT_DIR.write_text('{{}}')\n",
                False,
            ),
        }
        for case_name, (source, rejected) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(source, rejected=rejected)

    def test_python_output_contract_tracks_unpack_target_store_order(self) -> None:
        exact_runtime_source = (
            "from pathlib import Path\n"
            "OUT_DIR = Path('_workspace/repo-support/analysis')\n"
            "HOLDER = {}\n"
            "OUT_DIR, HOLDER[OUT_DIR.write_text('{}')] = (\n"
            "    value for value in [Path('tracked-output'), 1]\n"
            ")\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            runtime = run(
                [sys.executable, "-c", exact_runtime_source],
                cwd=Path(directory),
            )
            self.assertEqual(0, runtime.returncode, runtime.stdout + runtime.stderr)
            self.assertEqual(
                "{}",
                (Path(directory) / "tracked-output").read_text(encoding="utf-8"),
            )

        events: list[object] = []

        def mark(label: str, value: object) -> object:
            events.append(label)
            return value

        class Holder(dict[object, object]):
            def __setitem__(self, key: object, value: object) -> None:
                events.append(("store", key, value))
                super().__setitem__(key, value)

        namespace: dict[str, object] = {
            "events": events,
            "Holder": Holder,
            "mark": mark,
        }
        order_source = (
            "OUT_DIR = 'canonical'\n"
            "HOLDER = Holder()\n"
            "OUT_DIR, *REST, HOLDER[OUT_DIR] = (\n"
            "    mark('body', value) for value in "
            "mark('first-iterable', ['target', 'middle', 'last'])\n"
            ")\n"
        )
        exec(compile(order_source, "<unpack-store-order>", "exec"), namespace)
        self.assertEqual(
            [
                "first-iterable",
                "body",
                "body",
                "body",
                ("store", "target", "last"),
            ],
            events,
        )

        bad = "Path('tracked-output')"
        cases = {
            "tuple-target-sees-earlier-unknown-store": (
                "HOLDER = {}\n"
                "OUT_DIR, HOLDER[OUT_DIR.write_text('{}')] = "
                f"(value for value in [{bad}, 1])\n",
                True,
            ),
            "nested-target-sees-earlier-unknown-store": (
                "HOLDER = {}\n"
                "(OUT_DIR, (HOLDER[OUT_DIR.write_text('{}')],)) = "
                f"(value for value in [{bad}, (1,)])\n",
                True,
            ),
            "starred-target-sees-earlier-unknown-store": (
                "HOLDER = {}\n"
                "OUT_DIR, *REST, HOLDER[OUT_DIR.write_text('{}')] = "
                f"(value for value in [{bad}, 2, 1])\n",
                True,
            ),
            "simple-generator-binding-remains-lazy": (
                "lazy = ((OUT_DIR := Path('tracked-output')) for _ in [0])\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "tuple-target-sees-earlier-canonical-store": (
                "CANONICAL = OUT_DIR\n"
                "(OUT_DIR := Path('tracked-output'))\n"
                "HOLDER = {}\n"
                "OUT_DIR, HOLDER[OUT_DIR.write_text('{}')] = (CANONICAL, 1)\n",
                False,
            ),
            "list-target-sees-earlier-canonical-store": (
                "CANONICAL = OUT_DIR\n"
                "(OUT_DIR := Path('tracked-output'))\n"
                "HOLDER = {}\n"
                "[OUT_DIR, HOLDER[OUT_DIR.write_text('{}')]] = [CANONICAL, 1]\n",
                False,
            ),
            "nested-target-sees-earlier-canonical-store": (
                "CANONICAL = OUT_DIR\n"
                "(OUT_DIR := Path('tracked-output'))\n"
                "HOLDER = {}\n"
                "(OUT_DIR, (HOLDER[OUT_DIR.write_text('{}')],)) = "
                "(CANONICAL, (1,))\n",
                False,
            ),
            "starred-target-sees-earlier-canonical-store": (
                "CANONICAL = OUT_DIR\n"
                "(OUT_DIR := Path('tracked-output'))\n"
                "HOLDER = {}\n"
                "OUT_DIR, *REST, HOLDER[OUT_DIR.write_text('{}')] = "
                "[CANONICAL, 2, 1]\n",
                False,
            ),
        }
        for case_name, (source, rejected) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(source, rejected=rejected)

    def test_python_output_contract_tracks_chained_generator_consumption_order(
        self,
    ) -> None:
        exact_runtime_source = (
            "from pathlib import Path\n"
            "REPO_ROOT = Path('.')\n"
            "OUT_DIR = REPO_ROOT / '_workspace' / 'repo-support' / "
            "'intelligence' / 'repository'\n"
            "CANONICAL = OUT_DIR\n"
            "HOLDER = {}\n"
            "HOLDER[(OUT_DIR := CANONICAL)] = (x,) = "
            "((OUT_DIR := Path('tracked-output')) for _ in [0])\n"
            "OUT_DIR.write_text('{}')\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            runtime = run(
                [sys.executable, "-c", exact_runtime_source],
                cwd=Path(directory),
            )
            self.assertEqual(0, runtime.returncode, runtime.stdout + runtime.stderr)
            self.assertEqual(
                "{}",
                (Path(directory) / "tracked-output").read_text(encoding="utf-8"),
            )

        events: list[object] = []

        def mark(label: str, value: object) -> object:
            events.append(label)
            return value

        class Holder(dict[object, object]):
            def __setitem__(self, key: object, value: object) -> None:
                events.append(("store", key))
                super().__setitem__(key, value)

        namespace: dict[str, object] = {"Holder": Holder, "mark": mark}
        order_source = (
            "HOLDER = Holder()\n"
            "HOLDER[mark('target-before-unpack', 'key')] = (value,) = (\n"
            "    mark('body-at-unpack', item) for item in "
            "mark('first-iterable-at-creation', [1])\n"
            ")\n"
        )
        exec(compile(order_source, "<chained-generator-order>", "exec"), namespace)
        self.assertEqual(
            [
                "first-iterable-at-creation",
                "target-before-unpack",
                ("store", "key"),
                "body-at-unpack",
            ],
            events,
        )

        lazy_events: list[str] = []

        def lazy_mark(label: str, value: object) -> object:
            lazy_events.append(label)
            return value

        lazy_namespace: dict[str, object] = {"mark": lazy_mark}
        lazy_source = (
            "first = second = (mark('lazy-body', item) for item in "
            "mark('lazy-first-iterable', [1]))\n"
        )
        exec(compile(lazy_source, "<chained-generator-lazy>", "exec"), lazy_namespace)
        self.assertEqual(["lazy-first-iterable"], lazy_events)

        multiple_events: list[str] = []

        def multiple_mark(label: str, value: object) -> object:
            multiple_events.append(label)
            return value

        multiple_namespace: dict[str, object] = {"mark": multiple_mark}
        multiple_source = (
            "try:\n"
            "    (first,) = (second,) = "
            "(mark('multiple-body', item) for item in "
            "mark('multiple-first-iterable', [1]))\n"
            "except ValueError:\n"
            "    pass\n"
        )
        exec(
            compile(multiple_source, "<chained-generator-multiple>", "exec"),
            multiple_namespace,
        )
        self.assertEqual(
            ["multiple-first-iterable", "multiple-body"],
            multiple_events,
        )

        bad = "(OUT_DIR := Path('tracked-output'))"
        cases = {
            "exact-non-unpack-before-unpack": (
                "CANONICAL = OUT_DIR\n"
                "HOLDER = {}\n"
                "HOLDER[(OUT_DIR := CANONICAL)] = (x,) = "
                f"({bad} for _ in [0])\n"
                "OUT_DIR.write_text('{}')\n",
                True,
            ),
            "unsafe-target-before-unpack-body-restore": (
                "CANONICAL = OUT_DIR\n"
                "HOLDER = {}\n"
                "(OUT_DIR := Path('tracked-output'))\n"
                "HOLDER[OUT_DIR.write_text('{}')] = (x,) = "
                "((OUT_DIR := CANONICAL) for _ in [0])\n",
                True,
            ),
            "target-after-unpack-sees-consumed-state": (
                "HOLDER = {}\n"
                f"(x,) = HOLDER[OUT_DIR.write_text('{{}}')] = ({bad} for _ in [0])\n",
                True,
            ),
            "target-after-unpack-can-restore-owner": (
                "CANONICAL = OUT_DIR\n"
                "HOLDER = {}\n"
                f"(x,) = HOLDER[(OUT_DIR := CANONICAL)] = ({bad} for _ in [0])\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "plain-chained-generator-remains-lazy": (
                "CANONICAL = OUT_DIR\n"
                "HOLDER = {}\n"
                f"HOLDER[(OUT_DIR := CANONICAL)] = lazy = ({bad} for _ in [0])\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "literal-chain-keeps-target-order": (
                "CANONICAL = OUT_DIR\n"
                "HOLDER = {}\n"
                "HOLDER[(OUT_DIR := CANONICAL)] = (x,) = (1,)\n"
                "OUT_DIR.write_text('{}')\n",
                False,
            ),
            "multiple-unpack-targets-fail-closed": (
                "(first,) = (second,) = (value for value in [1])\n",
                True,
            ),
        }
        for case_name, (source, rejected) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(source, rejected=rejected)


if __name__ == "__main__":
    unittest.main()
