#!/usr/bin/env python3
"""Verify sink escape, annotation, definition, and augmented-assign ordering."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import WorkspacePathTestCase  # noqa: F401


class PythonExecutionOrderTests(WorkspacePathTestCase):
    def test_python_output_contract_rejects_alias_and_joinpath_sink_escape(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "parents-alias": (
                'TARGET_DIR = OUT_DIR.parents[2] / "audit"\n'
                "TARGET_DIR.mkdir(parents=True, exist_ok=True)\n"
                'TARGET_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "implicit-concat-joinpath": (
                'TARGET_DIR = REPO_ROOT.joinpath("_" "workspace", '
                '"repo-support", "audit")\n'
                "TARGET_DIR.mkdir(parents=True, exist_ok=True)\n"
                'TARGET_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "unresolvable-owner-alias": (
                "TARGET_DIR = transform_output_path(OUT_DIR)\n"
                'open(TARGET_DIR, "w", encoding="utf-8")\n'
            ),
        }
        for case_name, sink_source in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{sink_source}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_rejects_dead_safe_assignment_masking_bad_sink(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            producer = root / relative
            producer.parent.mkdir(parents=True)
            producer.write_text(
                f"{owner_line}\n"
                'TARGET = Path("tracked-output")\n'
                'TARGET.write_text("{}")\n'
                "if False:\n"
                '    TARGET = OUT_DIR / "safe.json"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_function_order_does_not_change_verdict(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        bad_function = (
            "def bad() -> None:\n"
            '    TARGET = Path("tracked-output")\n'
            '    TARGET.write_text("{}")\n'
        )
        safe_function = (
            "def safe() -> None:\n"
            '    TARGET = OUT_DIR / "safe.json"\n'
            '    TARGET.write_text("{}")\n'
        )
        cases = {
            "bad-then-safe": bad_function + safe_function,
            "safe-then-bad": safe_function + bad_function,
        }
        for case_name, functions in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{functions}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_rejects_runtime_evaluation_order_bypasses(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "dict-key-value-interleave": (
                '{0: (OUT_DIR := Path("tracked-output")), '
                'OUT_DIR.joinpath("repo_map.json").write_text("{}"): 1}\n'
            ),
            "assert-true-skips-message": (
                "CANONICAL = OUT_DIR\n"
                '(OUT_DIR := Path("tracked-output"))\n'
                "assert True, (OUT_DIR := CANONICAL)\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "try-prefix-flows-to-handler": (
                "try:\n"
                '    (OUT_DIR := Path("tracked-output"))\n'
                "    raise RuntimeError()\n"
                "except RuntimeError:\n"
                '    OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "try-expression-prefix-flows-to-handler": (
                "CANONICAL = OUT_DIR\n"
                "try:\n"
                '    ((OUT_DIR := Path("tracked-output")), '
                "might_raise(), (OUT_DIR := CANONICAL))\n"
                "except RuntimeError:\n"
                '    OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "try-assignment-prefix-flows-to-handler": (
                "CANONICAL = OUT_DIR\n"
                "try:\n"
                '    HOLDER = ((OUT_DIR := Path("tracked-output")), '
                "might_raise(), (OUT_DIR := CANONICAL))\n"
                "except RuntimeError:\n"
                '    OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "try-if-test-prefix-flows-to-handler": (
                "CANONICAL = OUT_DIR\n"
                "try:\n"
                '    if ((OUT_DIR := Path("tracked-output")), '
                "might_raise(), (OUT_DIR := CANONICAL)):\n"
                "        pass\n"
                "except RuntimeError:\n"
                '    OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "parameter-annotation": (
                "def render(value: (lambda captured=(OUT_DIR := "
                'Path("tracked-output")): captured)()):\n'
                "    pass\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "return-annotation": (
                "def render() -> (lambda captured=(OUT_DIR := "
                'Path("tracked-output")): captured)():\n'
                "    pass\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "assign-subscript-target": (
                'HOLDER[(OUT_DIR := Path("tracked-output"))] = 1\n'
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "with-subscript-target": (
                "with managed_context() as "
                'HOLDER[(OUT_DIR := Path("tracked-output"))]:\n'
                "    pass\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "with-attribute-target": (
                "with managed_context() as "
                'holder((OUT_DIR := Path("tracked-output"))).value:\n'
                "    pass\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "for-subscript-target": (
                'for HOLDER[(OUT_DIR := Path("tracked-output"))] in [1]:\n'
                "    pass\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "for-attribute-target": (
                "for holder((OUT_DIR := "
                'Path("tracked-output"))).value in [1]:\n'
                "    pass\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
        }
        for case_name, bypass_source in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                source = f"{owner_line}\n{bypass_source}"
                compile(source, relative, "exec", dont_inherit=True)
                producer.write_text(source, encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_models_annotation_execution(self) -> None:
        namespace: dict[str, object] = {"events": []}
        runtime_source = (
            "TARGET: events.append('annotation') = "
            "events.append('value')\n"
            "BARE: events.append('bare-annotation')\n"
        )
        exec(
            compile(runtime_source, "<annotation-order>", "exec", dont_inherit=True),
            namespace,
        )
        self.assertEqual(
            ["value", "annotation", "bare-annotation"],
            namespace["events"],
        )
        future_namespace: dict[str, object] = {"events": []}
        future_source = (
            "from __future__ import annotations\n"
            "TARGET: events.append('annotation') = "
            "events.append('value')\n"
        )
        exec(
            compile(future_source, "<future-annotation>", "exec", dont_inherit=True),
            future_namespace,
        )
        self.assertEqual(["value"], future_namespace["events"])

        cases = {
            "valued-module-annotation": (
                "TARGET: (lambda captured=(OUT_DIR := "
                'Path("tracked-output")): captured)() = 1\n'
                'OUT_DIR.write_text("{}")\n',
                True,
                False,
            ),
            "bare-module-annotation": (
                "TARGET: (lambda captured=(OUT_DIR := "
                'Path("tracked-output")): captured)()\n'
                'OUT_DIR.write_text("{}")\n',
                True,
                False,
            ),
            "future-annotation-is-inert": (
                "TARGET: Path('tracked-output').write_text('{}') = 1\n"
                'OUT_DIR.write_text("{}")\n',
                False,
                True,
            ),
            "local-annotation-scope-isolated": (
                "def render() -> None:\n"
                "    LOCAL: (lambda captured=(OUT_DIR := "
                'Path("tracked-output")): captured)()\n'
                "class RenderState:\n"
                "    LOCAL: (lambda captured=(OUT_DIR := "
                'Path("tracked-output")): captured)()\n'
                'OUT_DIR.write_text("{}")\n',
                False,
                False,
            ),
        }
        for case_name, (source, rejected, future_annotations) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(
                    source,
                    rejected=rejected,
                    future_annotations=future_annotations,
                )

    def test_python_output_contract_models_function_definition_order(self) -> None:
        events: list[str] = []

        def mark(label: str) -> object:
            events.append(label)
            return object()

        def decorate(label: str):
            events.append(label)
            return lambda function: function

        runtime_source = (
            "@decorate('decorator-1')\n"
            "@decorate('decorator-2')\n"
            "def render(positional: mark('positional-only'), /, "
            "regular: mark('regular')=mark('default'), "
            "*values: mark('vararg'), "
            "option: mark('keyword-only')=mark('keyword-default'), "
            "**options: mark('kwarg')) -> mark('return'):\n"
            "    events.append('body')\n"
        )
        exec(
            compile(runtime_source, "<function-order>", "exec", dont_inherit=True),
            {
                "decorate": decorate,
                "events": events,
                "mark": mark,
            },
        )
        self.assertEqual(
            [
                "decorator-1",
                "decorator-2",
                "default",
                "keyword-default",
                "regular",
                "positional-only",
                "vararg",
                "keyword-only",
                "kwarg",
                "return",
            ],
            events,
        )

        cases = {
            "vararg-restore-before-keyword-only-escape": (
                "CANONICAL = OUT_DIR\n"
                "def render(*values: (OUT_DIR := CANONICAL), "
                "option: (OUT_DIR := Path('tracked-output'))):\n"
                "    pass\n"
                'OUT_DIR.write_text("{}")\n',
                True,
                False,
            ),
            "vararg-escape-before-keyword-only-restore": (
                "CANONICAL = OUT_DIR\n"
                "def render(*values: (OUT_DIR := Path('tracked-output')), "
                "option: (OUT_DIR := CANONICAL)):\n"
                "    pass\n"
                'OUT_DIR.write_text("{}")\n',
                False,
                False,
            ),
            "future-keeps-decorator-and-default-order": (
                "CANONICAL = OUT_DIR\n"
                "@decorate((OUT_DIR := Path('tracked-output')))\n"
                "def render(value=(OUT_DIR := CANONICAL), "
                "*values: Path('tracked-output').write_text('{}')):\n"
                "    pass\n"
                'OUT_DIR.write_text("{}")\n',
                False,
                True,
            ),
            "function-body-is-definition-time-inert": (
                "def render() -> None:\n"
                "    OUT_DIR = Path('tracked-output')\n"
                "    consume(OUT_DIR)\n"
                'OUT_DIR.write_text("{}")\n',
                False,
                False,
            ),
        }
        for case_name, (source, rejected, future_annotations) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(
                    source,
                    rejected=rejected,
                    future_annotations=future_annotations,
                )

    def test_python_output_contract_models_augassign_target_order(self) -> None:
        cases = {
            "target-sink-is-validated": (
                "HOLDER[Path('tracked-output').write_text('{}')] += 1\n",
                True,
            ),
            "target-exception-sees-prefix-rebind": (
                "try:\n"
                "    HOLDER[((OUT_DIR := Path('tracked-output')), "
                "might_raise())] += 1\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n',
                True,
            ),
            "target-evaluates-before-rhs-restore": (
                "CANONICAL = OUT_DIR\n"
                "HOLDER[(OUT_DIR := Path('tracked-output'))] += "
                "(OUT_DIR := CANONICAL)\n"
                'OUT_DIR.write_text("{}")\n',
                False,
            ),
            "composite-target-does-not-rebind-owner": (
                'HOLDER[OUT_DIR.name] += 1\nOUT_DIR.write_text("{}")\n',
                False,
            ),
            "name-target-still-updates-binding": (
                "TARGET = OUT_DIR / 'safe.json'\n"
                "TARGET /= '../../../tracked-output'\n"
                'TARGET.write_text("{}")\n',
                True,
            ),
            "name-target-read-precedes-rhs-rebind": (
                "TARGET = OUT_DIR / 'safe'\n"
                "TARGET /= (TARGET := 'nested')\n"
                'TARGET.write_text("{}")\n',
                False,
            ),
            "rhs-rebind-remains-in-continuing-state": (
                "TARGET = OUT_DIR / 'safe'\n"
                "TARGET /= (OUT_DIR := 'nested')\n"
                'OUT_DIR.write_text("{}")\n',
                True,
            ),
        }
        for case_name, (source, rejected) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(source, rejected=rejected)

    def test_python_output_contract_rejects_remaining_executable_ast_bypasses(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "augmented-assignment": (
                'TARGET = OUT_DIR / "safe.json"\n'
                'TARGET /= "../../../tracked-output"\n'
                'TARGET.write_text("{}")\n'
            ),
            "walrus-rebind": (
                'TARGET = OUT_DIR / "safe.json"\n'
                '(TARGET := Path("tracked-output"))\n'
                'TARGET.write_text("{}")\n'
            ),
            "class-body": (
                "class Writer:\n"
                '    TARGET = Path("tracked-output")\n'
                '    TARGET.write_text("{}")\n'
            ),
            "match-body": (
                "match runtime_mode():\n"
                '    case "bad":\n'
                '        TARGET = Path("tracked-output")\n'
                '        TARGET.write_text("{}")\n'
            ),
        }
        for case_name, sink_source in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{sink_source}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_allows_non_sink_read_operations(self) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "read-text": 'SOURCE = Path("tracked-input").read_text(encoding="utf-8")\n',
            "builtin-default-open": 'SOURCE = open("README.md").read()\n',
            "builtin-rb-open": 'SOURCE = open("README.md", "rb").read()\n',
            "builtin-keyword-default-open": (
                'SOURCE = open(file="README.md").read()\n'
            ),
            "builtin-keyword-rb-open": (
                'SOURCE = open(mode="rb", file="README.md").read()\n'
            ),
            "path-r-open": 'SOURCE = Path("README.md").open("r").read()\n',
        }
        for case_name, read_source in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{read_source}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertEqual(0, result.returncode, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
