#!/usr/bin/env bash
# Build or serve registered documentation through an isolated MkDocs source tree.
set -euo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
COMMAND="${1:-build}"
case "$COMMAND" in
  build|serve) ;;
  *) echo "Usage: $0 {build|serve}" >&2; exit 1 ;;
esac
cd -- "$REPO_ROOT"
if [[ ! -f mkdocs.yml && ! -f mkdocs.yaml ]]; then
  echo "N/A: Docs site not configured; repository Markdown remains available."
  exit 0
fi
if ! command -v mkdocs > /dev/null 2>&1; then
  echo "NOT_RUN: Docs site configured, but mkdocs is not installed."
  exit 2
fi
if ! command -v python3 > /dev/null 2>&1; then
  echo "NOT_RUN: Docs source preparation requires python3."
  exit 2
fi

python3 - "$REPO_ROOT" "$COMMAND" <<'PY'
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import yaml

root = Path(sys.argv[1])
command = sys.argv[2]
sys.path.insert(0, str(root))
from scripts.lib.document_contracts import load_registry_structure, validate_document, validate_template_asset
from scripts.lib.document_path_binding import _posix_glob_match


def regular(path):
    current = root
    for part in path.relative_to(root).parts:
        if part == "..":
            raise ValueError("Documentation paths must stay inside the repository")
        current /= part
        if current.is_symlink() or current.is_mount():
            raise ValueError(f"Documentation path crosses a symlink or mount: {current.relative_to(root)}")
    if path.exists() and not (path.is_file() or path.is_dir()):
        raise ValueError(f"Documentation path is not a regular file or directory: {path.relative_to(root)}")
    return path


def build():
    config_path = regular(root / ("mkdocs.yml" if (root / "mkdocs.yml").is_file() else "mkdocs.yaml"))
    config = yaml.safe_load(config_path.read_text())
    if not isinstance(config, dict):
        raise ValueError("MkDocs configuration must be a mapping")
    extra = config.get("extra", {})
    root_layout = isinstance(extra, dict) and extra.get("project_template_root_sources") is True
    if "docs_dir" in config or not root_layout:
        source = Path(config.get("docs_dir", "docs"))
        source = regular(source if source.is_absolute() else root / source)
        for directory, names, files in os.walk(source, followlinks=False):
            for name in names + files:
                regular(Path(directory) / name)
        output = Path(config.get("site_dir", "site"))
        regular(output if output.is_absolute() else root / output)
        print("Using configured MkDocs source layout.", flush=True)
        return subprocess.run(["mkdocs", command, "--config-file", str(config_path)], cwd=root).returncode

    registry_path = regular(root / "docs/99.templates/registry.json")
    registry, diagnostics = load_registry_structure(registry_path)
    if registry is None or diagnostics:
        raise ValueError("Documentation Registry cannot be loaded")
    forms = {profile.template for profile in registry.profiles if profile.template}
    native_documents = {
        "AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md", "DESIGN.md",
        ".claude/README.md", ".codex/README.md",
        ".github/PULL_REQUEST_TEMPLATE.md", ".github/SECURITY.md",
    }
    # The Archive root is read from the Registry rather than listed here, so
    # selection keeps depending on Registry classification alone.
    archive_catalog = next(
        (target for profile in registry.profiles if profile.id == "archive:readme-catalog" for target in profile.targets),
        "",
    )
    archive_prefix = archive_catalog.rsplit("/", 1)[0] + "/" if "/" in archive_catalog else ""
    tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=root).split(b"\0"))
    paths = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=root)
    selected = []
    for raw in sorted(set(paths.split(b"\0")) - {b""}):
        relative = os.fsdecode(raw)
        document_candidate = relative.endswith(".md") or relative.startswith(("docs/", ".agents/"))
        matches = [profile for profile in registry.profiles if document_candidate and any(_posix_glob_match(pattern, relative) for pattern in profile.targets)]
        # A retained Archive body is not current documentation. Only the
        # archive:* profiles target the catalog and the route dispositions, so a
        # document under the Archive matched by any other profile is a frozen
        # body and is not a site source.
        if (
            archive_prefix
            and matches
            and relative.startswith(archive_prefix)
            and not any(profile.id.startswith("archive:") for profile in matches)
        ):
            continue
        machine = relative in {"docs/99.templates/registry.json", ".agents/roles/role-projections.json", ".agents/governance/example-admissions.json", ".claude/role-projections.json", ".codex/role-projections.json"} or (raw in tracked and relative.startswith("docs/99.templates/contracts/") and relative.endswith(".json"))
        native_asset = raw in tracked and (
            relative in {".github/CODEOWNERS", ".github/zizmor.yml", ".claude/settings.json"}
            or (Path(relative).parent == Path(".github/workflows") and Path(relative).suffix in {".yml", ".yaml"})
        )
        if not (matches or relative in forms or machine or native_asset or (raw in tracked and relative in native_documents)):
            continue
        source = regular(root / relative)
        if not source.is_file():
            continue
        text = source.read_text(encoding="utf-8")
        if relative in forms:
            errors = validate_template_asset(registry, path=relative, text=text)
        elif matches:
            errors = validate_document(registry, path=relative, text=text, root=root)
        elif machine:
            json.loads(text)
            errors = []
        else:
            errors = []
        if errors:
            raise ValueError(f"Documentation contract failed: {relative}: {errors[0].code}")
        selected.append(relative)

    def nav_paths(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, list):
            for item in value:
                yield from nav_paths(item)
        elif isinstance(value, dict):
            for item in value.values():
                yield from nav_paths(item)

    missing = [path for path in nav_paths(config.get("nav", [])) if "://" not in path and path not in selected]
    if missing:
        raise ValueError(f"MkDocs navigation is outside selected document sources: {missing}")
    output = Path(config.get("site_dir", "site"))
    if not output.is_absolute():
        output = root / output
    preview = root / "_workspace/repo-support/previews/docs-site"
    if not output.is_relative_to(preview):
        raise ValueError("Documentation output must remain within the registered docs-site preview subtree")
    regular(output)
    if any((root / os.fsdecode(raw)).is_relative_to(output) for raw in paths.split(b"\0") if raw):
        raise ValueError("Documentation output overlaps repository sources")
    with tempfile.TemporaryDirectory(prefix="project-template-docs-") as temporary:
        temporary = Path(temporary)
        source_root = temporary / "source"
        source_root.mkdir()
        for relative in selected:
            target = source_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(regular(root / relative), target)
        config["docs_dir"] = str(source_root)
        config["site_dir"] = str(output)
        hidden_roots = sorted({Path(relative).parts[0] for relative in selected if relative.startswith(".")})
        config["exclude_docs"] = str(config.get("exclude_docs", "")) + "\n" + "".join(f"!{name}/\n" for name in hidden_roots)
        staged_config = temporary / "mkdocs.yml"
        staged_config.write_text(yaml.safe_dump(config, sort_keys=False))
        print(f"Prepared {len(selected)} registered documentation sources; output: {output}", flush=True)
        if command == "serve":
            print("Serving an isolated source snapshot; restart this command after editing documents.", flush=True)
        result = subprocess.run(["mkdocs", command, "--config-file", str(staged_config)], cwd=root)
        if result.returncode == 0 and command == "build":
            print(f"Documentation built at {output}")
        return result.returncode


try:
    sys.exit(build())
except (OSError, ValueError, yaml.YAMLError, subprocess.CalledProcessError) as error:
    print(f"Documentation build failed: {error}", file=sys.stderr)
    sys.exit(1)
PY
