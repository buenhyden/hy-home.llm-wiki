#!/usr/bin/env python3
"""Verify the workspace identity module and its shell adapter."""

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


class WorkspaceIdentityTests(unittest.TestCase):
    def test_public_dataclass_contract_is_exact_and_frozen(self) -> None:
        self.assertEqual(
            ("schema_version", "workspace_mode", "project_name"),
            tuple(field.name for field in fields(identity.WorkspaceIdentity)),
        )
        value = identity.WorkspaceIdentity(1, "template", "Project-Template")
        with self.assertRaises(FrozenInstanceError):
            value.project_name = "changed"

    def test_loads_the_exact_canonical_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_identity(root)
            self.assertEqual(
                identity.WorkspaceIdentity(1, "template", "Project-Template"),
                identity.load_identity(root),
            )

    def test_missing_malformed_duplicate_and_non_object_json_fail_closed(self) -> None:
        invalid_payloads = (
            None,
            b"{not-json}\n",
            b'{"schema_version":1,"schema_version":1,"workspace_mode":"template","project_name":"x"}\n',
            b"[]\n",
            b'{"schema_version":NaN,"workspace_mode":"template","project_name":"x"}\n',
            b"\xff\xfe",
        )
        for payload in invalid_payloads:
            with (
                self.subTest(payload=payload),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                if payload is not None:
                    (root / ".project-template.json").write_bytes(payload)
                with self.assertRaises((ValueError, OSError)):
                    identity.load_identity(root)

    def test_manifest_requires_exact_keys_schema_mode_name_and_types(self) -> None:
        canonical = {
            "schema_version": 1,
            "workspace_mode": "template",
            "project_name": "Project-Template",
        }
        mutations = (
            lambda value: value.pop("project_name"),
            lambda value: value.__setitem__("extra", True),
            lambda value: value.__setitem__("schema_version", 2),
            lambda value: value.__setitem__("schema_version", "1"),
            lambda value: value.__setitem__("schema_version", True),
            lambda value: value.__setitem__("workspace_mode", "base"),
            lambda value: value.__setitem__("workspace_mode", 1),
            lambda value: value.__setitem__("project_name", ""),
            lambda value: value.__setitem__("project_name", "   "),
            lambda value: value.__setitem__("project_name", " padded "),
            lambda value: value.__setitem__("project_name", "bad\0name"),
            lambda value: value.__setitem__("project_name", "bad\u0080name"),
            lambda value: value.__setitem__("project_name", ["name"]),
        )
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                payload = canonical.copy()
                mutate(payload)
                (root / ".project-template.json").write_text(
                    json.dumps(payload), encoding="utf-8"
                )
                with self.assertRaises((ValueError, OSError)):
                    identity.load_identity(root)

    def test_manifest_must_be_a_regular_nonsymlink_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "identity-target.json"
            target.write_text("{}", encoding="utf-8")
            (root / ".project-template.json").symlink_to(target.name)
            with self.assertRaises((ValueError, OSError)):
                identity.load_identity(root)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".project-template.json").mkdir()
            with self.assertRaises((ValueError, OSError)):
                identity.load_identity(root)

        if hasattr(os, "mkfifo"):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                os.mkfifo(root / ".project-template.json")
                with self.assertRaises((ValueError, OSError)):
                    identity.load_identity(root)

    def test_transition_is_compare_and_swap_and_canonical(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before = write_identity(root)
            with self.assertRaises(ValueError):
                identity.transition_identity(
                    root,
                    expected_mode="derived",
                    new_mode="template",
                    project_name="Wrong",
                )
            self.assertEqual(before, (root / ".project-template.json").read_bytes())

            identity.transition_identity(
                root,
                expected_mode="template",
                new_mode="derived",
                project_name="Sample Project",
            )
            expected = (
                '{\n  "schema_version": 1,\n  "workspace_mode": "derived",\n'
                '  "project_name": "Sample Project"\n}\n'
            ).encode()
            self.assertEqual(expected, (root / ".project-template.json").read_bytes())
            self.assertEqual("derived", identity.load_identity(root).workspace_mode)

    def test_transition_validates_all_inputs_without_mutation(self) -> None:
        invalid_arguments = (
            {"expected_mode": "base", "new_mode": "derived", "project_name": "x"},
            {"expected_mode": 1, "new_mode": "derived", "project_name": "x"},
            {"expected_mode": "template", "new_mode": "base", "project_name": "x"},
            {"expected_mode": "template", "new_mode": 1, "project_name": "x"},
            {"expected_mode": "template", "new_mode": "template", "project_name": "x"},
            {"expected_mode": "template", "new_mode": "derived", "project_name": ""},
            {"expected_mode": "template", "new_mode": "derived", "project_name": 1},
        )
        for arguments in invalid_arguments:
            with (
                self.subTest(arguments=arguments),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                before = write_identity(root)
                with self.assertRaises((TypeError, ValueError)):
                    identity.transition_identity(root, **arguments)
                self.assertEqual(before, (root / ".project-template.json").read_bytes())

    def test_transition_uses_atomic_replace_in_manifest_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_identity(root)
            real_replace = os.replace
            replacements: list[tuple[Path, Path]] = []

            def recording_replace(source, destination) -> None:
                replacements.append((Path(source), Path(destination)))
                real_replace(source, destination)

            with mock.patch.object(
                identity.os, "replace", side_effect=recording_replace
            ):
                identity.transition_identity(
                    root,
                    expected_mode="template",
                    new_mode="derived",
                    project_name="Atomic",
                )

            self.assertEqual(1, len(replacements))
            source, destination = replacements[0]
            self.assertEqual(root, source.parent)
            self.assertEqual(root / ".project-template.json", destination)
            self.assertFalse(source.exists())
            self.assertEqual(
                {".project-template.json"},
                {path.name for path in root.iterdir()},
            )

    def test_transition_revalidates_manifest_inode_before_replace(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before = write_identity(root)
            original_inode = (root / ".project-template.json").stat().st_ino
            real_write_temporary = identity._write_temporary

            def replace_manifest_inode(*args, **kwargs):
                temporary = real_write_temporary(*args, **kwargs)
                swapped = root / "same-content-new-inode.json"
                swapped.write_bytes(before)
                os.replace(swapped, root / ".project-template.json")
                self.assertNotEqual(
                    original_inode,
                    (root / ".project-template.json").stat().st_ino,
                )
                return temporary

            with mock.patch.object(
                identity,
                "_write_temporary",
                side_effect=replace_manifest_inode,
            ):
                with self.assertRaises((ValueError, RuntimeError)):
                    identity.transition_identity(
                        root,
                        expected_mode="template",
                        new_mode="derived",
                        project_name="Inode Swap",
                    )

            self.assertEqual(before, (root / ".project-template.json").read_bytes())
            self.assertEqual("template", identity.load_identity(root).workspace_mode)

    def test_transition_classifies_replace_then_raise_and_restores_original(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before = write_identity(root)
            real_replace = os.replace
            replace_calls = 0

            def replace_then_raise_once(source, destination) -> None:
                nonlocal replace_calls
                replace_calls += 1
                real_replace(source, destination)
                if replace_calls == 1:
                    raise OSError("forced error after atomic replace")

            with mock.patch.object(
                identity.os,
                "replace",
                side_effect=replace_then_raise_once,
            ):
                with self.assertRaises(OSError):
                    identity.transition_identity(
                        root,
                        expected_mode="template",
                        new_mode="derived",
                        project_name="Replace Then Raise",
                    )

            self.assertEqual(before, (root / ".project-template.json").read_bytes())
            self.assertEqual(2, replace_calls)

    def test_transition_restores_original_bytes_after_post_replace_failure(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before = write_identity(root)
            with mock.patch.object(
                identity,
                "_fsync_directory",
                side_effect=[OSError("forced fsync failure"), None],
            ):
                with self.assertRaises(OSError):
                    identity.transition_identity(
                        root,
                        expected_mode="template",
                        new_mode="derived",
                        project_name="Rollback",
                    )
            self.assertEqual(before, (root / ".project-template.json").read_bytes())
            self.assertEqual([], list(root.glob(".project-template.json.*")))

    def test_transition_rollback_never_overwrites_a_later_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_identity(root)
            later = identity._canonical_bytes(
                mode="derived", project_name="Later Identity"
            )
            fsync_calls = 0

            def fail_after_later_update(_directory: Path) -> None:
                nonlocal fsync_calls
                fsync_calls += 1
                if fsync_calls == 1:
                    (root / ".project-template.json").write_bytes(later)
                    raise OSError("forced fsync failure after later update")

            with mock.patch.object(
                identity,
                "_fsync_directory",
                side_effect=fail_after_later_update,
            ):
                with self.assertRaises((OSError, RuntimeError)):
                    identity.transition_identity(
                        root,
                        expected_mode="template",
                        new_mode="derived",
                        project_name="Transition Identity",
                    )

            self.assertEqual(later, (root / ".project-template.json").read_bytes())
            self.assertEqual(
                "Later Identity", identity.load_identity(root).project_name
            )

    def test_transition_never_adopts_a_later_identity_as_rollback_ownership(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_identity(root)
            later = identity._canonical_bytes(
                mode="derived", project_name="Later Before Installed Read"
            )
            real_read_snapshot = identity._read_manifest_snapshot
            snapshot_reads = 0

            def inject_later_identity(root_descriptor: int, *, path: Path):
                nonlocal snapshot_reads
                snapshot_reads += 1
                if snapshot_reads == 3:
                    (root / ".project-template.json").write_bytes(later)
                return real_read_snapshot(root_descriptor, path=path)

            with mock.patch.object(
                identity,
                "_read_manifest_snapshot",
                side_effect=inject_later_identity,
            ):
                with self.assertRaises((ValueError, RuntimeError)):
                    identity.transition_identity(
                        root,
                        expected_mode="template",
                        new_mode="derived",
                        project_name="Transition Identity",
                    )

            self.assertEqual(later, (root / ".project-template.json").read_bytes())
            self.assertEqual(
                "Later Before Installed Read",
                identity.load_identity(root).project_name,
            )

    def _run_concurrent_transition_callers(
        self,
        *,
        locking: bool,
    ) -> tuple[list[str], int, int, identity.WorkspaceIdentity]:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_identity(root)
            runner = root / "concurrent-transition.py"
            runner.write_text(
                textwrap.dedent(
                    r"""
                    import importlib.util
                    from pathlib import Path
                    import sys
                    import time

                    module_path, root_arg, label, project_name, lock_mode = sys.argv[1:]
                    spec = importlib.util.spec_from_file_location(
                        f"concurrent_identity_{label}", module_path
                    )
                    assert spec and spec.loader
                    identity = importlib.util.module_from_spec(spec)
                    sys.modules[spec.name] = identity
                    spec.loader.exec_module(identity)

                    root = Path(root_arg)
                    real_flock = identity.fcntl.flock
                    lock_attempt = root / f"lock-attempt-{label}"
                    enter_lock = root / "enter-lock"

                    if lock_mode == "locked":
                        def coordinated_flock(descriptor, operation):
                            if operation != identity.fcntl.LOCK_EX:
                                raise RuntimeError(f"unexpected flock operation: {operation}")
                            lock_attempt.write_text("attempted\n", encoding="utf-8")
                            while not enter_lock.exists():
                                time.sleep(0.01)
                            return real_flock(descriptor, operation)

                        identity.fcntl.flock = coordinated_flock
                    elif lock_mode == "unlocked":
                        identity.fcntl.flock = lambda _descriptor, _operation: None
                    else:
                        raise RuntimeError(f"unknown lock mode: {lock_mode}")

                    real_replace = identity.os.replace
                    replace_entry = root / f"replace-entry-{label}"
                    replace_release = root / "release-replace"

                    def coordinated_replace(source, destination, *args, **kwargs):
                        replace_entry.write_text("entered\n", encoding="utf-8")
                        while not replace_release.exists():
                            time.sleep(0.01)
                        return real_replace(source, destination, *args, **kwargs)

                    identity.os.replace = coordinated_replace

                    call_ready = Path(root_arg) / f"call-ready-{label}"
                    call_ready.write_text("ready\n", encoding="utf-8")
                    start_transition = root / "start-transition"
                    while not start_transition.exists():
                        time.sleep(0.01)

                    result = Path(root_arg) / f"result-{label}"
                    try:
                        identity.transition_identity(
                            Path(root_arg),
                            expected_mode="template",
                            new_mode="derived",
                            project_name=project_name,
                        )
                    except Exception as exc:
                        result.write_text(f"error:{type(exc).__name__}\n", encoding="utf-8")
                    else:
                        result.write_text("ok\n", encoding="utf-8")
                    """
                ),
                encoding="utf-8",
            )
            callers = [
                subprocess.Popen(
                    [
                        sys.executable,
                        str(runner),
                        str(IDENTITY_MODULE),
                        str(root),
                        label,
                        project_name,
                        "locked" if locking else "unlocked",
                    ],
                    cwd=root,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                for label, project_name in (
                    ("a", "Concurrent A"),
                    ("b", "Concurrent B"),
                )
            ]

            def wait_for_paths(paths: list[Path], *, any_path: bool = False) -> None:
                deadline = time.monotonic() + 10
                condition = any if any_path else all
                while time.monotonic() < deadline:
                    if condition(path.exists() for path in paths):
                        return
                    time.sleep(0.01)
                missing = [path.name for path in paths if not path.exists()]
                self.fail(f"concurrent transition barrier timed out: {missing}")

            outputs: list[tuple[str, str]] = []
            try:
                wait_for_paths([root / f"call-ready-{label}" for label in ("a", "b")])
                (root / "start-transition").write_text("start\n", encoding="utf-8")
                replace_entries = [
                    root / f"replace-entry-{label}" for label in ("a", "b")
                ]
                if locking:
                    wait_for_paths(
                        [root / f"lock-attempt-{label}" for label in ("a", "b")]
                    )
                    (root / "enter-lock").write_text("enter\n", encoding="utf-8")
                    wait_for_paths(replace_entries, any_path=True)
                else:
                    wait_for_paths(replace_entries)
                (root / "release-replace").write_text("release\n", encoding="utf-8")
                outputs = [caller.communicate(timeout=10) for caller in callers]
            finally:
                for caller in callers:
                    if caller.poll() is None:
                        caller.terminate()
                        caller.wait(timeout=5)

            for caller, output in zip(callers, outputs):
                self.assertEqual(0, caller.returncode, "".join(output))

            results = sorted(
                (root / f"result-{label}").read_text(encoding="utf-8").strip()
                for label in ("a", "b")
            )
            loaded = identity.load_identity(root)
            return (
                results,
                len(list(root.glob("lock-attempt-*"))),
                len(list(root.glob("replace-entry-*"))),
                loaded,
            )

    def test_transition_serializes_concurrent_compare_and_swap_callers(self) -> None:
        results, lock_attempts, replace_entries, loaded = (
            self._run_concurrent_transition_callers(locking=True)
        )
        self.assertEqual(["error:ValueError", "ok"], results)
        self.assertEqual(2, lock_attempts)
        self.assertEqual(1, replace_entries)
        self.assertEqual("derived", loaded.workspace_mode)
        self.assertIn(loaded.project_name, {"Concurrent A", "Concurrent B"})

    def test_concurrency_harness_forces_unlocked_stale_writers_to_replace(
        self,
    ) -> None:
        _results, lock_attempts, replace_entries, loaded = (
            self._run_concurrent_transition_callers(locking=False)
        )
        self.assertEqual(0, lock_attempts)
        self.assertEqual(2, replace_entries)
        self.assertEqual("derived", loaded.workspace_mode)
        self.assertIn(loaded.project_name, {"Concurrent A", "Concurrent B"})

    def test_transition_rejects_root_and_intermediate_symlink_components(self) -> None:
        for symlink_position in ("root", "intermediate"):
            with (
                self.subTest(symlink_position=symlink_position),
                tempfile.TemporaryDirectory() as directory,
            ):
                container = Path(directory)
                real_parent = container / "real-parent"
                root = real_parent / "real-root"
                root.mkdir(parents=True)
                before = write_identity(root)
                if symlink_position == "root":
                    transition_root = container / "linked-root"
                    transition_root.symlink_to(root, target_is_directory=True)
                else:
                    linked_parent = container / "linked-parent"
                    linked_parent.symlink_to(real_parent, target_is_directory=True)
                    transition_root = linked_parent / root.name

                with self.assertRaises((ValueError, OSError)):
                    identity.transition_identity(
                        transition_root,
                        expected_mode="template",
                        new_mode="derived",
                        project_name="Linked Root",
                    )

                self.assertEqual(before, (root / ".project-template.json").read_bytes())

    def test_transition_rejects_symlink_parent_traversal_without_decoy_mutation(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            outside = container / "outside"
            (outside / "nested").mkdir(parents=True)
            reached_root = outside / "real-root"
            reached_root.mkdir()
            reached_before = write_identity(reached_root)

            decoy_root = container / "real-root"
            decoy_root.mkdir()
            decoy_before = write_identity(decoy_root)

            link = container / "link"
            link.symlink_to(outside / "nested", target_is_directory=True)
            traversal_root = link / ".." / "real-root"

            with self.assertRaises((ValueError, OSError)):
                identity.transition_identity(
                    traversal_root,
                    expected_mode="template",
                    new_mode="derived",
                    project_name="Traversal Root",
                )

            self.assertEqual(
                reached_before,
                (reached_root / ".project-template.json").read_bytes(),
            )
            self.assertEqual(
                decoy_before,
                (decoy_root / ".project-template.json").read_bytes(),
            )

    def test_template_mode_requires_the_canonical_project_name(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_identity(root, mode="template", project_name="Arbitrary Template")
            with self.assertRaises(ValueError):
                identity.load_identity(root)


class ShellAdapterTests(unittest.TestCase):
    @staticmethod
    def install_shell_adapter(root: Path) -> Path:
        library = root / "scripts/lib"
        setup = root / "scripts/setup"
        library.mkdir(parents=True)
        setup.mkdir(parents=True)
        shutil.copy2(IDENTITY_MODULE, library / IDENTITY_MODULE.name)
        shutil.copy2(IDENTITY_CLI, setup / IDENTITY_CLI.name)
        shutil.copy2(IDENTITY_SHELL, library / IDENTITY_SHELL.name)
        return library

    def test_public_shell_functions_query_the_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            library = self.install_shell_adapter(root)
            write_identity(root)

            command = (
                f"source {library / IDENTITY_SHELL.name!s}; "
                f"project_template_root_is_base_template {root!s}; "
                f"project_template_workspace_mode {root!s}"
            )
            template = run(["bash", "-c", command], cwd=root)
            self.assertEqual(0, template.returncode, template.stderr)
            self.assertEqual("template", template.stdout.strip())

            identity.transition_identity(
                root,
                expected_mode="template",
                new_mode="derived",
                project_name="Derived",
            )
            derived_command = (
                f"source {library / IDENTITY_SHELL.name!s}; "
                f"if project_template_root_is_base_template {root!s}; then exit 9; fi; "
                f"project_template_workspace_mode {root!s}"
            )
            derived = run(["bash", "-c", derived_command], cwd=root)
            self.assertEqual(0, derived.returncode, derived.stderr)
            self.assertEqual("derived", derived.stdout.strip())

    def test_shell_adapter_fails_closed_for_invalid_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            library = self.install_shell_adapter(root)
            (root / ".project-template.json").write_text("{}", encoding="utf-8")
            command = (
                f"source {library / IDENTITY_SHELL.name!s}; "
                f"project_template_workspace_mode {root!s}"
            )
            result = run(["bash", "-c", command], cwd=root)
            self.assertNotEqual(0, result.returncode)

    def test_shell_adapter_rejects_a_noncanonical_template_name(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            library = self.install_shell_adapter(root)
            write_identity(root, project_name="Arbitrary Template")
            command = (
                f"source {library / IDENTITY_SHELL.name!s}; "
                f"project_template_root_is_base_template {root!s}"
            )
            result = run(["bash", "-c", command], cwd=root)
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
