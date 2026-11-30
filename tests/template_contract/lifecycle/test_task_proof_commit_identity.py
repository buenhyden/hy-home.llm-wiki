"""The first real proof commit may acquire its canonical GitHub permalink."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.lib.task_effective import _task_input_changed_since_proof
from scripts.lib.task_proof import same_retained_commit_evidence


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(root: Path, message: str) -> str:
    _git(root, "add", ".")
    _git(
        root,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.test",
        "commit",
        "-qm",
        message,
    )
    return _git(root, "rev-parse", "HEAD")


def _task(
    proof: str,
    *,
    command: str = "python3 -m unittest",
    result: str = "PASS",
    mapping: str = "Proof",
    criterion: str = "Keep the result.",
) -> str:
    return (
        '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
        'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n'
        "## Objective\nKeep the same scope.\n"
        "## Authorization and Inputs\nApproved fixture.\n"
        "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
        f"| --- | --- | --- |\n| AC-1 | {criterion} | accepted |\n"
        "## Acceptance Evidence\n| Acceptance | Checks |\n"
        f"| --- | --- |\n| AC-1 | {mapping} |\n"
        "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
        "| --- | --- | --- | --- |\n"
        f"| Proof | {command} | {result} | {proof} |\n"
        "| Independent review | reviewer | PASS | reviewed |\n"
    )


class TaskProofCommitIdentityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        _git(self.root, "init", "-q")
        _git(
            self.root,
            "remote",
            "add",
            "origin",
            "https://github.com/buenhyden/Project-Template.git",
        )
        (self.root / "seed.txt").write_text("real commit context\n", encoding="utf-8")
        self.oid = _commit(self.root, "seed")
        self.assertRegex(self.oid, r"^[0-9a-f]{40}$")
        self.task = self.root / "docs/03.specs/0001-fixture/tasks/tsk-0001-proof.md"
        self.task.parent.mkdir(parents=True)
        self.url = f"https://github.com/buenhyden/Project-Template/commit/{self.oid}"
        self.link = f"[commit]({self.url})"

    def _prior(self, proof: str) -> str:
        self.task.write_text(_task(proof), encoding="utf-8")
        return _commit(self.root, "first completed proof")

    def _changed(self, current: str, revision: str | None = None) -> bool:
        return _task_input_changed_since_proof(
            self.root, self.task, current, revision=revision, generation="6.0.0"
        )

    def test_first_proof_bare_oid_to_exact_canonical_link(self) -> None:
        self._prior(self.oid)
        self.assertFalse(self._changed(_task(self.oid)))
        self.assertFalse(self._changed(_task(self.link)))
        self.assertTrue(self._changed(_task(self.link, command="other command")))
        self.assertTrue(self._changed(_task(self.link, result="FAIL")))
        self.assertTrue(self._changed(_task(self.link, mapping="Other")))
        self.assertTrue(self._changed(_task(self.link, criterion="Other result.")))

    def test_equivalence_is_bidirectional_for_ssh_origin(self) -> None:
        _git(
            self.root,
            "remote",
            "set-url",
            "origin",
            "git@github.com:buenhyden/Project-Template.git",
        )
        self._prior(self.link)
        self.assertFalse(self._changed(_task(self.oid)))

    def test_rejects_other_destinations_and_noncanonical_links(self) -> None:
        self._prior(self.oid)
        wrong_oid = "0" * 40 if self.oid != "0" * 40 else "1" * 40
        rejected = (
            f"[commit](https://example.com/buenhyden/Project-Template/commit/{self.oid})",
            f"[commit](https://github.com/other/Project-Template/commit/{self.oid})",
            f"[commit](https://github.com/buenhyden/other/commit/{self.oid})",
            f"[commit](https://github.com/buenhyden/Project-Template/commit/{wrong_oid})",
            f"[commit]({self.url}?plain=1)",
            f"[commit]({self.url}#diff)",
            f"[commit](http://github.com/buenhyden/Project-Template/commit/{self.oid})",
            f"[commit](https://github.com/buenhyden/Project-Template/blob/{self.oid})",
            f"[commit]({self.url}) extra",
        )
        for proof in rejected:
            with self.subTest(proof=proof):
                self.assertTrue(self._changed(_task(proof)))
        _git(
            self.root,
            "remote",
            "set-url",
            "origin",
            "https://github.com/other/Project-Template.git",
        )
        self.assertTrue(self._changed(_task(self.link)))

    def test_rejects_unavailable_origin(self) -> None:
        self._prior(self.oid)
        _git(self.root, "remote", "remove", "origin")
        self.assertTrue(self._changed(_task(self.link)))

    def test_rejects_malformed_origin_without_raising(self) -> None:
        self._prior(self.oid)
        _git(self.root, "remote", "set-url", "origin", "https://[bad/")
        self.assertTrue(self._changed(_task(self.link)))

    def test_rejects_oid_embedded_in_a_longer_identifier(self) -> None:
        self._prior(f"prefix{self.oid}suffix")
        self.assertTrue(self._changed(_task(f"prefix{self.link}suffix")))

    def test_rejects_unavailable_commit_object(self) -> None:
        missing_oid = "0" * 40 if self.oid != "0" * 40 else "1" * 40
        self._prior(missing_oid)
        self.assertTrue(
            self._changed(
                _task(
                    f"[commit](https://github.com/buenhyden/Project-Template/commit/{missing_oid})"
                )
            )
        )

    def test_rejects_noncommit_oid(self) -> None:
        blob = _git(self.root, "hash-object", "-w", "seed.txt")
        self._prior(blob)
        self.assertTrue(
            self._changed(
                _task(
                    f"[commit](https://github.com/buenhyden/Project-Template/commit/{blob})"
                )
            )
        )

    def test_rejects_commit_outside_retained_head(self) -> None:
        tree = _git(self.root, "rev-parse", "HEAD^{tree}")
        orphan = _git(
            self.root,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.test",
            "commit-tree",
            tree,
            "-m",
            "unreachable proof",
        )
        self._prior(orphan)
        self.assertTrue(
            self._changed(
                _task(
                    f"[commit](https://github.com/buenhyden/Project-Template/commit/{orphan})"
                )
            )
        )

    def test_rejects_future_commit_at_selected_older_horizon(self) -> None:
        tree = _git(self.root, "rev-parse", "HEAD^{tree}")
        future = _git(
            self.root,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.test",
            "commit-tree",
            tree,
            "-m",
            "future proof",
        )
        _git(self.root, "branch", "future-proof", future)
        horizon = self._prior(future)
        _git(
            self.root,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.test",
            "merge",
            "-q",
            "--no-ff",
            "--allow-unrelated-histories",
            "-s",
            "ours",
            "-m",
            "attach future proof",
            "future-proof",
        )
        self.assertFalse(self._changed(_task(future)))
        self.assertTrue(
            self._changed(
                _task(
                    f"[commit](https://github.com/buenhyden/Project-Template/commit/{future})"
                ),
                revision=horizon,
            )
        )

    def test_rejects_missing_blob_only_in_later_head_commit(self) -> None:
        self._prior(self.oid)
        (self.root / "later.txt").write_text(
            "later evidence context\n", encoding="utf-8"
        )
        _commit(self.root, "later unrelated context")
        blob = _git(self.root, "rev-parse", "HEAD:later.txt")
        object_path = self.root / ".git/objects" / blob[:2] / blob[2:]
        self.assertTrue(object_path.is_file())
        object_path.unlink()
        self.assertTrue(self._changed(_task(self.link)))

    def test_git_environment_cannot_redirect_to_foreign_repository(self) -> None:
        foreign = self.root / "foreign"
        foreign.mkdir()
        shutil.copytree(self.root / ".git", foreign / ".git")
        _git(
            self.root,
            "remote",
            "set-url",
            "origin",
            "https://github.com/other/repo.git",
        )
        with patch.dict(
            os.environ,
            {"GIT_DIR": str(foreign / ".git"), "GIT_WORK_TREE": str(foreign)},
        ):
            self.assertFalse(
                same_retained_commit_evidence(self.root, self.oid, self.link)
            )

    def test_git_environment_cannot_override_origin_config(self) -> None:
        _git(
            self.root,
            "remote",
            "set-url",
            "origin",
            "https://github.com/other/repo.git",
        )
        with patch.dict(
            os.environ,
            {
                "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": "remote.origin.url",
                "GIT_CONFIG_VALUE_0": "https://github.com/buenhyden/Project-Template.git",
            },
        ):
            self.assertFalse(
                same_retained_commit_evidence(self.root, self.oid, self.link)
            )

    def test_git_environment_cannot_supply_missing_head_object(self) -> None:
        self._prior(self.oid)
        (self.root / "later.txt").write_text("later context\n", encoding="utf-8")
        _commit(self.root, "later context")
        blob = _git(self.root, "rev-parse", "HEAD:later.txt")
        foreign = self.root / "foreign"
        foreign.mkdir()
        shutil.copytree(self.root / ".git", foreign / ".git")
        object_path = self.root / ".git/objects" / blob[:2] / blob[2:]
        self.assertTrue(object_path.is_file())
        object_path.unlink()
        with patch.dict(
            os.environ,
            {"GIT_ALTERNATE_OBJECT_DIRECTORIES": str(foreign / ".git/objects")},
        ):
            self.assertFalse(
                same_retained_commit_evidence(self.root, self.oid, self.link)
            )

    def test_shallow_history_rejects_link_in_both_directions(self) -> None:
        self._prior(self.oid)
        (self.root / ".git/shallow").write_text(
            _git(self.root, "rev-parse", "HEAD") + "\n", encoding="utf-8"
        )
        self.assertTrue(self._changed(_task(self.link)))
        (self.root / ".git/shallow").unlink()
        self.task.write_text(_task(self.link), encoding="utf-8")
        _commit(self.root, "completed linked proof")
        (self.root / ".git/shallow").write_text(
            _git(self.root, "rev-parse", "HEAD") + "\n", encoding="utf-8"
        )
        self.assertTrue(self._changed(_task(self.oid)))

    def test_existing_retained_proof_unchanged(self) -> None:
        self._prior(self.link)
        self.assertFalse(self._changed(_task(self.link)))


if __name__ == "__main__":
    unittest.main()
