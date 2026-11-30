"""Read the single Commitizen grammar for local commit and release consumers."""

from __future__ import annotations

import re
import stat
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CommitContract:
    schema: re.Pattern[str]
    parser: re.Pattern[str]
    generated_merge: re.Pattern[str]
    generated_revert: re.Pattern[str]
    breaking_footer: re.Pattern[str]
    allowed_prefixes: tuple[str, ...]


def load_contract(path: Path = Path(".cz.toml")) -> CommitContract:
    """Fail closed if the trusted Commitizen configuration is incomplete."""

    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("canonical Commitizen config must be a regular file")
        config = tomllib.loads(path.read_text(encoding="utf-8"))["tool"]["commitizen"]
        customize = config["customize"]
        prefixes = config["allowed_prefixes"]
        if not isinstance(prefixes, list) or not all(
            isinstance(prefix, str) and prefix for prefix in prefixes
        ):
            raise ValueError("Commitizen allowed_prefixes must be nonempty strings")
        return CommitContract(
            schema=re.compile(customize["schema_pattern"]),
            parser=re.compile(customize["commit_parser"]),
            generated_merge=re.compile(customize["generated_merge_pattern"]),
            generated_revert=re.compile(customize["generated_revert_pattern"]),
            breaking_footer=re.compile(customize["breaking_footer_pattern"]),
            allowed_prefixes=tuple(prefixes),
        )
    except (
        OSError,
        UnicodeError,
        KeyError,
        TypeError,
        re.error,
        tomllib.TOMLDecodeError,
    ) as error:
        raise ValueError(
            f"canonical Commitizen grammar is unavailable: {error}"
        ) from error


def parse_conventional(
    message: str, contract: CommitContract | None = None
) -> re.Match[str] | None:
    """Use both configured patterns, leaving normal validation to Commitizen."""

    current = contract if contract is not None else load_contract()
    candidate = message.strip()
    if current.schema.fullmatch(candidate) is None:
        return None
    return current.parser.fullmatch(candidate)


def classify_generated(
    message: str, contract: CommitContract | None = None
) -> str | None:
    """Classify exact generated Git shapes using only configured patterns."""

    current = contract if contract is not None else load_contract()
    candidate = message.strip()
    if current.generated_merge.fullmatch(candidate):
        return "merge"
    if current.generated_revert.fullmatch(candidate):
        return "revert"
    return None


def is_breaking(
    match: re.Match[str], body: str, contract: CommitContract | None = None
) -> bool:
    current = contract if contract is not None else load_contract()
    return bool(match.group("breaking") or current.breaking_footer.search(body))
