#!/usr/bin/env python3
"""Evaluate Python path expressions and scope writes without executing the module."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import ast
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/validation"))

from workspace_constants import (  # noqa: E402
    GENERIC_BOUNDARIES,
    PYTHON_OUTPUT_CONTRACTS,
    WORKSPACE_PREFIX,
)
from workspace_shell_tokens import (  # noqa: E402
    extract_workspace_tokens,
    registered_token,
    token_matches_allowed_prefix,
)

PythonPathValue = tuple[str, tuple[str, ...]]

_CANONICAL_PREFIX_ASSIGNMENTS = {"WORKSPACE_PREFIX"}
_GRAMMAR_ASSIGNMENTS = {
    "WORKSPACE_START_RE",
    "WORKSPACE_TOKEN_RE",
}
_REGISTRY_ASSIGNMENTS = {
    "PATH_ALLOWED_PREFIXES",
    "PATH_REQUIREMENTS",
    "PYTHON_OUTPUT_CONTRACTS",
}


@dataclass(frozen=True, slots=True)
class PythonWorkspaceOccurrence:
    """A structural token bound to the source span of its owning AST constant."""

    value: str
    literal: str
    lineno: int
    col_offset: int
    end_lineno: int
    end_col_offset: int


def _node_span(node: ast.AST) -> tuple[int, int, int, int]:
    return (
        node.lineno,
        node.col_offset,
        node.end_lineno,
        node.end_col_offset,
    )


def _assignment_name(statement: ast.stmt) -> str | None:
    if isinstance(statement, ast.Assign):
        names = [
            target.id for target in statement.targets if isinstance(target, ast.Name)
        ]
        return names[0] if len(names) == 1 else None
    if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
        return statement.target.id
    return None


def _assignment_value(statement: ast.stmt) -> ast.AST | None:
    if isinstance(statement, (ast.Assign, ast.AnnAssign)):
        return statement.value
    return None


def _constant_tokens(node: ast.AST) -> list[PythonWorkspaceOccurrence]:
    tokens: list[PythonWorkspaceOccurrence] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, str):
            lineno, col_offset, end_lineno, end_col_offset = _node_span(child)
            tokens.extend(
                PythonWorkspaceOccurrence(
                    token.value,
                    child.value,
                    lineno,
                    col_offset,
                    end_lineno,
                    end_col_offset,
                )
                for token in extract_workspace_tokens(child.value)
            )
    return tokens


def _output_contract_root_spans(node: ast.AST) -> set[tuple[int, int, int, int]]:
    """Return roots from exact ``PYTHON_OUTPUT_CONTRACTS`` value tuples."""

    allowed_spans: set[tuple[int, int, int, int]] = set()
    if not isinstance(node, ast.Dict):
        return allowed_spans
    for key, contract in zip(node.keys, node.values, strict=True):
        if not (
            isinstance(key, ast.Constant)
            and isinstance(key.value, str)
            and isinstance(contract, ast.Tuple)
            and len(contract.elts) == 3
            and all(
                isinstance(element, ast.Constant) and isinstance(element.value, str)
                for element in contract.elts[:2]
            )
            and isinstance(contract.elts[2], ast.Tuple)
        ):
            continue
        path_parts = contract.elts[2]
        values = [
            element.value
            for element in path_parts.elts
            if isinstance(element, ast.Constant) and isinstance(element.value, str)
        ]
        if (
            len(values) != len(path_parts.elts)
            or not values
            or values[0] != WORKSPACE_PREFIX
        ):
            continue
        if registered_token("/".join(values)):
            allowed_spans.add(_node_span(path_parts.elts[0]))
    return allowed_spans


def structural_python_workspace_tokens(
    relative: str,
    text: str,
) -> set[PythonWorkspaceOccurrence]:
    """Return exact AST-owned workspace tokens that are declarations, not paths."""

    try:
        tree = ast.parse(text, filename=relative)
    except SyntaxError:
        return set()
    allowed: set[PythonWorkspaceOccurrence] = set()
    is_registry_owner = relative == "scripts/validation/workspace_constants.py"
    is_exclusion_owner = relative == "scripts/lib/stack_discovery.py"
    contract = PYTHON_OUTPUT_CONTRACTS.get(relative)
    for statement in tree.body:
        name = _assignment_name(statement)
        value = _assignment_value(statement)
        if name is None or value is None:
            continue
        tokens = _constant_tokens(value)
        if is_registry_owner and name in _CANONICAL_PREFIX_ASSIGNMENTS:
            allowed.update(
                token
                for token in tokens
                if token.literal == WORKSPACE_PREFIX and token.value == WORKSPACE_PREFIX
            )
            continue
        if is_exclusion_owner and name == "EXCLUDED_PARTS":
            allowed.update(
                token
                for token in tokens
                if token.literal == WORKSPACE_PREFIX and token.value == WORKSPACE_PREFIX
            )
            continue
        if is_registry_owner and name == "GENERIC_BOUNDARIES":
            allowed.update(
                token for token in tokens if token.value in GENERIC_BOUNDARIES
            )
            continue
        if is_registry_owner and name in _GRAMMAR_ASSIGNMENTS:
            allowed.update(
                token
                for token in tokens
                if token.value == WORKSPACE_PREFIX
                or token.value in GENERIC_BOUNDARIES
                or (
                    token.value.startswith(f"{WORKSPACE_PREFIX}(")
                    and f"{WORKSPACE_PREFIX}(?:/" in token.literal
                )
            )
            allowed.update(
                PythonWorkspaceOccurrence(
                    WORKSPACE_PREFIX,
                    token.literal,
                    token.lineno,
                    token.col_offset,
                    token.end_lineno,
                    token.end_col_offset,
                )
                for token in tokens
                if token.value.startswith(f"{WORKSPACE_PREFIX}(")
                and f"{WORKSPACE_PREFIX}(?:/" in token.literal
            )
            continue
        if is_registry_owner and name in _REGISTRY_ASSIGNMENTS:
            output_contract_root_spans = (
                _output_contract_root_spans(value)
                if name == "PYTHON_OUTPUT_CONTRACTS"
                else set()
            )
            allowed.update(
                token
                for token in tokens
                if registered_token(token.value)
                or token.value in GENERIC_BOUNDARIES
                or (
                    token.value == WORKSPACE_PREFIX
                    and (
                        (
                            token.lineno,
                            token.col_offset,
                            token.end_lineno,
                            token.end_col_offset,
                        )
                        in output_contract_root_spans
                    )
                )
            )
            continue
        if contract is None or name != contract[0]:
            continue
        expected_base, expected_parts = contract[1:]
        seed = {expected_base: (expected_base, ())}
        if evaluate_python_path(value, seed) == (expected_base, expected_parts):
            allowed.update(token for token in tokens if token.value == WORKSPACE_PREFIX)
    return allowed


def append_python_path_parts(
    value: PythonPathValue, additions: tuple[str, ...]
) -> PythonPathValue:
    base, parts = value
    expanded: list[str] = list(parts)
    for addition in additions:
        expanded.extend(addition.split("/"))
    return base, tuple(expanded)


def python_string_value(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.NamedExpr):
        return python_string_value(node.value)
    return None


def evaluate_python_path(
    node: ast.AST,
    environment: dict[str, PythonPathValue],
) -> PythonPathValue | None:
    if isinstance(node, ast.Name):
        return environment.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        right = python_string_value(node.right)
        if right is None:
            return None
        left = evaluate_python_path(node.left, environment)
        if left is not None:
            return append_python_path_parts(left, (right,))
        return None
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        value = evaluate_python_path(node.value, environment)
        if value is None or not value[1]:
            return None
        return value[0], value[1][:-1]
    if (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "parents"
        and isinstance(node.slice, ast.Constant)
        and isinstance(node.slice.value, int)
        and not isinstance(node.slice.value, bool)
        and node.slice.value >= 0
    ):
        value = evaluate_python_path(node.value.value, environment)
        remove = node.slice.value + 1
        if value is None or len(value[1]) < remove:
            return None
        return value[0], value[1][:-remove]
    if not isinstance(node, ast.Call) or node.keywords:
        return None
    if isinstance(node.func, ast.Attribute) and node.func.attr == "joinpath":
        value = evaluate_python_path(node.func.value, environment)
        if value is None or not all(
            isinstance(argument, ast.Constant) and isinstance(argument.value, str)
            for argument in node.args
        ):
            return None
        return append_python_path_parts(
            value, tuple(argument.value for argument in node.args)
        )
    if (
        isinstance(node.func, ast.Name)
        and node.func.id in {"Path", "PurePath", "PosixPath"}
        and node.args
        and all(
            isinstance(argument, ast.Constant) and isinstance(argument.value, str)
            for argument in node.args
        )
    ):
        return append_python_path_parts(
            ("RELATIVE", ()), tuple(argument.value for argument in node.args)
        )
    return None


def top_level_assignment_values(tree: ast.Module, variable: str) -> list[ast.AST]:
    values: list[ast.AST] = []
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == variable
            for target in statement.targets
        ):
            values.append(statement.value)
        elif (
            isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
            and statement.target.id == variable
            and statement.value is not None
        ):
            values.append(statement.value)
    return values


def python_value_token(value: PythonPathValue) -> str | None:
    _, parts = value
    if WORKSPACE_PREFIX not in parts:
        return None
    return "/".join(parts[parts.index(WORKSPACE_PREFIX) :])


def references_workspace_value(
    node: ast.AST, environment: dict[str, PythonPathValue]
) -> bool:
    class EagerReferenceFinder(ast.NodeVisitor):
        def __init__(self) -> None:
            self.found = False

        def visit_Name(self, child: ast.Name) -> None:  # noqa: N802
            if (
                child.id in environment
                and python_value_token(environment[child.id]) is not None
            ):
                self.found = True

        def visit_Lambda(self, child: ast.Lambda) -> None:  # noqa: N802
            for default in [
                *child.args.defaults,
                *[value for value in child.args.kw_defaults if value is not None],
            ]:
                self.visit(default)

        def visit_GeneratorExp(  # noqa: N802
            self, child: ast.GeneratorExp
        ) -> None:
            if child.generators:
                self.visit(child.generators[0].iter)

    finder = EagerReferenceFinder()
    finder.visit(node)
    return finder.found


def python_path_error(
    relative: str,
    value: PythonPathValue,
    prefixes: tuple[str, ...],
) -> str | None:
    token = python_value_token(value)
    if token is None:
        return None
    if not registered_token(token) or not token_matches_allowed_prefix(token, prefixes):
        return (
            f"[PATH_AGREEMENT] {relative}: resolved Python output path "
            "disagrees with its registered owner"
        )
    return None


def python_open_is_write(call: ast.Call, positional_mode_index: int) -> bool:
    if any(keyword.arg is None for keyword in call.keywords) or any(
        isinstance(argument, ast.Starred) for argument in call.args
    ):
        return True
    mode_nodes = [keyword.value for keyword in call.keywords if keyword.arg == "mode"]
    if len(call.args) > positional_mode_index:
        mode_nodes.append(call.args[positional_mode_index])
    if not mode_nodes:
        return False
    if len(mode_nodes) != 1:
        return True
    mode_node = mode_nodes[0]
    if not isinstance(mode_node, ast.Constant) or not isinstance(mode_node.value, str):
        return True
    return mode_node.value not in {"r", "rb", "rt", "br", "tr"}


def python_builtin_open_target(call: ast.Call) -> tuple[ast.AST | None, bool]:
    if any(keyword.arg is None for keyword in call.keywords) or any(
        isinstance(argument, ast.Starred) for argument in call.args
    ):
        return None, True
    file_keywords = [
        keyword.value for keyword in call.keywords if keyword.arg == "file"
    ]
    positional_targets = call.args[:1]
    candidates = [*positional_targets, *file_keywords]
    if len(candidates) != 1:
        return None, True
    return candidates[0], False


def python_assignment_names(target: ast.AST) -> set[str]:
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.List, ast.Tuple)):
        return {
            name for element in target.elts for name in python_assignment_names(element)
        }
    return set()


def python_assignment_target_expressions(target: ast.AST) -> list[ast.AST]:
    if isinstance(target, ast.Attribute):
        return [target.value]
    if isinstance(target, ast.Subscript):
        return [target.value, target.slice]
    if isinstance(target, ast.Starred):
        return python_assignment_target_expressions(target.value)
    if isinstance(target, (ast.List, ast.Tuple)):
        return [
            expression
            for element in target.elts
            for expression in python_assignment_target_expressions(element)
        ]
    return []


def python_assignment_target_consumes_iterable(target: ast.AST) -> bool:
    return isinstance(target, (ast.List, ast.Tuple))


def python_assignment_element_values(
    target: ast.List | ast.Tuple,
    value: ast.AST | None,
) -> list[ast.AST | None]:
    unknown = [None] * len(target.elts)
    if not isinstance(value, (ast.List, ast.Tuple)) or any(
        isinstance(element, ast.Starred) for element in value.elts
    ):
        return unknown
    starred = [
        index
        for index, element in enumerate(target.elts)
        if isinstance(element, ast.Starred)
    ]
    if not starred:
        return list(value.elts) if len(target.elts) == len(value.elts) else unknown
    if len(starred) != 1 or len(value.elts) < len(target.elts) - 1:
        return unknown
    star_index = starred[0]
    trailing = len(target.elts) - star_index - 1
    star_end = len(value.elts) - trailing if trailing else len(value.elts)
    return [
        *value.elts[:star_index],
        ast.List(elts=list(value.elts[star_index:star_end]), ctx=ast.Load()),
        *(value.elts[star_end:] if trailing else []),
    ]


def python_match_pattern_names(pattern: ast.pattern) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(pattern):
        if isinstance(node, ast.MatchAs) and node.name is not None:
            names.add(node.name)
        elif isinstance(node, ast.MatchStar) and node.name is not None:
            names.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest is not None:
            names.add(node.rest)
    return names


def python_match_pattern_is_irrefutable(pattern: ast.pattern) -> bool:
    if isinstance(pattern, ast.MatchAs):
        return pattern.pattern is None or python_match_pattern_is_irrefutable(
            pattern.pattern
        )
    if isinstance(pattern, ast.MatchOr):
        return any(
            python_match_pattern_is_irrefutable(child) for child in pattern.patterns
        )
    return False


class ScopeLocalNameCollector(ast.NodeVisitor):
    def __init__(self) -> None:
        self.names: set[str] = set()

    def visit_Name(self, node: ast.Name) -> None:  # noqa: N802
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.names.add(node.id)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        self.names.add(node.name)

    def visit_AsyncFunctionDef(  # noqa: N802
        self, node: ast.AsyncFunctionDef
    ) -> None:
        self.names.add(node.name)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # noqa: N802
        self.names.add(node.name)

    def visit_Import(self, node: ast.Import) -> None:  # noqa: N802
        self.names.update(
            alias.asname or alias.name.split(".", 1)[0] for alias in node.names
        )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:  # noqa: N802
        self.names.update(
            alias.asname or alias.name for alias in node.names if alias.name != "*"
        )

    def visit_Lambda(self, node: ast.Lambda) -> None:  # noqa: N802
        return

    def _visit_comprehension(
        self,
        node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
    ) -> None:
        for generator in node.generators:
            self.visit(generator.iter)
            for condition in generator.ifs:
                self.visit(condition)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)

    def visit_ListComp(self, node: ast.ListComp) -> None:  # noqa: N802
        self._visit_comprehension(node)

    def visit_SetComp(self, node: ast.SetComp) -> None:  # noqa: N802
        self._visit_comprehension(node)

    def visit_DictComp(self, node: ast.DictComp) -> None:  # noqa: N802
        self._visit_comprehension(node)

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:  # noqa: N802
        self._visit_comprehension(node)


class DeclaredScopeWriteCollector(ast.NodeVisitor):
    def __init__(self) -> None:
        self.declared_names: set[str] = set()
        self.written_names: set[str] = set()
        self.has_wildcard_import = False

    def visit_Global(self, node: ast.Global) -> None:  # noqa: N802
        self.declared_names.update(node.names)

    def visit_Nonlocal(self, node: ast.Nonlocal) -> None:  # noqa: N802
        self.declared_names.update(node.names)

    def visit_Name(self, node: ast.Name) -> None:  # noqa: N802
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.written_names.add(node.id)

    def visit_Import(self, node: ast.Import) -> None:  # noqa: N802
        self.written_names.update(
            alias.asname or alias.name.split(".", 1)[0] for alias in node.names
        )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:  # noqa: N802
        if any(alias.name == "*" for alias in node.names):
            self.has_wildcard_import = True
        self.written_names.update(
            alias.asname or alias.name for alias in node.names if alias.name != "*"
        )

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:  # noqa: N802
        if node.type is not None:
            self.visit(node.type)
        if node.name is not None:
            self.written_names.add(node.name)
        for statement in node.body:
            self.visit(statement)

    def visit_Match(self, node: ast.Match) -> None:  # noqa: N802
        self.visit(node.subject)
        for case in node.cases:
            self.written_names.update(python_match_pattern_names(case.pattern))
            if case.guard is not None:
                self.visit(case.guard)
            for statement in case.body:
                self.visit(statement)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        self.written_names.add(node.name)
        self._visit_function_definition_expressions(node)

    def visit_AsyncFunctionDef(  # noqa: N802
        self, node: ast.AsyncFunctionDef
    ) -> None:
        self.written_names.add(node.name)
        self._visit_function_definition_expressions(node)

    def _visit_function_definition_expressions(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        arguments = [
            *node.args.posonlyargs,
            *node.args.args,
            *node.args.kwonlyargs,
        ]
        expressions = [
            *node.decorator_list,
            *node.args.defaults,
            *[value for value in node.args.kw_defaults if value is not None],
            *[
                argument.annotation
                for argument in arguments
                if argument.annotation is not None
            ],
        ]
        if node.args.vararg is not None and node.args.vararg.annotation is not None:
            expressions.append(node.args.vararg.annotation)
        if node.args.kwarg is not None and node.args.kwarg.annotation is not None:
            expressions.append(node.args.kwarg.annotation)
        if node.returns is not None:
            expressions.append(node.returns)
        expressions.extend(getattr(node, "type_params", ()))
        for expression in expressions:
            self.visit(expression)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # noqa: N802
        self.written_names.add(node.name)
        expressions = [
            *node.decorator_list,
            *node.bases,
            *[keyword.value for keyword in node.keywords],
            *getattr(node, "type_params", ()),
        ]
        for expression in expressions:
            self.visit(expression)

    def visit_Lambda(self, node: ast.Lambda) -> None:  # noqa: N802
        for default in [
            *node.args.defaults,
            *[value for value in node.args.kw_defaults if value is not None],
        ]:
            self.visit(default)

    def _visit_comprehension(
        self,
        node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
    ) -> None:
        for generator in node.generators:
            self.visit(generator.iter)
            for condition in generator.ifs:
                self.visit(condition)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)

    def visit_ListComp(self, node: ast.ListComp) -> None:  # noqa: N802
        self._visit_comprehension(node)

    def visit_SetComp(self, node: ast.SetComp) -> None:  # noqa: N802
        self._visit_comprehension(node)

    def visit_DictComp(self, node: ast.DictComp) -> None:  # noqa: N802
        self._visit_comprehension(node)

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:  # noqa: N802
        self._visit_comprehension(node)


def validate_declared_python_scope_writes(relative: str, tree: ast.Module) -> list[str]:
    scope_types = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    for scope in ast.walk(tree):
        if not isinstance(scope, scope_types):
            continue
        collector = DeclaredScopeWriteCollector()
        for statement in scope.body:
            collector.visit(statement)
        if collector.declared_names.intersection(collector.written_names) or (
            collector.declared_names and collector.has_wildcard_import
        ):
            return [
                f"[PATH_AGREEMENT] {relative}: explicit Python scope declarations "
                "cannot rebind or delete output-path state safely"
            ]
    return []


def python_scope_local_names(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
) -> set[str]:
    collector = ScopeLocalNameCollector()
    for statement in function.body:
        collector.visit(statement)
    arguments = [
        *function.args.posonlyargs,
        *function.args.args,
        *function.args.kwonlyargs,
    ]
    collector.names.update(argument.arg for argument in arguments)
    if function.args.vararg is not None:
        collector.names.add(function.args.vararg.arg)
    if function.args.kwarg is not None:
        collector.names.add(function.args.kwarg.arg)
    return collector.names


def merge_python_environments(
    environments: list[dict[str, PythonPathValue]],
) -> dict[str, PythonPathValue]:
    if not environments:
        return {}
    common = set(environments[0])
    for environment in environments[1:]:
        common.intersection_update(environment)
    return {
        name: environments[0][name]
        for name in common
        if all(
            environment[name] == environments[0][name]
            for environment in environments[1:]
        )
    }


def python_iterable_is_definitely_empty(node: ast.AST) -> bool:
    return isinstance(node, (ast.Dict, ast.List, ast.Set, ast.Tuple)) and not (
        node.keys if isinstance(node, ast.Dict) else node.elts
    )


def python_iterable_is_definitely_nonempty(node: ast.AST) -> bool:
    return isinstance(node, (ast.Dict, ast.List, ast.Set, ast.Tuple)) and bool(
        node.keys if isinstance(node, ast.Dict) else node.elts
    )
