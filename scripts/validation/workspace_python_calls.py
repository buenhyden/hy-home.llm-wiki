#!/usr/bin/env python3
"""Validate Python sink calls and expression calls against the registered output paths."""

from __future__ import annotations

from pathlib import Path
import ast
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/validation"))

from workspace_python_values import (  # noqa: E402
    PythonPathValue,
    evaluate_python_path,
    merge_python_environments,
    python_assignment_names,
    python_builtin_open_target,
    python_iterable_is_definitely_empty,
    python_iterable_is_definitely_nonempty,
    python_open_is_write,
    python_path_error,
    python_value_token,
    references_workspace_value,
)


def validate_python_sink_call(
    relative: str,
    call: ast.Call,
    environment: dict[str, PythonPathValue],
    prefixes: tuple[str, ...],
) -> list[str]:
    sink_node: ast.AST | None = None
    sink = False
    sink_methods = {"mkdir", "touch", "write_bytes", "write_text"}
    if isinstance(call.func, ast.Attribute) and call.func.attr in sink_methods:
        sink = True
        sink_node = call.func.value
    elif (
        isinstance(call.func, ast.Attribute)
        and call.func.attr == "open"
        and python_open_is_write(call, 0)
    ):
        sink = True
        sink_node = call.func.value
    elif isinstance(call.func, ast.Name) and call.func.id == "open":
        sink_node, ambiguous = python_builtin_open_target(call)
        if ambiguous:
            return [
                f"[PATH_AGREEMENT] {relative}: builtin open file binding "
                "cannot be resolved safely"
            ]
        sink = python_open_is_write(call, 1)
    if not sink:
        return []
    if sink_node is None:
        return [
            f"[PATH_AGREEMENT] {relative}: Python output sink cannot be "
            "resolved to its registered owner"
        ]
    value = evaluate_python_path(sink_node, environment)
    if value is None:
        return [
            f"[PATH_AGREEMENT] {relative}: Python output sink cannot be "
            "resolved to its registered owner"
        ]
    if python_value_token(value) is None:
        return [
            f"[PATH_AGREEMENT] {relative}: Python output sink is outside "
            "its registered owner"
        ]
    error = python_path_error(relative, value, prefixes)
    return [] if error is None else [error]


