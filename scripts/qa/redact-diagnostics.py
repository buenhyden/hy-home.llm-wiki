#!/usr/bin/env python3
"""Redact common credential forms from diagnostic text on standard input."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from diagnostic_secrets import GITHUB_TOKEN_RE, redact_credential_assignments  # noqa: E402


PATTERNS = (
    (
        re.compile(
            r"-----BEGIN (?P<label>(?:[A-Z0-9 ]+ )?PRIVATE KEY)-----.*?"
            r"(?:-----END (?P=label)-----|\Z)",
            re.DOTALL,
        ),
        "[REDACTED PRIVATE KEY]",
    ),
    (
        re.compile(r"(?i)(postgres(?:ql)?|mysql|mongodb|redis)://[^\s\"'`]+"),
        r"\1://[REDACTED]",
    ),
    (GITHUB_TOKEN_RE, "[REDACTED]"),
    (re.compile(r"(?:AKIA|ASIA)[A-Z0-9]{16}"), "[REDACTED]"),
)


def redact(text: str) -> str:
    private_key_pattern, private_key_replacement = PATTERNS[0]
    text = private_key_pattern.sub(private_key_replacement, text)
    text = redact_credential_assignments(text)
    for pattern, replacement in PATTERNS[1:]:
        text = pattern.sub(replacement, text)
    return text


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-chars", type=int)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    if args.max_chars is not None and args.max_chars < 0:
        raise SystemExit("--max-chars must be non-negative")
    text = redact(sys.stdin.read())
    if args.max_chars is not None:
        text = text[: args.max_chars]
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
