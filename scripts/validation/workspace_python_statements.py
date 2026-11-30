#!/usr/bin/env python3
"""Walk Python statements and report path writes that leave the registered output tree."""

from __future__ import annotations

from pathlib import Path
import ast
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/validation"))

from workspace_python_calls import (  # noqa: E402
    PythonLoopControl,
    try_has_current_loop_control,
    update_python_path_bindings,
    validate_python_expression_calls,
)
from workspace_python_values import (  # noqa: E402
    PythonPathValue,
    merge_python_environments,
    python_assignment_element_values,
    python_assignment_names,
    python_assignment_target_consumes_iterable,
    python_assignment_target_expressions,
    python_match_pattern_is_irrefutable,
    python_match_pattern_names,
    python_scope_local_names,
)


def analyze_python_statements(
    relative: str,
    statements: list[ast.stmt],
    environment: dict[str, PythonPathValue],
    prefixes: tuple[str, ...],
    expected_base: str,
    exception_environments: list[dict[str, PythonPathValue]] | None = None,
    execute_annotations: bool = True,
    loop_control: PythonLoopControl | None = None,
) -> list[str]:
    errors: list[str] = []

    def record_statement_exception_boundary(
        operation_environment: dict[str, PythonPathValue],
        target: list[dict[str, PythonPathValue]] | None = exception_environments,
    ) -> None:
        if target is not None:
            target.append(dict(operation_environment))

    def process_assignment_target(
        target: ast.AST,
        value: ast.AST | None,
        value_environment: dict[str, PythonPathValue],
    ) -> None:
        if isinstance(target, ast.Starred):
            process_assignment_target(target.value, value, value_environment)
            return
        if isinstance(target, (ast.List, ast.Tuple)):
            for element, element_value in zip(
                target.elts,
                python_assignment_element_values(target, value),
                strict=True,
            ):
                process_assignment_target(
                    element,
                    element_value,
                    value_environment,
                )
            return
        target_expressions = python_assignment_target_expressions(target)
        for expression in target_expressions:
            record_statement_exception_boundary(environment)
            errors.extend(
                validate_python_expression_calls(
                    relative,
                    expression,
                    environment,
                    prefixes,
                    exception_environments,
                )
            )
            record_statement_exception_boundary(environment)
        if isinstance(target, ast.Name):
            if value is None:
                if target.id != expected_base:
                    environment.pop(target.id, None)
                return
            errors.extend(
                update_python_path_bindings(
                    relative,
                    [target],
                    value,
                    environment,
                    prefixes,
                    expected_base,
                    value_environment=value_environment,
                )
            )

    for statement in statements:
        if isinstance(statement, ast.Break) and loop_control is not None:
            loop_control.record_break(environment)
            return errors
        if isinstance(statement, ast.Continue) and loop_control is not None:
            loop_control.record_continue(environment)
            return errors
        if isinstance(statement, ast.Import):
            record_statement_exception_boundary(environment)
            for alias in statement.names:
                environment.pop(
                    alias.asname or alias.name.split(".", 1)[0],
                    None,
                )
            continue
        if isinstance(statement, ast.ImportFrom):
            record_statement_exception_boundary(environment)
            if any(alias.name == "*" for alias in statement.names):
                environment.clear()
            else:
                for alias in statement.names:
                    environment.pop(alias.asname or alias.name, None)
            continue
        if isinstance(statement, ast.Assign):
            errors.extend(
                validate_python_expression_calls(
                    relative,
                    statement.value,
                    environment,
                    prefixes,
                    exception_environments,
                )
            )
            value_environment = dict(environment)
            generator_consumed = False
            for target in statement.targets:
                if isinstance(
                    statement.value, ast.GeneratorExp
                ) and python_assignment_target_consumes_iterable(target):
                    if generator_consumed:
                        errors.append(
                            f"[PATH_AGREEMENT] {relative}: multiple Python unpack "
                            "targets cannot consume one generator safely"
                        )
                        continue
                    errors.extend(
                        validate_python_expression_calls(
                            relative,
                            statement.value,
                            environment,
                            prefixes,
                            exception_environments,
                            True,
                            True,
                        )
                    )
                    generator_consumed = True
                process_assignment_target(
                    target,
                    statement.value,
                    value_environment,
                )
            continue
        if isinstance(statement, ast.AnnAssign):
            value_environment: dict[str, PythonPathValue] | None = None
            if statement.value is not None:
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        statement.value,
                        environment,
                        prefixes,
                        exception_environments,
                    )
                )
                value_environment = dict(environment)
            target_expressions = python_assignment_target_expressions(statement.target)
            for expression in target_expressions:
                record_statement_exception_boundary(environment)
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        expression,
                        environment,
                        prefixes,
                        exception_environments,
                    )
                )
                record_statement_exception_boundary(environment)
            if statement.value is not None:
                errors.extend(
                    update_python_path_bindings(
                        relative,
                        [statement.target],
                        statement.value,
                        environment,
                        prefixes,
                        expected_base,
                        value_environment=value_environment,
                    )
                )
            if execute_annotations:
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        statement.annotation,
                        environment,
                        prefixes,
                        exception_environments,
                    )
                )
            continue
        if isinstance(statement, ast.AugAssign):
            for expression in python_assignment_target_expressions(statement.target):
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        expression,
                        environment,
                        prefixes,
                        exception_environments,
                    )
                )
                record_statement_exception_boundary(environment)
            target_environment = dict(environment)
            errors.extend(
                validate_python_expression_calls(
                    relative,
                    statement.value,
                    environment,
                    prefixes,
                    exception_environments,
                )
            )
            record_statement_exception_boundary(environment)
            if isinstance(statement.target, ast.Name):
                combined_value = ast.BinOp(
                    left=statement.target,
                    op=statement.op,
                    right=statement.value,
                )
                errors.extend(
                    update_python_path_bindings(
                        relative,
                        [statement.target],
                        combined_value,
                        environment,
                        prefixes,
                        "",
                        value_environment=target_environment,
                    )
                )
            continue
        if isinstance(statement, ast.ClassDef):
            for expression in [
                *statement.decorator_list,
                *statement.bases,
                *[keyword.value for keyword in statement.keywords],
            ]:
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        expression,
                        environment,
                        prefixes,
                        exception_environments,
                    )
                )
                record_statement_exception_boundary(environment)
            record_statement_exception_boundary(environment)
            class_environment = dict(environment)
            errors.extend(
                analyze_python_statements(
                    relative,
                    statement.body,
                    class_environment,
                    prefixes,
                    expected_base,
                    None,
                    True,
                )
            )
            environment.pop(statement.name, None)
            continue
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            definition_expressions = [
                *statement.decorator_list,
                *statement.args.defaults,
                *[default for default in statement.args.kw_defaults if default],
            ]
            definition_expressions.extend(
                argument.annotation
                for argument in statement.args.args
                if argument.annotation is not None
            )
            definition_expressions.extend(
                argument.annotation
                for argument in statement.args.posonlyargs
                if argument.annotation is not None
            )
            if (
                statement.args.vararg is not None
                and statement.args.vararg.annotation is not None
            ):
                definition_expressions.append(statement.args.vararg.annotation)
            definition_expressions.extend(
                argument.annotation
                for argument in statement.args.kwonlyargs
                if argument.annotation is not None
            )
            if (
                statement.args.kwarg is not None
                and statement.args.kwarg.annotation is not None
            ):
                definition_expressions.append(statement.args.kwarg.annotation)
            if statement.returns is not None:
                definition_expressions.append(statement.returns)
            for expression in definition_expressions:
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        expression,
                        environment,
                        prefixes,
                        exception_environments,
                    )
                )
                record_statement_exception_boundary(environment)
            record_statement_exception_boundary(environment)
            function_environment = dict(environment)
            for name in python_scope_local_names(statement):
                function_environment.pop(name, None)
            errors.extend(
                analyze_python_statements(
                    relative,
                    statement.body,
                    function_environment,
                    prefixes,
                    expected_base,
                    None,
                    False,
                )
            )
            continue
        if isinstance(statement, ast.If):
            errors.extend(
                validate_python_expression_calls(
                    relative,
                    statement.test,
                    environment,
                    prefixes,
                    exception_environments,
                )
            )
            record_statement_exception_boundary(environment)
            if isinstance(statement.test, ast.Constant) and isinstance(
                statement.test.value, bool
            ):
                selected = statement.body if statement.test.value else statement.orelse
                errors.extend(
                    analyze_python_statements(
                        relative,
                        selected,
                        environment,
                        prefixes,
                        expected_base,
                        exception_environments,
                        execute_annotations,
                        loop_control,
                    )
                )
                if loop_control is not None and not loop_control.falls_through(
                    environment
                ):
                    return errors
                continue
            body_environment = dict(environment)
            else_environment = dict(environment)
            errors.extend(
                analyze_python_statements(
                    relative,
                    statement.body,
                    body_environment,
                    prefixes,
                    expected_base,
                    exception_environments,
                    execute_annotations,
                    loop_control,
                )
            )
            errors.extend(
                analyze_python_statements(
                    relative,
                    statement.orelse,
                    else_environment,
                    prefixes,
                    expected_base,
                    exception_environments,
                    execute_annotations,
                    loop_control,
                )
            )
            possible_environments = [
                branch
                for branch in (body_environment, else_environment)
                if loop_control is None or loop_control.falls_through(branch)
            ]
            if not possible_environments:
                if loop_control is not None:
                    loop_control.record_non_fallthrough(environment)
                return errors
            environment.clear()
            environment.update(merge_python_environments(possible_environments))
            continue
        if isinstance(statement, (ast.With, ast.AsyncWith)):
            for item in statement.items:
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        item.context_expr,
                        environment,
                        prefixes,
                        exception_environments,
                    )
                )
                record_statement_exception_boundary(environment)
                if item.optional_vars is not None:
                    for expression in python_assignment_target_expressions(
                        item.optional_vars
                    ):
                        errors.extend(
                            validate_python_expression_calls(
                                relative,
                                expression,
                                environment,
                                prefixes,
                                exception_environments,
                            )
                        )
                        record_statement_exception_boundary(environment)
                    for name in python_assignment_names(item.optional_vars):
                        environment.pop(name, None)
            errors.extend(
                analyze_python_statements(
                    relative,
                    statement.body,
                    environment,
                    prefixes,
                    expected_base,
                    exception_environments,
                    execute_annotations,
                    loop_control,
                )
            )
            if loop_control is not None and not loop_control.falls_through(environment):
                return errors
            record_statement_exception_boundary(environment)
            continue
        if isinstance(statement, (ast.Try, ast.TryStar)):
            if loop_control is not None and try_has_current_loop_control(statement):
                errors.append(
                    f"[PATH_AGREEMENT] {relative}: loop control through a Python "
                    "try statement cannot be resolved safely"
                )
                loop_control.record_non_fallthrough(environment)
                return errors
            entry_environment = dict(environment)
            body_environment = dict(entry_environment)
            body_exceptional_environments: list[dict[str, PythonPathValue]] = []
            for body_statement in statement.body:
                errors.extend(
                    analyze_python_statements(
                        relative,
                        [body_statement],
                        body_environment,
                        prefixes,
                        expected_base,
                        body_exceptional_environments,
                        execute_annotations,
                    )
                )
            orelse_exceptional_environments: list[dict[str, PythonPathValue]] = []
            errors.extend(
                analyze_python_statements(
                    relative,
                    statement.orelse,
                    body_environment,
                    prefixes,
                    expected_base,
                    orelse_exceptional_environments,
                    execute_annotations,
                )
            )
            possible_environments = [body_environment]
            handler_exceptional_environments: list[dict[str, PythonPathValue]] = []
            for handler in statement.handlers:
                handler_environment = merge_python_environments(
                    body_exceptional_environments or [entry_environment]
                )
                if handler.type is not None:
                    errors.extend(
                        validate_python_expression_calls(
                            relative,
                            handler.type,
                            handler_environment,
                            prefixes,
                            handler_exceptional_environments,
                        )
                    )
                if handler.name is not None:
                    handler_environment.pop(handler.name, None)
                errors.extend(
                    analyze_python_statements(
                        relative,
                        handler.body,
                        handler_environment,
                        prefixes,
                        expected_base,
                        handler_exceptional_environments,
                        execute_annotations,
                    )
                )
                possible_environments.append(handler_environment)
            normal_environment = merge_python_environments(possible_environments)
            propagated_exceptional_environments = [
                *body_exceptional_environments,
                *orelse_exceptional_environments,
                *handler_exceptional_environments,
            ]
            if statement.finalbody:
                normal_final_exceptions: list[dict[str, PythonPathValue]] = []
                errors.extend(
                    analyze_python_statements(
                        relative,
                        statement.finalbody,
                        normal_environment,
                        prefixes,
                        expected_base,
                        normal_final_exceptions,
                        execute_annotations,
                    )
                )
                post_final_exceptions = list(normal_final_exceptions)
                if propagated_exceptional_environments:
                    exceptional_final_environment = merge_python_environments(
                        propagated_exceptional_environments
                    )
                    exceptional_final_exceptions: list[dict[str, PythonPathValue]] = []
                    errors.extend(
                        analyze_python_statements(
                            relative,
                            statement.finalbody,
                            exceptional_final_environment,
                            prefixes,
                            expected_base,
                            exceptional_final_exceptions,
                            execute_annotations,
                        )
                    )
                    post_final_exceptions.extend(exceptional_final_exceptions)
                    post_final_exceptions.append(exceptional_final_environment)
                if exception_environments is not None:
                    exception_environments.extend(post_final_exceptions)
            elif exception_environments is not None:
                exception_environments.extend(propagated_exceptional_environments)
            environment.clear()
            environment.update(normal_environment)
            continue
        if isinstance(statement, ast.Match):
            errors.extend(
                validate_python_expression_calls(
                    relative,
                    statement.subject,
                    environment,
                    prefixes,
                    exception_environments,
                )
            )
            record_statement_exception_boundary(environment)
            entry_environment = dict(environment)
            possible_environments = []
            unmatched_environment_is_possible = True
            for case in statement.cases:
                case_environment = dict(entry_environment)
                for name in python_match_pattern_names(case.pattern):
                    case_environment.pop(name, None)
                if case.guard is not None:
                    errors.extend(
                        validate_python_expression_calls(
                            relative,
                            case.guard,
                            case_environment,
                            prefixes,
                            exception_environments,
                        )
                    )
                    record_statement_exception_boundary(case_environment)
                errors.extend(
                    analyze_python_statements(
                        relative,
                        case.body,
                        case_environment,
                        prefixes,
                        expected_base,
                        exception_environments,
                        execute_annotations,
                        loop_control,
                    )
                )
                if loop_control is None or loop_control.falls_through(case_environment):
                    possible_environments.append(case_environment)
                if case.guard is None and python_match_pattern_is_irrefutable(
                    case.pattern
                ):
                    unmatched_environment_is_possible = False
            if unmatched_environment_is_possible:
                possible_environments.append(entry_environment)
            if not possible_environments:
                if loop_control is not None:
                    loop_control.record_non_fallthrough(environment)
                return errors
            environment.clear()
            environment.update(merge_python_environments(possible_environments))
            continue
        if isinstance(statement, (ast.For, ast.AsyncFor, ast.While)):
            is_while = isinstance(statement, ast.While)
            if not is_while:
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        statement.iter,
                        environment,
                        prefixes,
                        exception_environments,
                        isinstance(statement.iter, ast.GeneratorExp),
                    )
                )
                record_statement_exception_boundary(environment)

            entry_environment = dict(environment)
            iteration_seed = dict(entry_environment)
            normal_exit_environments = [] if is_while else [dict(entry_environment)]
            break_environments: list[dict[str, PythonPathValue]] = []
            tracked_binding_count = len(iteration_seed)
            converged = False

            for _ in range(tracked_binding_count + 2):
                body_environment = dict(iteration_seed)
                if is_while:
                    errors.extend(
                        validate_python_expression_calls(
                            relative,
                            statement.test,
                            body_environment,
                            prefixes,
                            exception_environments,
                        )
                    )
                    record_statement_exception_boundary(body_environment)
                    normal_exit_environments.append(dict(body_environment))
                else:
                    for target_expression in python_assignment_target_expressions(
                        statement.target
                    ):
                        errors.extend(
                            validate_python_expression_calls(
                                relative,
                                target_expression,
                                body_environment,
                                prefixes,
                                exception_environments,
                            )
                        )
                        record_statement_exception_boundary(body_environment)
                    for name in python_assignment_names(statement.target):
                        body_environment.pop(name, None)

                current_loop = PythonLoopControl()
                errors.extend(
                    analyze_python_statements(
                        relative,
                        statement.body,
                        body_environment,
                        prefixes,
                        expected_base,
                        exception_environments,
                        execute_annotations,
                        current_loop,
                    )
                )
                break_environments.extend(current_loop.break_environments)
                iteration_completion_environments = [
                    *current_loop.continue_environments,
                    *(
                        [body_environment]
                        if current_loop.falls_through(body_environment)
                        else []
                    ),
                ]
                if not is_while:
                    normal_exit_environments.extend(
                        dict(completion)
                        for completion in iteration_completion_environments
                    )
                if current_loop.falls_through(body_environment):
                    record_statement_exception_boundary(body_environment)
                if not iteration_completion_environments:
                    converged = True
                    break

                next_seed = merge_python_environments(
                    [iteration_seed, *iteration_completion_environments]
                )
                if next_seed == iteration_seed:
                    converged = True
                    break
                iteration_seed = next_seed

            if not converged:
                errors.append(
                    f"[PATH_AGREEMENT] {relative}: Python loop output-path "
                    "analysis did not converge safely"
                )

            normal_environment = merge_python_environments(normal_exit_environments)
            errors.extend(
                analyze_python_statements(
                    relative,
                    statement.orelse,
                    normal_environment,
                    prefixes,
                    expected_base,
                    exception_environments,
                    execute_annotations,
                    loop_control,
                )
            )
            post_loop_environments = [
                *break_environments,
            ]
            if loop_control is None or loop_control.falls_through(normal_environment):
                post_loop_environments.append(normal_environment)
            if not post_loop_environments:
                if loop_control is not None:
                    loop_control.record_non_fallthrough(environment)
                return errors
            environment.clear()
            environment.update(merge_python_environments(post_loop_environments))
            continue
        if isinstance(statement, ast.Assert):
            errors.extend(
                validate_python_expression_calls(
                    relative,
                    statement.test,
                    environment,
                    prefixes,
                    exception_environments,
                )
            )
            record_statement_exception_boundary(environment)
            if statement.msg is not None and not (
                isinstance(statement.test, ast.Constant)
                and statement.test.value is True
            ):
                failing_environment = dict(environment)
                errors.extend(
                    validate_python_expression_calls(
                        relative,
                        statement.msg,
                        failing_environment,
                        prefixes,
                        exception_environments,
                    )
                )
            continue
        if isinstance(statement, ast.Raise):
            for expression in (statement.exc, statement.cause):
                if expression is not None:
                    errors.extend(
                        validate_python_expression_calls(
                            relative,
                            expression,
                            environment,
                            prefixes,
                            exception_environments,
                        )
                    )
            record_statement_exception_boundary(environment)
            continue
        expression_nodes = [
            child
            for child in ast.iter_child_nodes(statement)
            if isinstance(child, ast.expr)
        ]
        for expression in expression_nodes:
            errors.extend(
                validate_python_expression_calls(
                    relative,
                    expression,
                    environment,
                    prefixes,
                    exception_environments,
                )
            )
    return errors
