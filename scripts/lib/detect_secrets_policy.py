#!/usr/bin/env python3
"""Single governed detect-secrets configuration authority."""

from __future__ import annotations

import json
import re
from typing import Any


DETECT_SECRETS_VERSION = "1.5.0"
# The pre-commit selector intentionally omits provider-managed surfaces from
# generic hooks. Standalone repository secret validation is broader and uses
# its own cache/generated-only boundary below.
PRECOMMIT_GLOBAL_EXCLUDE = (
    r"(?x)^( \.claude($|/)| \.codex($|/)| \.git($|/)| "
    + r"\.history($|/)| \.mypy_cache($|/)| \.pytest_cache($|/)| "
    + r"\.ruff_cache($|/)| \.sisyphus($|/)| \.venv($|/)| "
    + r"coverage($|/)| dist($|/)| graphify-out($|/)| node_modules($|/)| "
    + r"storybook-static($|/) )"
)
STANDALONE_SECRET_SCAN_EXCLUDE = (
    r"(?x)^( \.git($|/)| \.history($|/)| \.mypy_cache($|/)| "
    + r"\.pytest_cache($|/)| \.ruff_cache($|/)| \.sisyphus($|/)| "
    + r"\.venv($|/)| coverage($|/)| dist($|/)| graphify-out($|/)| "
    + r"node_modules($|/)| storybook-static($|/) )"
)
DETECT_SECRETS_EXCLUDE = (
    r"^(uv\.lock|\.secrets\.baseline|\.gitleaks\.toml|\.env\.example)$"
)
DETECT_SECRETS_ARGS = (
    "--baseline",
    ".secrets.baseline",
)
DETECT_SECRETS_PLUGINS = {
    name: {"name": name}
    for name in (
        "ArtifactoryDetector",
        "AWSKeyDetector",
        "AzureStorageKeyDetector",
        "BasicAuthDetector",
        "CloudantDetector",
        "DiscordBotTokenDetector",
        "GitHubTokenDetector",
        "GitLabTokenDetector",
        "IbmCloudIamDetector",
        "IbmCosHmacDetector",
        "IPPublicDetector",
        "JwtTokenDetector",
        "MailchimpDetector",
        "NpmDetector",
        "OpenAIDetector",
        "PrivateKeyDetector",
        "PypiTokenDetector",
        "SendGridDetector",
        "SlackDetector",
        "SoftlayerDetector",
        "SquareOAuthDetector",
        "StripeDetector",
        "TelegramBotTokenDetector",
        "TwilioKeyDetector",
    )
}
DETECT_SECRETS_PLUGINS.update(
    {
        "Base64HighEntropyString": {
            "name": "Base64HighEntropyString",
            "limit": 4.5,
        },
        "HexHighEntropyString": {
            "name": "HexHighEntropyString",
            "limit": 3.0,
        },
        "KeywordDetector": {
            "name": "KeywordDetector",
            "keyword_exclude": "",
        },
    }
)
DETECT_SECRETS_FILTERS = {
    path: {"path": path}
    for path in (
        "detect_secrets.filters.allowlist.is_line_allowlisted",
        "detect_secrets.filters.heuristic.is_indirect_reference",
        "detect_secrets.filters.heuristic.is_likely_id_string",
        "detect_secrets.filters.heuristic.is_lock_file",
        "detect_secrets.filters.heuristic.is_not_alphanumeric_string",
        "detect_secrets.filters.heuristic.is_potential_uuid",
        "detect_secrets.filters.heuristic.is_prefixed_with_dollar_sign",
        "detect_secrets.filters.heuristic.is_sequential_string",
        "detect_secrets.filters.heuristic.is_swagger_file",
        "detect_secrets.filters.heuristic.is_templated_secret",
    )
}
DETECT_SECRETS_FILTERS.update(
    {
        # Exact public migration provenance values, verified against Git and
        # canonical raw-profile hashing; no other value is excluded.
        "detect_secrets.filters.regex.should_exclude_secret": {
            "path": "detect_secrets.filters.regex.should_exclude_secret",
            "pattern": [
                "\\A(?:547d2f191b7266c5cdc51ae2ebb104cf26dbe61b|f505073dfcc2a903af5f8cb6acc943ca0cab6b91f678923fee22e05c69fbdfbe)\\Z",
            ],
        },
        "detect_secrets.filters.common.is_baseline_file": {
            "path": "detect_secrets.filters.common.is_baseline_file",
            "filename": ".secrets.baseline",
        },
        "detect_secrets.filters.common.is_ignored_due_to_verification_policies": {
            "path": (
                "detect_secrets.filters.common.is_ignored_due_to_verification_policies"
            ),
            "min_level": 2,
        },
    }
)


def _exact_named_objects(
    value: object,
    *,
    identity_key: str,
    expected: dict[str, dict[str, Any]],
) -> bool:
    """Compare scanner settings semantically and reject duplicate names."""
    if not isinstance(value, list):
        return False
    actual: dict[str, dict[str, Any]] = {}
    for item in value:
        if not isinstance(item, dict):
            return False
        identity = item.get(identity_key)
        if not isinstance(identity, str) or identity in actual:
            return False
        actual[identity] = item
    return actual == expected


def baseline_configuration_is_governed(payload: object) -> bool:
    """Return whether a baseline uses the one governed scanner configuration."""
    return (
        isinstance(payload, dict)
        and payload.get("version") == DETECT_SECRETS_VERSION
        and _exact_named_objects(
            payload.get("plugins_used"),
            identity_key="name",
            expected=DETECT_SECRETS_PLUGINS,
        )
        and _exact_named_objects(
            payload.get("filters_used"),
            identity_key="path",
            expected=DETECT_SECRETS_FILTERS,
        )
    )


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_strict_json_bytes(raw: bytes) -> object:
    """Decode strict UTF-8 JSON while rejecting duplicates and constants."""

    def reject_constant(value: str) -> object:
        raise ValueError(f"non-finite JSON constant: {value}")

    return json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_unique_json_object,
        parse_constant=reject_constant,
    )


def validate_baseline_contract(payload: object) -> list[str]:
    """Validate the exact scanner configuration and an exception-free baseline."""
    if not isinstance(payload, dict):
        return ["baseline must be a JSON object"]

    errors: list[str] = []
    if set(payload) != {
        "version",
        "plugins_used",
        "filters_used",
        "results",
        "generated_at",
    }:
        errors.append("baseline top-level schema must be exact")
    if not baseline_configuration_is_governed(payload):
        errors.append("scanner configuration must be exact")
    generated_at = payload.get("generated_at")
    if (
        not isinstance(generated_at, str)
        or re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
            generated_at,
        )
        is None
    ):
        errors.append("generated_at must be an RFC 3339 UTC timestamp")
    if payload.get("results") != {}:
        errors.append("baseline results must be empty")
    return sorted(errors)