def validate_python_expression_calls(
    relative: str,
    expression: ast.AST,
    environment: dict[str, PythonPathValue],
    prefixes: tuple[str, ...],
    exception_environments: list[dict[str, PythonPathValue]] | None = None,
    consume_generator: bool = False,
    generator_already_created: bool = False,
) -> list[str]:
    errors: list[str] = []
    expected_base = next(
        (name for name, value in environment.items() if value == (name, ())),
        "",
    )
    comprehension_types = (
        ast.DictComp,
        ast.GeneratorExp,
        ast.ListComp,
        ast.SetComp,
    )

    def fork_expression_environments(
        expression_environment: dict[str, PythonPathValue],
        walrus_environment: dict[str, PythonPathValue],
    ) -> tuple[
        dict[str, PythonPathValue],
        dict[str, PythonPathValue],
        bool,
    ]:
        same_environment = walrus_environment is expression_environment
        expression_branch = dict(expression_environment)
        walrus_branch = (
            expression_branch if same_environment else dict(walrus_environment)
        )
        return expression_branch, walrus_branch, same_environment

    def merge_expression_environments(
        expression_environment: dict[str, PythonPathValue],
        walrus_environment: dict[str, PythonPathValue],
        expression_states: list[dict[str, PythonPathValue]],
        walrus_states: list[dict[str, PythonPathValue]],
        same_environment: bool,
    ) -> None:
        expression_environment.clear()
        expression_environment.update(merge_python_environments(expression_states))
        if not same_environment:
            walrus_environment.clear()
            walrus_environment.update(merge_python_environments(walrus_states))

    def synchronize_containing_environment(
        expression_environment: dict[str, PythonPathValue],
        walrus_environment: dict[str, PythonPathValue],
        local_names: set[str],
    ) -> None:
        if walrus_environment is expression_environment:
            return
        for name in set(expression_environment) | set(walrus_environment):
            if name in local_names:
                continue
            if name in walrus_environment:
                expression_environment[name] = walrus_environment[name]
            else:
                expression_environment.pop(name, None)

    def record_exception_boundary(
        operation_environment: dict[str, PythonPathValue],
    ) -> None:
        if exception_environments is not None:
            exception_environments.append(dict(operation_environment))

    def consume_direct_generator(
        node: ast.AST,
        expression_environment: dict[str, PythonPathValue],
        walrus_environment: dict[str, PythonPathValue],
        local_names: set[str],
        *,
        already_created: bool = False,
    ) -> bool:
        if not isinstance(node, ast.GeneratorExp):
            return False
        analyze_expression(
            node,
            expression_environment,
            walrus_environment,
            local_names,
            True,
            already_created,
        )
        return True

    def analyze_expression(
        node: ast.AST,
        expression_environment: dict[str, PythonPathValue],
        walrus_environment: dict[str, PythonPathValue] | None = None,
        local_names: set[str] | None = None,
        consume_generator: bool = False,
        generator_already_created: bool = False,
    ) -> None:
        if walrus_environment is None:
            walrus_environment = expression_environment
        if local_names is None:
            local_names = set()
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in expression_environment:
                record_exception_boundary(expression_environment)
            return
        if isinstance(node, ast.BoolOp):
            (
                expression_branch,
                walrus_branch,
                same_environment,
            ) = fork_expression_environments(
                expression_environment,
                walrus_environment,
            )
            expression_states: list[dict[str, PythonPathValue]] = []
            walrus_states: list[dict[str, PythonPathValue]] = []
            for index, value in enumerate(node.values):
                analyze_expression(
                    value,
                    expression_branch,
                    walrus_branch,
                    local_names,
                )
                if index < len(node.values) - 1:
                    record_exception_boundary(expression_branch)
                expression_states.append(dict(expression_branch))
                walrus_states.append(dict(walrus_branch))
            merge_expression_environments(
                expression_environment,
                walrus_environment,
                expression_states,
                walrus_states,
                same_environment,
            )
            return
        if isinstance(node, ast.IfExp):
            analyze_expression(
                node.test,
                expression_environment,
                walrus_environment,
                local_names,
            )
            record_exception_boundary(expression_environment)
            if isinstance(node.test, ast.Constant) and isinstance(
                node.test.value, bool
            ):
                selected = node.body if node.test.value else node.orelse
                analyze_expression(
                    selected,
                    expression_environment,
                    walrus_environment,
                    local_names,
                )
                return
            expression_states = []
            walrus_states = []
            same_environment = walrus_environment is expression_environment
            for branch in (node.body, node.orelse):
                expression_branch = dict(expression_environment)
                walrus_branch = (
                    expression_branch if same_environment else dict(walrus_environment)
                )
                analyze_expression(
                    branch,
                    expression_branch,
                    walrus_branch,
                    local_names,
                )
                expression_states.append(expression_branch)
                walrus_states.append(walrus_branch)
            merge_expression_environments(
                expression_environment,
                walrus_environment,
                expression_states,
                walrus_states,
                same_environment,
            )
            return
        if isinstance(node, ast.Compare):
            (
                expression_branch,
                walrus_branch,
                same_environment,
            ) = fork_expression_environments(
                expression_environment,
                walrus_environment,
            )
            analyze_expression(
                node.left,
                expression_branch,
                walrus_branch,
                local_names,
            )
            record_exception_boundary(expression_branch)
            expression_states = []
            walrus_states = []
            for operator, comparator in zip(node.ops, node.comparators, strict=True):
                consumed = isinstance(operator, (ast.In, ast.NotIn)) and (
                    consume_direct_generator(
                        comparator,
                        expression_branch,
                        walrus_branch,
                        local_names,
                    )
                )
                if not consumed:
                    analyze_expression(
                        comparator,
                        expression_branch,
                        walrus_branch,
                        local_names,
                    )
                record_exception_boundary(expression_branch)
                expression_states.append(dict(expression_branch))
                walrus_states.append(dict(walrus_branch))
            merge_expression_environments(
                expression_environment,
                walrus_environment,
                expression_states,
                walrus_states,
                same_environment,
            )
            return
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values, strict=True):
                if key is not None:
                    analyze_expression(
                        key,
                        expression_environment,
                        walrus_environment,
                        local_names,
                    )
                    record_exception_boundary(expression_environment)
                analyze_expression(
                    value,
                    expression_environment,
                    walrus_environment,
                    local_names,
                )
                record_exception_boundary(expression_environment)
            return
        if isinstance(node, (ast.List, ast.Set, ast.Tuple)):
            for element in node.elts:
                consumed = isinstance(element, ast.Starred) and (
                    consume_direct_generator(
                        element.value,
                        expression_environment,
                        walrus_environment,
                        local_names,
                    )
                )
                if not consumed:
                    analyze_expression(
                        element,
                        expression_environment,
                        walrus_environment,
                        local_names,
                    )
                record_exception_boundary(expression_environment)
            return
        if isinstance(node, ast.Lambda):
            for default in [
                *node.args.defaults,
                *[value for value in node.args.kw_defaults if value is not None],
            ]:
                analyze_expression(
                    default,
                    expression_environment,
                    walrus_environment,
                    local_names,
                )
                record_exception_boundary(expression_environment)
            lambda_environment = dict(expression_environment)
            arguments = [
                *node.args.posonlyargs,
                *node.args.args,
                *node.args.kwonlyargs,
            ]
            for argument in arguments:
                lambda_environment.pop(argument.arg, None)
            if node.args.vararg is not None:
                lambda_environment.pop(node.args.vararg.arg, None)
            if node.args.kwarg is not None:
                lambda_environment.pop(node.args.kwarg.arg, None)
            errors.extend(
                validate_python_expression_calls(
                    relative,
                    node.body,
                    lambda_environment,
                    prefixes,
                )
            )
            return
        if isinstance(node, ast.GeneratorExp) and not consume_generator:
            first_generator = node.generators[0]
            analyze_expression(
                first_generator.iter,
                expression_environment,
                walrus_environment,
                local_names,
            )
            record_exception_boundary(expression_environment)
            lazy_environment = dict(expression_environment)
            lazy_local_names = python_assignment_names(first_generator.target)
            for name in lazy_local_names:
                lazy_environment.pop(name, None)
            for condition in first_generator.ifs:
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        condition,
                        lazy_environment,
                        prefixes,
                    )
                )
            for generator in node.generators[1:]:
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        generator.iter,
                        lazy_environment,
                        prefixes,
                    )
                )
                generator_names = python_assignment_names(generator.target)
                lazy_local_names.update(generator_names)
                for name in generator_names:
                    lazy_environment.pop(name, None)
                for condition in generator.ifs:
                    errors.extend(
                        validate_python_expression_calls(
                            relative,
                            condition,
                            lazy_environment,
                            prefixes,
                        )
                    )
            errors.extend(
                validate_python_expression_calls(
                    relative,
                    node.elt,
                    lazy_environment,
                    prefixes,
                )
            )
            return
        if isinstance(node, ast.GeneratorExp) and python_iterable_is_definitely_empty(
            node.generators[0].iter
        ):
            if not generator_already_created:
                analyze_expression(
                    node.generators[0].iter,
                    expression_environment,
                    walrus_environment,
                    local_names,
                )
                record_exception_boundary(expression_environment)
            return
        if isinstance(node, comprehension_types):
            containing_entry = dict(walrus_environment)
            containing_working = dict(walrus_environment)
            generator_body_must_run = (
                generator_already_created
                and isinstance(node, ast.GeneratorExp)
                and len(node.generators) == 1
                and not node.generators[0].ifs
                and python_iterable_is_definitely_nonempty(node.generators[0].iter)
            )
            containing_states = [] if generator_body_must_run else [containing_entry]
            comprehension_environment = dict(expression_environment)
            comprehension_local_names: set[str] = set()
            for index, generator in enumerate(node.generators):
                if not (
                    generator_already_created
                    and isinstance(node, ast.GeneratorExp)
                    and index == 0
                ):
                    analyze_expression(
                        generator.iter,
                        comprehension_environment,
                        containing_working,
                        comprehension_local_names,
                    )
                    record_exception_boundary(containing_working)
                    containing_states.append(dict(containing_working))
                generator_names = python_assignment_names(generator.target)
                comprehension_local_names.update(generator_names)
                for name in generator_names:
                    comprehension_environment.pop(name, None)
                for condition in generator.ifs:
                    analyze_expression(
                        condition,
                        comprehension_environment,
                        containing_working,
                        comprehension_local_names,
                    )
                    record_exception_boundary(containing_working)
                    containing_states.append(dict(containing_working))
            if isinstance(node, ast.DictComp):
                analyze_expression(
                    node.key,
                    comprehension_environment,
                    containing_working,
                    comprehension_local_names,
                )
                record_exception_boundary(containing_working)
                analyze_expression(
                    node.value,
                    comprehension_environment,
                    containing_working,
                    comprehension_local_names,
                )
                record_exception_boundary(containing_working)
            else:
                analyze_expression(
                    node.elt,
                    comprehension_environment,
                    containing_working,
                    comprehension_local_names,
                )
                if isinstance(node, ast.SetComp):
                    record_exception_boundary(containing_working)
            containing_states.append(dict(containing_working))
            walrus_environment.clear()
            walrus_environment.update(merge_python_environments(containing_states))
            synchronize_containing_environment(
                expression_environment,
                walrus_environment,
                local_names,
            )
            return
        if isinstance(node, ast.NamedExpr):
            analyze_expression(
                node.value,
                expression_environment,
                walrus_environment,
                local_names,
            )
            errors.extend(
                update_python_path_bindings(
                    relative,
                    [node.target],
                    node.value,
                    expression_environment,
                    prefixes,
                    expected_base,
                )
            )
            if walrus_environment is not expression_environment:
                for name in python_assignment_names(node.target):
                    if name in expression_environment:
                        walrus_environment[name] = expression_environment[name]
                    elif name != expected_base:
                        walrus_environment.pop(name, None)
            return
        if isinstance(node, ast.Call):
            analyze_expression(
                node.func,
                expression_environment,
                walrus_environment,
                local_names,
            )
            record_exception_boundary(expression_environment)
            sink_environment = dict(expression_environment)
            builtin_target: ast.AST | None = None
            if isinstance(node.func, ast.Name) and node.func.id == "open":
                builtin_target, _ = python_builtin_open_target(node)
            eager_generator_consumers = {
                "all",
                "any",
                "bytearray",
                "bytes",
                "dict",
                "frozenset",
                "list",
                "max",
                "min",
                "next",
                "set",
                "sorted",
                "sum",
                "tuple",
            }
            consumer_name = (
                node.func.id
                if isinstance(node.func, ast.Name)
                and node.func.id in eager_generator_consumers
                else None
            )
            deferred_generator = (
                node.args[0]
                if consumer_name is not None
                and node.args
                and isinstance(node.args[0], ast.GeneratorExp)
                and (consumer_name not in {"max", "min"} or len(node.args) == 1)
                else None
            )
            for argument in node.args:
                directly_starred_generator = isinstance(argument, ast.Starred) and (
                    consume_direct_generator(
                        argument.value,
                        expression_environment,
                        walrus_environment,
                        local_names,
                    )
                )
                if not directly_starred_generator:
                    analyze_expression(
                        argument,
                        expression_environment,
                        walrus_environment,
                        local_names,
                    )
                record_exception_boundary(expression_environment)
                if argument is builtin_target:
                    sink_environment = dict(expression_environment)
            for keyword in node.keywords:
                analyze_expression(
                    keyword.value,
                    expression_environment,
                    walrus_environment,
                    local_names,
                )
                record_exception_boundary(expression_environment)
                if keyword.value is builtin_target:
                    sink_environment = dict(expression_environment)
            if deferred_generator is not None:
                consume_direct_generator(
                    deferred_generator,
                    expression_environment,
                    walrus_environment,
                    local_names,
                    already_created=True,
                )
                record_exception_boundary(expression_environment)
            record_exception_boundary(expression_environment)
            errors.extend(
                validate_python_sink_call(
                    relative,
                    node,
                    sink_environment,
                    prefixes,
                )
            )
            return
        operation_node = isinstance(
            node,
            (
                ast.Attribute,
                ast.Await,
                ast.BinOp,
                ast.FormattedValue,
                ast.JoinedStr,
                ast.List,
                ast.Subscript,
                ast.Tuple,
                ast.UnaryOp,
                ast.YieldFrom,
            ),
        )
        for child in ast.iter_child_nodes(node):
            analyze_expression(
                child,
                expression_environment,
                walrus_environment,
                local_names,
            )
            if operation_node and isinstance(child, ast.expr):
                record_exception_boundary(expression_environment)

    analyze_expression(
        expression,
        environment,
        consume_generator=consume_generator,
        generator_already_created=generator_already_created,
    )
    return errors


