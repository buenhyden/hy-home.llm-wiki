"""Prepare release notes and publish an immutable, verified GitHub release.

The prepare command writes only CHANGELOG.md in a trusted main checkout.
The publish command requires the reviewed notes already merged at the exact
main commit supplied by the operator. It never rewrites an existing tag or
asset. Both commands fail closed on missing history or mismatched evidence.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from functools import cmp_to_key
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from commit_contract import (  # noqa: E402
    classify_generated,
    is_breaking,
    load_contract,
    parse_conventional,
)

VERSION = re.compile(
    r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?\Z"
)
OID = re.compile(r"[0-9a-f]{40}\Z")
HEADER = "# Changelog\n\n"
GROUPS = {
    "feat": "Added",
    "fix": "Fixed",
    "perf": "Performance",
    "refactor": "Changed",
    "revert": "Removed",
    "docs": "Documentation",
    "test": "Testing",
    "style": "Styles",
    "build": "Maintenance",
    "ci": "Maintenance",
    "chore": "Maintenance",
    "deps": "Dependencies",
}


class ReleaseError(Exception):
    pass


def safe_env(*, token: str | None = None, repo: str | None = None) -> dict[str, str]:
    """Exclude Git overrides and object-replacement controls from child tools."""

    clean = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    clean.update(
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
    )
    if token is not None:
        clean["GH_TOKEN"] = token
        clean["GH_HOST"] = "github.com"
    if repo is not None:
        clean["GH_REPO"] = repo
    return clean


def run(
    *args: str,
    input_bytes: bytes | None = None,
    env: dict[str, str] | None = None,
) -> bytes:
    try:
        result = subprocess.run(
            args,
            input=input_bytes,
            capture_output=True,
            check=False,
            env=env if env is not None else safe_env(),
        )
    except OSError as error:
        raise ReleaseError(f"{args[0]} is unavailable: {error}") from error
    if result.returncode:
        raise ReleaseError(
            f"{args[0]} failed: {result.stderr.decode(errors='replace')[:300]}"
        )
    return result.stdout


def git(*args: str) -> str:
    return run("git", "--no-optional-locks", *args).decode().strip()


def git_exit(*args: str) -> int:
    try:
        result = subprocess.run(
            ("git", "--no-optional-locks", *args),
            capture_output=True,
            check=False,
            env=safe_env(),
        )
    except OSError as error:
        raise ReleaseError(f"Git is unavailable: {error}") from error
    if result.returncode not in (0, 1):
        raise ReleaseError(
            f"Git could not inspect history: {result.stderr.decode(errors='replace')[:300]}"
        )
    return result.returncode


def commit_patterns() -> tuple[re.Pattern[str], re.Pattern[str]]:
    try:
        contract = load_contract()
        return contract.schema, contract.parser
    except ValueError as error:
        raise ReleaseError(
            f"canonical Commitizen grammar is unavailable: {error}"
        ) from error


def commit_schema_accepts(message: str) -> bool:
    try:
        return parse_conventional(message) is not None
    except ValueError as error:
        raise ReleaseError(
            f"canonical Commitizen grammar is unavailable: {error}"
        ) from error


def semver(value: str) -> tuple[int, int, int, tuple[str, ...]]:
    match = VERSION.fullmatch(value)
    if not match:
        raise ReleaseError("version must be exact vMAJOR.MINOR.PATCH[-PRERELEASE]")
    pre = tuple(match.group(4).split(".")) if match.group(4) else ()
    if len(pre) > 8 or any(
        len(part) > 32 or (part.isdigit() and len(part) > 1 and part[0] == "0")
        for part in pre
    ):
        raise ReleaseError("invalid or excessive prerelease identifiers")
    if any(len(part) > 16 for part in match.groups()[:3]):
        raise ReleaseError("version number is too large")
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), pre


def compare_version(left: str, right: str) -> int:
    a, b = semver(left), semver(right)
    if a[:3] != b[:3]:
        return (a[:3] > b[:3]) - (a[:3] < b[:3])
    if not a[3] or not b[3]:
        return (not a[3]) - (not b[3])
    for x, y in zip(a[3], b[3]):
        if x == y:
            continue
        if x.isdigit() and y.isdigit():
            return (int(x) > int(y)) - (int(x) < int(y))
        if x.isdigit() != y.isdigit():
            return -1 if x.isdigit() else 1
        return (x > y) - (x < y)
    return (len(a[3]) > len(b[3])) - (len(a[3]) < len(b[3]))


def require_checkout(main_oid: str) -> None:
    if not OID.fullmatch(main_oid):
        raise ReleaseError("main_oid must be a full 40-character lowercase commit OID")
    if Path(git("rev-parse", "--show-toplevel")).resolve() != Path.cwd().resolve():
        raise ReleaseError("repository root differs from the current directory")
    if git("rev-parse", "--is-shallow-repository") != "false":
        raise ReleaseError("complete Git history is required")
    if git("symbolic-ref", "--quiet", "--short", "HEAD") != "main":
        raise ReleaseError("release dispatch must check out trusted main")
    if (
        git("rev-parse", "HEAD") != main_oid
        or git("rev-parse", "refs/remotes/origin/main") != main_oid
    ):
        raise ReleaseError("main HEAD or origin/main differs from the fixed input OID")
    if git("status", "--porcelain"):
        raise ReleaseError("trusted main checkout must be clean")
    missing = git("rev-list", "--objects", "--missing=print", main_oid)
    if any(line.startswith("?") for line in missing.splitlines()):
        raise ReleaseError("reachable Git history is incomplete")


def current_tags(main_oid: str) -> list[str]:
    tags = []
    for tag in git("tag", "--list", "v*").splitlines():
        if not VERSION.fullmatch(tag):
            continue
        tag_oid = git("rev-parse", "--verify", f"{tag}^{{commit}}")
        if git_exit("merge-base", "--is-ancestor", tag_oid, main_oid) == 0:
            tags.append(tag)
    return sorted(tags, key=cmp_to_key(compare_version))


def previous_tag(version: str, main_oid: str) -> str | None:
    tags = current_tags(main_oid)
    older = [tag for tag in tags if compare_version(tag, version) < 0]
    if any(compare_version(tag, version) > 0 for tag in tags):
        raise ReleaseError("requested version is older than an existing main tag")
    return older[-1] if older else None


def changelog_at(oid: str) -> str:
    mode = git("ls-tree", "--format=%(objectmode) %(objecttype)", oid, "CHANGELOG.md")
    if not mode:
        return HEADER
    if mode != "100644 blob":
        raise ReleaseError(
            "committed CHANGELOG.md must be a regular nonexecutable file"
        )
    content = run("git", "show", f"{oid}:CHANGELOG.md").decode("utf-8")
    if not content.startswith(HEADER):
        raise ReleaseError("existing CHANGELOG.md has no canonical header")
    return content


def release_entry(version: str, source_oid: str, previous: str | None) -> str:
    range_arg = f"{previous}..{source_oid}" if previous else source_oid
    raw = run("git", "log", "--no-merges", "--format=%H%x00%s%x00%b%x00", range_arg)
    fields = raw.decode("utf-8").split("\0") if raw else []
    if fields and not fields[-1].strip():
        fields.pop()
    if len(fields) % 3:
        raise ReleaseError("Git log record is malformed")
    try:
        contract = load_contract()
    except ValueError as error:
        raise ReleaseError(
            f"canonical Commitizen grammar is unavailable: {error}"
        ) from error
    buckets: dict[str, list[str]] = {}
    for index in range(0, len(fields), 3):
        oid, subject, body = fields[index : index + 3]
        oid = oid.strip()
        message = subject + ("\n\n" + body.rstrip("\r\n") if body.strip() else "")
        match = parse_conventional(message, contract)
        if match is None:
            if classify_generated(message, contract) == "revert":
                buckets.setdefault("Removed", []).append(
                    f"- {subject.strip()} (`{oid[:12]}`)"
                )
            continue
        change_type = match.group("change_type").casefold()
        if change_type == "release":
            continue
        group = (
            "Breaking Changes"
            if is_breaking(match, body, contract)
            else GROUPS.get(change_type, "Maintenance")
        )
        scope = f"**{match.group('scope')}:** " if match.group("scope") else ""
        buckets.setdefault(group, []).append(
            f"- {scope}{match.group('message')} (`{oid[:12]}`)"
        )
    date = git("show", "-s", "--format=%cI", source_oid)[:10]
    marker = (
        f"<!-- release-source: {source_oid}; previous-tag: {previous or 'none'} -->"
    )
    lines = [f"## [{version}] - {date}", marker, ""]
    for group in sorted(buckets):
        lines.extend([f"### {group}", *reversed(buckets[group]), ""])
    if not buckets:
        lines.extend(["No conventional changes in this range.", ""])
    return "\n".join(lines) + "\n"


def expected_changelog(version: str, source_oid: str, previous: str | None) -> str:
    existing = changelog_at(source_oid)
    if f"## [{version}]" in existing:
        raise ReleaseError("version already exists in source changelog")
    entry = release_entry(version, source_oid, previous)
    rest = existing[len(HEADER) :]
    # The entry's trailing blank line separates it from an older entry; a first
    # changelog ends at one newline, as `git diff --check` requires.
    return HEADER + (entry if rest else entry.rstrip("\n") + "\n") + rest


def prepare(version: str, main_oid: str) -> None:
    require_checkout(main_oid)
    if git("tag", "--list", version):
        raise ReleaseError(
            "version tag already exists; preparation must precede tagging"
        )
    previous = previous_tag(version, main_oid)
    path = Path("CHANGELOG.md")
    if path.exists() and (path.is_symlink() or not path.is_file()):
        raise ReleaseError("CHANGELOG.md is not a regular file")
    path.write_text(expected_changelog(version, main_oid, previous), encoding="utf-8")
    print(f"Prepared CHANGELOG.md for {version} from {previous or 'root'}..{main_oid}")


def publication_notes(version: str, main_oid: str) -> str:
    content = changelog_at(main_oid)
    match = re.search(
        rf"^## \[{re.escape(version)}\] - [0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}\n"
        r"<!-- release-source: ([0-9a-f]{40}); previous-tag: (v[^ >]+|none) -->\n",
        content,
        flags=re.MULTILINE,
    )
    if not match:
        raise ReleaseError("merged main lacks release notes for requested version")
    source_oid, previous = match.group(1), match.group(2)
    parents = git("rev-list", "--parents", "-n", "1", main_oid).split()[1:]
    if source_oid not in parents:
        raise ReleaseError("release note source must be a direct parent of fixed main")
    changed = git("diff", "--name-only", source_oid, main_oid).splitlines()
    if changed != ["CHANGELOG.md"]:
        raise ReleaseError("release note integration changed files beyond CHANGELOG.md")
    expected_previous = previous_tag(version, source_oid)
    if previous != (expected_previous or "none"):
        raise ReleaseError("release note tag range differs from source history")
    if content != expected_changelog(version, source_oid, expected_previous):
        raise ReleaseError("merged changelog differs from exact prepared bytes")
    next_entry = content.find("\n## [", match.end())
    return (
        content[match.start() : next_entry if next_entry >= 0 else len(content)].strip()
        + "\n"
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never relay a bearer credential to a redirect target."""

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def http_open(request: urllib.request.Request, *, timeout: int):
    return urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout)


