#!/usr/bin/env python3
"""Write a release pull-request body from explicit current context."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/lib"))
from release_pr_body import PullRequestContext, render_pull_request_body  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--template",
        type=Path,
        default=ROOT / ".github/PULL_REQUEST_TEMPLATE.md",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--spec-path", required=True)
    parser.add_argument("--summary", action="append", required=True)
    parser.add_argument("--verification", action="append", required=True)
    parser.add_argument("--risk", action="append", required=True)
    parser.add_argument("--rollback", action="append", required=True)
    args = parser.parse_args(argv)

    context = PullRequestContext(
        spec_path=args.spec_path,
        summary=tuple(args.summary),
        verification=tuple(args.verification),
        risks=tuple(args.risk),
        rollback=tuple(args.rollback),
    )
    rendered = render_pull_request_body(
        args.template.read_text(encoding="utf-8"),
        context,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"Release pull-request body written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
