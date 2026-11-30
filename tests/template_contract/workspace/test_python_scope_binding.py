#!/usr/bin/env python3
"""Verify scope, rebinding, and comprehension handling in the Python contract."""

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


class PythonScopeBindingTests(WorkspacePathTestCase):
    def test_python_output_contract_allows_canonical_owner_child_sinks(self) -> None:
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
                "OUT_DIR.mkdir(parents=True, exist_ok=True)\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_python_output_contract_rejects_non_owner_write_sinks(self) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "direct-relative": 'Path("tracked-output").write_text("{}")\n',
            "relative-alias": (
                'TARGET_DIR = Path("tracked-output")\nTARGET_DIR.write_text("{}")\n'
            ),
            "unresolved-call": 'unknown_path().write_text("{}")\n',
            "path-open-write": 'Path("tracked-output").open("w")\n',
            "builtin-open-append": 'open("tracked-output", "a")\n',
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

    def test_python_output_contract_rejects_function_scope_masking_module_sink(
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
                "def configure() -> None:\n"
                '    TARGET = OUT_DIR / "safe.json"\n'
                'TARGET.write_text("{}")\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_rejects_declared_scope_rebindings(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "class-global-assignment": (
                "class OwnerReset:\n"
                "    global OUT_DIR\n"
                '    OUT_DIR = Path("DECLARED_CLASS_ESCAPE")\n'
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "called-function-global-assignment": (
                "def reset_owner() -> None:\n"
                "    global OUT_DIR\n"
                '    OUT_DIR = Path("DECLARED_FUNCTION_ESCAPE")\n'
                "reset_owner()\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "called-nested-nonlocal-assignment": (
                "def write_report() -> None:\n"
                '    target = OUT_DIR / "safe.json"\n'
                "    def reset_target() -> None:\n"
                "        nonlocal target\n"
                '        target = Path("DECLARED_NONLOCAL_ESCAPE")\n'
                "    reset_target()\n"
                '    target.write_text("{}")\n'
                "write_report()\n"
            ),
            "global-augmented-assignment": (
                "def reset_owner() -> None:\n"
                "    global OUT_DIR\n"
                "    OUT_DIR /= dynamic_component()\n"
            ),
            "global-named-expression": (
                "def reset_owner() -> None:\n"
                "    global OUT_DIR\n"
                '    (OUT_DIR := Path("DECLARED_NAMEDEXPR_ESCAPE"))\n'
            ),
            "global-for-target": (
                "def reset_owner() -> None:\n"
                "    global OUT_DIR\n"
                "    for OUT_DIR in candidate_paths():\n"
                "        pass\n"
            ),
            "global-with-target": (
                "def reset_owner() -> None:\n"
                "    global OUT_DIR\n"
                "    with output_context() as OUT_DIR:\n"
                "        pass\n"
            ),
            "global-import-binding": (
                "def reset_owner() -> None:\n"
                "    global OUT_DIR\n"
                "    import elsewhere as OUT_DIR\n"
            ),
            "global-delete": (
                "def reset_owner() -> None:\n    global OUT_DIR\n    del OUT_DIR\n"
            ),
            "global-exception-binding": (
                "def reset_owner() -> None:\n"
                "    global OUT_DIR\n"
                "    try:\n"
                "        pass\n"
                "    except OSError as OUT_DIR:\n"
                "        pass\n"
            ),
            "global-match-binding": (
                "def reset_owner(value) -> None:\n"
                "    global OUT_DIR\n"
                "    match value:\n"
                '        case {"path": OUT_DIR}:\n'
                "            pass\n"
            ),
            "global-definition-binding": (
                "def reset_owner() -> None:\n"
                "    global OUT_DIR\n"
                "    def OUT_DIR() -> None:\n"
                "        pass\n"
            ),
        }
        for case_name, scope_source in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{scope_source}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                output = result.stdout + result.stderr
                self.assertIn("[PATH_AGREEMENT]", output)
                self.assertNotIn("DECLARED_", output)

    def test_python_output_contract_allows_local_shadows_and_read_only_declarations(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "class-local-shadow": (
                "class LocalSettings:\n"
                '    OUT_DIR = Path("CLASS_LOCAL_ONLY")\n'
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "read-only-global": (
                "def owner_name() -> str:\n"
                "    global OUT_DIR\n"
                "    return OUT_DIR.name\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
            "read-only-nonlocal": (
                "def report_name() -> str:\n"
                '    target = OUT_DIR / "repo_map.json"\n'
                "    def target_name() -> str:\n"
                "        nonlocal target\n"
                "        return target.name\n"
                "    return target_name()\n"
                'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
            ),
        }
        for case_name, scope_source in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{scope_source}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_python_output_contract_isolates_lazy_and_nested_scopes(self) -> None:
        cases = {
            "lambda-body-not-executed-at-definition": (
                "try:\n"
                "    callback = lambda: (OUT_DIR := Path('tracked-output'))\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n',
                False,
            ),
            "discarded-generator-body-is-lazy": (
                "try:\n"
                "    ((OUT_DIR := Path('tracked-output')) for _ in [0])\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n',
                False,
            ),
            "empty-generator-filter-is-lazy": (
                "try:\n"
                "    ((OUT_DIR := Path('tracked-output')) "
                "for _ in [] if (OUT_DIR := Path('tracked-output')))\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n',
                False,
            ),
            "generator-first-iterable-is-eager": (
                "try:\n"
                "    REPORTS = (item for item in "
                "(Path('tracked-output').write_text('{}'),))\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n',
                True,
            ),
            "class-local-binding-is-isolated": (
                "try:\n"
                "    class Writer:\n"
                "        OUT_DIR = Path('tracked-output')\n"
                "        might_raise()\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n',
                False,
            ),
            "class-base-expression-is-outer-evaluation": (
                "try:\n"
                "    class Writer(base((OUT_DIR := Path('tracked-output')), "
                "might_raise())):\n"
                "        pass\n"
                "except Exception:\n"
                '    OUT_DIR.write_text("{}")\n',
                True,
            ),
        }
        for case_name, (source, rejected) in cases.items():
            with self.subTest(case_name=case_name):
                self.assert_python_contract_fixture(source, rejected=rejected)

    def test_python_output_contract_preserves_function_comprehension_target_scope(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "list": '[OUT_DIR.name for OUT_DIR in [Path("tracked-input")]]\n',
            "set": '{OUT_DIR.name for OUT_DIR in [Path("tracked-input")]}\n',
            "dict": ('{OUT_DIR.name: 1 for OUT_DIR in [Path("tracked-input")]}\n'),
            "generator": ('(OUT_DIR.name for OUT_DIR in [Path("tracked-input")])\n'),
        }
        for case_name, comprehension in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                source = (
                    f"{owner_line}\n"
                    "def render() -> None:\n"
                    f"    {comprehension}"
                    '    OUT_DIR.joinpath("repo_map.json").write_text("{}")\n'
                )
                compile(source, relative, "exec", dont_inherit=True)
                producer.write_text(source, encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_python_output_contract_rejects_expression_scope_and_import_rebinding(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "comprehension-shadow": (
                '[OUT_DIR.write_text("{}") for OUT_DIR in [Path("tracked-output")]]\n'
            ),
            "lambda-shadow": (
                '(lambda OUT_DIR: OUT_DIR.write_text("{}"))(Path("tracked-output"))\n'
            ),
            "import-rebind": (
                'import elsewhere as OUT_DIR\nOUT_DIR.write_text("{}")\n'
            ),
            "from-import-rebind": (
                'from elsewhere import OUT_DIR\nOUT_DIR.write_text("{}")\n'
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

    def test_python_output_contract_rejects_comprehension_walrus_rebinding(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "list": ('[(OUT_DIR := Path("tracked-output")) for _ in records()]\n'),
            "set": ('{(OUT_DIR := Path("tracked-output")) for _ in records()}\n'),
            "dict": (
                '{key: (OUT_DIR := Path("tracked-output")) for key in records()}\n'
            ),
        }
        for case_name, comprehension in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f'{owner_line}\n{comprehension}OUT_DIR.write_text("{{}}")\n',
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_preserves_comprehension_local_scope_and_owner(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "local-generator-target": (
                '[OUT_DIR.name for OUT_DIR in [Path("tracked-input")]]\n'
            ),
            "canonical-owner-read": (
                '[(TARGET := OUT_DIR / "item.json") for _ in range(1)]\n'
            ),
            "discarded-generator-walrus": (
                '((OUT_DIR := Path("tracked-output")) for _ in records())\n'
            ),
        }
        for case_name, comprehension in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{comprehension}"
                    'OUT_DIR.joinpath("repo_map.json").write_text("{}")\n',
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_python_output_contract_rejects_comprehension_filter_skip_rebinding(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        filter_source = 'if (OUT_DIR := Path("tracked-output")) and False'
        cases = {
            "list": (f"[(OUT_DIR := CANONICAL) for _ in [0] {filter_source}]\n"),
            "set": (f"{{(OUT_DIR := CANONICAL) for _ in [0] {filter_source}}}\n"),
            "dict": (f"{{_: (OUT_DIR := CANONICAL) for _ in [0] {filter_source}}}\n"),
            "consumed-generator": (
                f"list((OUT_DIR := CANONICAL) for _ in [0] {filter_source})\n"
            ),
        }
        for case_name, comprehension in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\nCANONICAL = OUT_DIR\n{comprehension}"
                    'OUT_DIR.write_text("{}")\n',
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_rejects_expression_short_circuit_rebinding(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "bool-op": (
                '((OUT_DIR := Path("tracked-output")) and False '
                "and (OUT_DIR := CANONICAL))\n"
            ),
            "if-expression": (
                '(OUT_DIR := Path("tracked-output")) if True '
                "else (OUT_DIR := CANONICAL)\n"
            ),
            "chained-compare": (
                'Path("different") == (OUT_DIR := Path("tracked-output")) '
                "== (OUT_DIR := CANONICAL)\n"
            ),
        }
        for case_name, expression in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\nCANONICAL = OUT_DIR\n{expression}"
                    'OUT_DIR.write_text("{}")\n',
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_preserves_convergent_expression_owners(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "unconditional-tuple-restore": (
                '((OUT_DIR := Path("tracked-output")), (OUT_DIR := CANONICAL))\n'
            ),
            "if-expression-converges": (
                "(OUT_DIR := CANONICAL) if runtime_condition() "
                "else (OUT_DIR := CANONICAL)\n"
            ),
            "bool-op-converges": (
                "(OUT_DIR := CANONICAL) and (OUT_DIR := CANONICAL)\n"
            ),
            "compare-converges": (
                "(OUT_DIR := CANONICAL) == (OUT_DIR := CANONICAL) "
                "== (OUT_DIR := CANONICAL)\n"
            ),
            "generator-target-local": (
                "tuple(OUT_DIR.name for OUT_DIR in [Path('tracked-input')])\n"
            ),
        }
        for case_name, expression in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\nCANONICAL = OUT_DIR\n{expression}"
                    'OUT_DIR.write_text("{}")\n',
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_python_output_contract_rejects_nested_comprehension_rebinding(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "nested-list": (
                '[([(OUT_DIR := Path("tracked-output")) for _ in [0]], '
                'OUT_DIR.write_text("{}")) for outer in [0]]\n'
            ),
            "nested-set": (
                '[({(OUT_DIR := Path("tracked-output")) for _ in [0]}, '
                'OUT_DIR.write_text("{}")) for outer in [0]]\n'
            ),
            "nested-dict": (
                '[({_: (OUT_DIR := Path("tracked-output")) for _ in [0]}, '
                'OUT_DIR.write_text("{}")) for outer in [0]]\n'
            ),
            "consumed-nested-generator": (
                '[(list((OUT_DIR := Path("tracked-output")) for _ in [0]), '
                'OUT_DIR.write_text("{}")) for outer in [0]]\n'
            ),
        }
        for case_name, expression in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{expression}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_preserves_nested_local_bindings(self) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "lambda-local": (
                '[((lambda OUT_DIR: OUT_DIR.name)(Path("tracked-input")), '
                'OUT_DIR.write_text("{}")) for _ in [0]]\n'
            ),
            "nested-generator-target": (
                '[(list(OUT_DIR.name for OUT_DIR in [Path("tracked-input")]), '
                'OUT_DIR.write_text("{}")) for _ in [0]]\n'
            ),
        }
        for case_name, expression in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{expression}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_python_output_contract_rejects_call_receiver_order_masking(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "write-text": (
                'OUT_DIR.write_text("{}", '
                'encoding=((OUT_DIR := CANONICAL) and "utf-8"))\n'
            ),
            "touch": ("OUT_DIR.touch(exist_ok=((OUT_DIR := CANONICAL) and True))\n"),
            "path-open": (
                'OUT_DIR.joinpath("unsafe.json").open('
                'mode=((OUT_DIR := CANONICAL) and "w"))\n'
            ),
            "builtin-open": (
                'open(OUT_DIR / "unsafe.json", mode=((OUT_DIR := CANONICAL) and "w"))\n'
            ),
        }
        for case_name, call_source in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\nCANONICAL = OUT_DIR\n"
                    '(OUT_DIR := Path("tracked-output"))\n'
                    f"{call_source}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_output_contract_preserves_canonical_call_receivers(
        self,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        cases = {
            "write-text": (
                'OUT_DIR.write_text("{}", encoding=((OUT_DIR := '
                'Path("tracked-output")) and "utf-8"))\n'
            ),
            "touch": (
                "OUT_DIR.touch(exist_ok=((OUT_DIR := "
                'Path("tracked-output")) and True))\n'
            ),
            "path-open": (
                'OUT_DIR.joinpath("safe.json").open(mode=((OUT_DIR := '
                'Path("tracked-output")) and "w"))\n'
            ),
            "builtin-open": (
                'open(OUT_DIR / "safe.json", mode=((OUT_DIR := '
                'Path("tracked-output")) and "w"))\n'
            ),
        }
        for case_name, call_source in cases.items():
            with (
                self.subTest(case_name=case_name),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / relative
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    f"{owner_line}\n{call_source}",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertEqual(0, result.returncode, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