def api(
    method: str,
    path: str,
    token: str,
    body: dict | None = None,
    *,
    missing_ok: bool = False,
) -> dict | None:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        "https://api.github.com" + path,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            **({"Content-Type": "application/json"} if body is not None else {}),
        },
    )
    try:
        with http_open(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if missing_ok and error.code == 404:
            return None
        raise ReleaseError(
            f"GitHub API {method} {path} returned HTTP {error.code}"
        ) from error
    except (OSError, ValueError) as error:
        raise ReleaseError(
            f"GitHub API {method} {path} unavailable: {error}"
        ) from error


def tag_target(repo: str, version: str, token: str) -> str | None:
    escaped = urllib.parse.quote(version, safe="")
    ref = api("GET", f"/repos/{repo}/git/ref/tags/{escaped}", token, missing_ok=True)
    if ref is None:
        return None
    target = ref["object"]
    for _ in range(3):
        if target["type"] == "commit":
            return target["sha"]
        if target["type"] != "tag":
            break
        tag = api("GET", f"/repos/{repo}/git/tags/{target['sha']}", token)
        target = tag["object"]
    raise ReleaseError("release tag does not resolve to a commit")


def require_remote_main(repo: str, main_oid: str, token: str) -> None:
    ref = api("GET", f"/repos/{repo}/git/ref/heads/main", token)
    if (
        ref.get("object", {}).get("type") != "commit"
        or ref["object"].get("sha") != main_oid
    ):
        raise ReleaseError("remote main moved from fixed publication OID")


def require_strict_distribution() -> None:
    """Validate the exact checked-out main skeleton before any remote write."""

    run(
        sys.executable,
        "scripts/validation/workspace.py",
        "template-distribution",
        "--strict",
    )


def archive(main_oid: str, version: str) -> tuple[str, bytes, bytes]:
    name = f"Project-Template-{version}.tar.gz"
    raw = run(
        "git",
        "archive",
        "--format=tar",
        f"--prefix=Project-Template-{version}/",
        main_oid,
    )
    output = io.BytesIO()
    with gzip.GzipFile(
        fileobj=output, mode="wb", filename="", mtime=0, compresslevel=9
    ) as zipped:
        zipped.write(raw)
    asset = output.getvalue()
    checksums = f"{hashlib.sha256(asset).hexdigest()}  {name}\n".encode()
    return name, asset, checksums


def asset_bytes(version: str, name: str, token: str) -> bytes:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ReleaseError("explicit GitHub repository is required for asset download")
    with tempfile.TemporaryDirectory(prefix="versioned-release-") as temporary:
        run(
            "gh",
            "release",
            "download",
            version,
            "--repo",
            repo,
            "--pattern",
            name,
            "--dir",
            temporary,
            env=safe_env(token=token, repo=repo),
        )
        path = Path(temporary) / name
        if not path.is_file():
            raise ReleaseError(f"release asset {name} is unavailable")
        return path.read_bytes()


def upload_asset(
    upload_url: str,
    name: str,
    content: bytes,
    token: str,
    *,
    repo: str | None = None,
    release_id: int | None = None,
) -> None:
    if not upload_url.endswith("{?name,label}"):
        raise ReleaseError("untrusted GitHub release upload template")
    base = upload_url.removesuffix("{?name,label}")
    parsed = urllib.parse.urlparse(base)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "uploads.github.com"
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ReleaseError("untrusted GitHub release upload endpoint")
    if repo is not None and release_id is not None:
        expected_path = f"/repos/{repo}/releases/{release_id}/assets"
        if parsed.path != expected_path:
            raise ReleaseError("release upload endpoint differs from selected release")
    elif not re.fullmatch(
        r"/repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/releases/[0-9]+/assets", parsed.path
    ):
        raise ReleaseError("release upload endpoint path is invalid")
    url = base + "?name=" + urllib.parse.quote(name)
    request = urllib.request.Request(
        url,
        data=content,
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/octet-stream",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with http_open(request, timeout=120) as response:
            result = json.load(response)
    except (urllib.error.HTTPError, OSError, ValueError) as error:
        raise ReleaseError(f"GitHub release asset upload failed: {error}") from error
    if result.get("state") != "uploaded" or result.get("size") != len(content):
        raise ReleaseError(f"uploaded asset {name} lacks complete size evidence")


def verify_release_metadata(
    release: dict, version: str, main_oid: str, notes: str
) -> None:
    if (
        release.get("tag_name") != version
        or release.get("target_commitish") != main_oid
        or release.get("name") != version
        or release.get("body") != notes
        or type(release.get("prerelease")) is not bool
        or release["prerelease"] != ("-" in version)
        or type(release.get("draft")) is not bool
    ):
        raise ReleaseError("release metadata differs from fixed release evidence")


def release_assets(release: dict) -> dict[str, dict]:
    raw = release.get("assets")
    if not isinstance(raw, list) or any(
        not isinstance(item, dict) or not isinstance(item.get("name"), str)
        for item in raw
    ):
        raise ReleaseError("release asset inventory is malformed")
    assets = {item["name"]: item for item in raw}
    if len(assets) != len(raw):
        raise ReleaseError("release asset names are duplicated")
    return assets


def publish(version: str, main_oid: str) -> None:
    require_checkout(main_oid)
    notes = publication_notes(version, main_oid)
    require_strict_distribution()
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GH_TOKEN", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or not token:
        raise ReleaseError("GitHub repository and token are required for publication")
    name, archive_data, sums = archive(main_oid, version)
    wanted = {name: archive_data, "SHA256SUMS": sums}
    require_remote_main(repo, main_oid, token)
    target = tag_target(repo, version, token)
    if target is not None and target != main_oid:
        raise ReleaseError("existing version tag points to another commit")
    path = f"/repos/{repo}"
    if target is None:
        require_remote_main(repo, main_oid, token)
        try:
            api(
                "POST",
                path + "/git/refs",
                token,
                {"ref": f"refs/tags/{version}", "sha": main_oid},
            )
        except ReleaseError:
            if tag_target(repo, version, token) != main_oid:
                raise
    release = api(
        "GET",
        path + "/releases/tags/" + urllib.parse.quote(version),
        token,
        missing_ok=True,
    )
    if release is None:
        release = api(
            "POST",
            path + "/releases",
            token,
            {
                "tag_name": version,
                "target_commitish": main_oid,
                "name": version,
                "body": notes,
                "draft": True,
                "prerelease": "-" in version,
            },
        )
    verify_release_metadata(release, version, main_oid, notes)
    assets = release_assets(release)
    if set(assets) - set(wanted):
        raise ReleaseError("existing release contains an unexpected asset")
    for asset_name, expected in wanted.items():
        current = assets.get(asset_name)
        if current:
            if current.get("state") != "uploaded" or current.get("size") != len(
                expected
            ):
                raise ReleaseError(
                    f"existing {asset_name} has incomplete upload evidence"
                )
            if asset_bytes(version, asset_name, token) != expected:
                raise ReleaseError(
                    f"existing {asset_name} differs from deterministic bytes"
                )
        elif release.get("draft"):
            upload_asset(
                release["upload_url"],
                asset_name,
                expected,
                token,
                repo=repo,
                release_id=release["id"],
            )
        else:
            raise ReleaseError(
                f"published release is missing required asset {asset_name}"
            )
    if not release.get("draft"):
        if tag_target(repo, version, token) != main_oid:
            raise ReleaseError(
                "version tag moved during published release verification"
            )
        fresh_published = api(
            "GET", path + "/releases/tags/" + urllib.parse.quote(version), token
        )
        verify_release_metadata(fresh_published, version, main_oid, notes)
        if {
            name: item.get("id")
            for name, item in release_assets(fresh_published).items()
        } != {name: item.get("id") for name, item in assets.items()}:
            raise ReleaseError("published release assets changed during verification")
        if tag_target(repo, version, token) != main_oid:
            raise ReleaseError(
                "version tag moved during published release verification"
            )
        print(f"{version} already published with identical tag, notes and assets")
        return
    # Re-read after upload; publish only when the complete remote evidence exists.
    fresh = api("GET", path + "/releases/tags/" + urllib.parse.quote(version), token)
    verify_release_metadata(fresh, version, main_oid, notes)
    if not fresh["draft"]:
        raise ReleaseError("draft release was published by another actor")
    fresh_assets = release_assets(fresh)
    if set(fresh_assets) != set(wanted):
        raise ReleaseError("draft release assets are incomplete")
    for asset_name, expected in wanted.items():
        asset_record = fresh_assets[asset_name]
        if asset_record.get("state") != "uploaded" or asset_record.get("size") != len(
            expected
        ):
            raise ReleaseError(f"draft {asset_name} has incomplete upload evidence")
        if asset_bytes(version, asset_name, token) != expected:
            raise ReleaseError(f"draft {asset_name} differs from deterministic bytes")
    if tag_target(repo, version, token) != main_oid:
        raise ReleaseError("version tag moved before release publication")
    require_remote_main(repo, main_oid, token)
    ready = api("GET", path + "/releases/tags/" + urllib.parse.quote(version), token)
    verify_release_metadata(ready, version, main_oid, notes)
    if not ready["draft"] or {
        name: item.get("id") for name, item in release_assets(ready).items()
    } != {name: item.get("id") for name, item in fresh_assets.items()}:
        raise ReleaseError("draft release changed after asset verification")
    final = api("PATCH", path + f"/releases/{fresh['id']}", token, {"draft": False})
    verify_release_metadata(final, version, main_oid, notes)
    if final["draft"]:
        raise ReleaseError("GitHub did not confirm release publication")
    final_assets = release_assets(final)
    if {
        asset_name: (record.get("id"), record.get("state"), record.get("size"))
        for asset_name, record in final_assets.items()
    } != {
        asset_name: (record.get("id"), "uploaded", len(wanted[asset_name]))
        for asset_name, record in fresh_assets.items()
    }:
        raise ReleaseError("published release assets differ from verified draft assets")
    if tag_target(repo, version, token) != main_oid:
        raise ReleaseError("version tag moved during release publication")
    print(f"Published {version} at {main_oid} with verified archive and SHA256SUMS")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "publish"))
    parser.add_argument("--version", required=True)
    parser.add_argument("--main-oid", required=True)
    args = parser.parse_args()
    try:
        semver(args.version)
        if not OID.fullmatch(args.main_oid):
            raise ReleaseError(
                "main_oid must be a full 40-character lowercase commit OID"
            )
        if args.mode == "prepare":
            prepare(args.version, args.main_oid)
        else:
            publish(args.version, args.main_oid)
    except ReleaseError as error:
        print(f"Release refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
