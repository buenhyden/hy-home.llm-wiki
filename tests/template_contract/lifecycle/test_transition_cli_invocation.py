"""Exercise ancestry reuse and failure propagation through the transitions CLI."""

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/lib"))
sys.path.insert(0, str(ROOT / "scripts/validation"))
import spec_plan_authority as authority
import transitions


class TransitionCliInvocationTests(unittest.TestCase):
    def test_same_history_reused_only_within_one_cli_call(self):
        def validate():
            for _ in range(2):
                self.assertIsNone(
                    authority._adoption_parent_at_commit(ROOT, "head", "old")
                )
            return 0

        with (
            mock.patch.object(
                transitions, "validate_transitions", side_effect=validate
            ),
            mock.patch.object(
                authority, "_ancestry_declaration", return_value=("4.0.0", None)
            ) as reads,
            mock.patch(
                "legacy_archive_contract.cached_registry_history_available",
                return_value=True,
            ),
        ):
            self.assertEqual(0, transitions.main([]))
            self.assertEqual(2, reads.call_count)
            self.assertEqual(0, transitions.main([]))
            self.assertEqual(4, reads.call_count)

    def test_cli_preserves_unavailable_warmed_history(self):
        def validate():
            authority._adoption_parent_at_commit(ROOT, "head", "old")
            with self.assertRaises(authority.ContractSelectionError) as raised:
                authority._adoption_parent_at_commit(ROOT, "head", "old")
            self.assertEqual("AUTH_HISTORY_UNAVAILABLE", raised.exception.code)
            return 1

        with (
            mock.patch.object(
                transitions, "validate_transitions", side_effect=validate
            ),
            mock.patch.object(
                authority, "_ancestry_declaration", return_value=("4.0.0", None)
            ),
            mock.patch(
                "legacy_archive_contract.cached_registry_history_available",
                return_value=False,
            ),
        ):
            self.assertEqual(1, transitions.main([]))


if __name__ == "__main__":
    unittest.main()
