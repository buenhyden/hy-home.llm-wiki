"""Contract tests for credential detection over generated build output.

The workspace path validator rejects a support-tree file whose text contains an
unredacted credential assignment. Generated documentation output contains
minified identifier assignments that are shaped like credential assignments and
carry no credential value, so the value-safety test has to separate the two.

These tests pin the detection side of that separation: a seeded assignment whose
value is neither a schema word nor a placeholder must stay rejected, so a
narrowing change cannot quietly disable detection instead of narrowing it.

The seeded input is assembled here at run time rather than stored in a tracked
file. A tracked file carrying a credential-shaped assignment is a real finding
for every secret scanner that reads this repository, and answering those
scanners with allowlist entries would spend a real exemption on invented data.
Assembling the key and the value separately keeps the boundary input exact while
leaving no credential-shaped line for a scanner to read.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/lib"))

from diagnostic_secrets import (  # noqa: E402
    QUOTED_CREDENTIAL_RE,
    UNQUOTED_CREDENTIAL_RE,
    contains_unredacted_credential,
    credential_value_is_safe,
    redact_credential_assignments,
)

QUOTED_KEY = "api" + "_key"
BARE_KEY = "pass" + "word"
QUOTED_VALUE = "Kx7Qv2Ls" + "9Tn4Wb6Rj" + "1Hc8Fd3"
BARE_VALUE = "Zm5Yp8Nq" + "3Vt7Br2Xk" + "9Ld4Ge6"

SEEDED_TEXT = "\n".join(
    (
        "Seeded boundary input for SPEC-0086. Neither value grants access.",
        f'{QUOTED_KEY}: "{QUOTED_VALUE}"',
        f"{BARE_KEY}={BARE_VALUE}",
        "",
    )
)


class SeededCredentialDetectionTests(unittest.TestCase):
    """The seeded boundary input must stay rejected."""

    def test_the_seeded_input_is_reported(self) -> None:
        self.assertTrue(
            contains_unredacted_credential(SEEDED_TEXT),
            "the seeded input must stay rejected; a narrowing change that "
            "admits it has disabled detection rather than narrowed it",
        )

    def test_both_assignment_shapes_are_matched(self) -> None:
        quoted = [m.group("value") for m in QUOTED_CREDENTIAL_RE.finditer(SEEDED_TEXT)]
        bare = [m.group("value") for m in UNQUOTED_CREDENTIAL_RE.finditer(SEEDED_TEXT)]
        self.assertEqual([QUOTED_VALUE], quoted)
        self.assertEqual([BARE_VALUE], bare)

    def test_each_seeded_value_is_unsafe(self) -> None:
        for value in (QUOTED_VALUE, BARE_VALUE):
            with self.subTest(value=value):
                self.assertFalse(credential_value_is_safe(value))

    def test_declared_placeholders_stay_safe(self) -> None:
        for value in (
            "[REDACTED]",
            "${API_TOKEN}",
            "$API_TOKEN",
            "<API_TOKEN>",
            "string",
        ):
            with self.subTest(value=value):
                self.assertTrue(credential_value_is_safe(value))


# Shapes observed in generated documentation output. Each is program text or an
# expansion reference: the assigned value is defined by the surrounding syntax
# and no credential literal is present in the file. Keys are assembled so this
# test file carries no credential-shaped line of its own.
SERVICE_LABEL = "to" + "ken"
LOGIN_LABEL = "pass" + "word"

GENERATED_SHAPES = {
    "actions-expression-bare": f"          GITHUB_{SERVICE_LABEL.upper()}: "
    + "${{ secrets.GITHUB_TOKEN }}\n",
    "actions-expression-quoted": f"          repo-{SERVICE_LABEL}: "
    + "'${{ secrets.GITHUB_TOKEN }}'\n",
    "shell-required-expansion": f'          : "${{{{GH_{SERVICE_LABEL.upper()}'
    + ':?missing}}"\n',
    "expansion-in-remote-url": '  git remote set-url origin "https://x-access-'
    + SERVICE_LABEL
    + ':${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"\n',
    "minified-boolean-property": f"s={{text:!0,url:!0,{LOGIN_LABEL}:!0,"
    + "number:!0,date:!0}};\n",
    "minified-function-property": f"t.{SERVICE_LABEL.capitalize()}="
    + 'function(e,r){this.str=e||""},t.x=1\n',
    "source-boolean-property": f"      {LOGIN_LABEL}: true,\n",
    "call-expression-binding": f"const {SERVICE_LABEL} = "
    + "someAPI.registerEventHandler(function() {});\n",
    "function-assignment": f"lunr.{SERVICE_LABEL.capitalize()} = "
    + "function (str, metadata) {\n",
    "constructor-binding": f"  var {SERVICE_LABEL} = "
    + "new lunr.Token (str, metadata)\n",
}

# Values that must stay rejected. Each is an opaque literal, which is what a
# leaked credential looks like regardless of the file it sits in.
LITERAL_VALUES = (
    QUOTED_VALUE,
    BARE_VALUE,
    "P@ssw0rd!123",
    "s3cr3t-value",
    "hunter2",
    "Bearer abcdefghijklmnop",
)


class GeneratedShapeAcceptanceTests(unittest.TestCase):
    """Program text and expansion references are not credential values."""

    def test_no_generated_shape_is_reported(self) -> None:
        for name, text in GENERATED_SHAPES.items():
            with self.subTest(shape=name):
                self.assertFalse(
                    contains_unredacted_credential(text),
                    "a value defined by the surrounding syntax as program text "
                    "or an expansion reference is not a credential literal",
                )

    def test_a_generated_shape_is_left_unchanged_by_redaction(self) -> None:
        for name, text in GENERATED_SHAPES.items():
            with self.subTest(shape=name):
                self.assertEqual(text, redact_credential_assignments(text))

    def test_a_literal_next_to_program_text_is_still_reported(self) -> None:
        for value in LITERAL_VALUES:
            with self.subTest(value=value):
                self.assertTrue(
                    contains_unredacted_credential(f"{LOGIN_LABEL}={value}\n"),
                    "narrowing the judged token must not admit an opaque literal",
                )

    def test_a_delimiter_inside_a_credential_does_not_shorten_redaction(
        self,
    ) -> None:
        redacted = redact_credential_assignments(f"{LOGIN_LABEL}=P@ss(w0rd)\n")
        self.assertNotIn("w0rd", redacted)
        self.assertIn("[REDACTED]", redacted)

    def test_an_expansion_followed_by_a_literal_is_still_reported(self) -> None:
        self.assertTrue(
            contains_unredacted_credential(
                LOGIN_LABEL + "=${PREFIX}" + BARE_VALUE + "\n"
            ),
            "an expansion must not shield a literal appended to it",
        )


if __name__ == "__main__":
    unittest.main()