def update_python_path_bindings(
    relative: str,
    targets: list[ast.AST],
    value_node: ast.AST,
    environment: dict[str, PythonPathValue],
    prefixes: tuple[str, ...],
    expected_base: str,
    *,
    value_environment: dict[str, PythonPathValue] | None = None,
) -> list[str]:
    errors: list[str] = []
    evaluation_environment = (
        environment if value_environment is None else value_environment
    )
    value = evaluate_python_path(value_node, evaluation_environment)
    if value is not None:
        error = python_path_error(relative, value, prefixes)
        if error is not None:
            errors.append(error)
    elif references_workspace_value(value_node, evaluation_environment):
        errors.append(
            f"[PATH_AGREEMENT] {relative}: workspace-derived Python path "
            "assignment cannot be resolved safely"
        )
    for target in targets:
        for name in python_assignment_names(target):
            if value is not None:
                environment[name] = value
            elif name != expected_base:
                environment.pop(name, None)
    return errors


class PythonLoopControl:
    def __init__(self) -> None:
        self.break_environments: list[dict[str, PythonPathValue]] = []
        self.continue_environments: list[dict[str, PythonPathValue]] = []
        self.non_fallthrough_environments: set[int] = set()

    def record_break(self, environment: dict[str, PythonPathValue]) -> None:
        self.break_environments.append(dict(environment))
        self.non_fallthrough_environments.add(id(environment))

    def record_continue(self, environment: dict[str, PythonPathValue]) -> None:
        self.continue_environments.append(dict(environment))
        self.non_fallthrough_environments.add(id(environment))

    def record_non_fallthrough(self, environment: dict[str, PythonPathValue]) -> None:
        self.non_fallthrough_environments.add(id(environment))

    def falls_through(self, environment: dict[str, PythonPathValue]) -> bool:
        return id(environment) not in self.non_fallthrough_environments


class CurrentLoopControlCollector(ast.NodeVisitor):
    def __init__(self) -> None:
        self.found = False

    def visit_Break(self, node: ast.Break) -> None:  # noqa: N802
        self.found = True

    def visit_Continue(self, node: ast.Continue) -> None:  # noqa: N802
        self.found = True

    def visit_For(self, node: ast.For) -> None:  # noqa: N802
        for statement in node.orelse:
            self.visit(statement)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:  # noqa: N802
        for statement in node.orelse:
            self.visit(statement)

    def visit_While(self, node: ast.While) -> None:  # noqa: N802
        for statement in node.orelse:
            self.visit(statement)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        return

    def visit_AsyncFunctionDef(  # noqa: N802
        self, node: ast.AsyncFunctionDef
    ) -> None:
        return

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # noqa: N802
        return

    def visit_Lambda(self, node: ast.Lambda) -> None:  # noqa: N802
        return


def try_has_current_loop_control(statement: ast.Try | ast.TryStar) -> bool:
    collector = CurrentLoopControlCollector()
    for child in [
        *statement.body,
        *statement.orelse,
        *statement.finalbody,
        *[child for handler in statement.handlers for child in handler.body],
    ]:
        collector.visit(child)
    return collector.found
