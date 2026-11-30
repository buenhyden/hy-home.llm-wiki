#!/usr/bin/env bash
# prepare-release-template.sh
# Build a clean release-template preview without mutating dev maintenance history.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null || (cd "$SCRIPT_DIR/../.." && pwd))"
source "$REPO_ROOT/scripts/lib/project-template-identity.sh"

DRY_RUN=false
OUTPUT_DIR=""
CHANGELOG_REF=""

usage() {
  cat <<'USAGE'
Usage: bash scripts/ws.sh release-prep [--dry-run] --output-dir _workspace/repo-support/previews/release-template [--changelog-ref MAIN_COMMIT]

Creates a release-template preview under _workspace/repo-support/previews/ by copying tracked files,
removing dev-only project-content documents from the preview, refreshing README
indexes in the preview, and running strict template distribution validation.

Options:
  --dry-run          Print planned cleanup without writing the output directory.
  --output-dir PATH  Required. Must resolve below the registered previews root.
  --changelog-ref OID  Exact main commit whose tracked CHANGELOG.md is retained.
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
  --dry-run)
    DRY_RUN=true
    shift
    ;;
  --output-dir)
    OUTPUT_DIR="${2:-}"
    shift 2
    ;;
  --changelog-ref)
    CHANGELOG_REF="${2:-}"
    shift 2
    ;;
  -h | --help)
    usage
    exit 0
    ;;
  *)
    echo "Unknown option: $1" >&2
    usage >&2
    exit 1
    ;;
  esac
done

if [[ -z "$OUTPUT_DIR" ]]; then
  echo "Error: --output-dir is required." >&2
  usage >&2
  exit 1
fi

PREVIEW_PATH="$REPO_ROOT/_workspace/repo-support/previews"

reject_symlinked_preview_ancestors() {
  python3 - "$REPO_ROOT" "$OUTPUT_DIR" "$PREVIEW_PATH" <<'PY'
import os
from pathlib import Path
import stat
import sys

repo_root = Path(sys.argv[1])
raw_output = Path(sys.argv[2])
output = raw_output if raw_output.is_absolute() else repo_root / raw_output
registered_root = Path(sys.argv[3])

candidates = []
current = registered_root
while current != repo_root:
    candidates.append(current)
    current = current.parent

lexical_output = Path(os.path.abspath(output))
try:
    relative_output = lexical_output.relative_to(repo_root)
except ValueError:
    relative_output = None
if relative_output is not None:
    current = repo_root
    for part in relative_output.parts:
        current /= part
        candidates.append(current)

for candidate in dict.fromkeys(candidates):
    try:
        mode = candidate.lstat().st_mode
    except FileNotFoundError:
        continue
    except OSError as error:
        print(f"Error: cannot inspect release preview ancestor: {error}", file=sys.stderr)
        raise SystemExit(1)
    if stat.S_ISLNK(mode):
        try:
            display = candidate.relative_to(repo_root)
        except ValueError:
            display = candidate
        print(
            f"Error: release preview ancestor must not be a symlink: {display}",
            file=sys.stderr,
        )
        raise SystemExit(1)
PY
}

reject_symlinked_preview_ancestors

canonicalize_path() {
  local path="$1"
  python3 - "$REPO_ROOT" "$path" <<'PY'
import os
import sys

repo_root = sys.argv[1]
raw_path = sys.argv[2]
path = raw_path if os.path.isabs(raw_path) else os.path.join(repo_root, raw_path)
print(os.path.realpath(path))
PY
}

OUTPUT_DIR="$(canonicalize_path "$OUTPUT_DIR")"
PREVIEW_ROOT="$(canonicalize_path "$PREVIEW_PATH")"
case "$OUTPUT_DIR" in
"$PREVIEW_ROOT"/*) ;;
*)
  echo "Error: --output-dir must be inside the registered" 'repo-support/previews' "root." >&2
  echo "Resolved path: $OUTPUT_DIR" >&2
  exit 1
  ;;
esac

if ! project_template_root_is_base_template "$REPO_ROOT"; then
  echo "Error: release-template preparation requires a valid template workspace identity." >&2
  exit 1
fi

if [[ -n "$CHANGELOG_REF" ]]; then
  if [[ ! "$CHANGELOG_REF" =~ ^[0-9a-f]{40}$ ]]; then
    echo "Error: --changelog-ref requires a full commit OID." >&2
    exit 1
  fi
  actual_main="$(git -C "$REPO_ROOT" rev-parse --verify 'refs/remotes/origin/main^{commit}' 2>/dev/null)" || {
    echo "Error: origin/main is unavailable for changelog projection." >&2
    exit 1
  }
  if [[ "$CHANGELOG_REF" != "$actual_main" ]]; then
    echo "Error: --changelog-ref differs from the actual origin/main commit." >&2
    exit 1
  fi
fi

RELEASE_INVENTORY_FILE="$(mktemp /tmp/project-template-release-inventory.XXXXXX)"
RELEASE_OMISSIONS_FILE="$(mktemp /tmp/project-template-release-omissions.XXXXXX)"
cleanup_release_inventory() {
  rm -f -- "$RELEASE_INVENTORY_FILE" "$RELEASE_OMISSIONS_FILE"
}
trap cleanup_release_inventory EXIT

python3 - "$REPO_ROOT" "$RELEASE_INVENTORY_FILE" <<'PY'
import os
from pathlib import Path
import stat
import subprocess
import sys


repo_root = Path(sys.argv[1])
inventory_path = Path(sys.argv[2])


def git_paths(*arguments: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", os.fspath(repo_root), *arguments],
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        message = os.fsdecode(result.stderr).strip() or "git ls-files failed"
        print(f"Error: [RELEASE_INVENTORY_GIT] {message}", file=sys.stderr)
        raise SystemExit(1)
    return result.stdout


deleted_paths = frozenset(
    path
    for path in git_paths("ls-files", "--deleted", "-z").split(b"\0")
    if path
)
records: list[bytes] = []
for record in git_paths("ls-files", "--stage", "-z").split(b"\0"):
    if not record:
        continue
    try:
        metadata, raw_relative = record.split(b"\t", 1)
        mode, _object_id, stage = metadata.split(b" ", 2)
    except ValueError:
        print(
            f"Error: [RELEASE_INVENTORY_GIT] malformed staged entry: {record!r}",
            file=sys.stderr,
        )
        raise SystemExit(1)

    display = os.fsdecode(raw_relative)
    if stage != b"0" or mode not in {b"100644", b"100755"}:
        print(
            "Error: [RELEASE_INVENTORY_MODE] "
            f"{display}: Git mode must be 100644 or 100755 at stage 0; "
            f"observed {os.fsdecode(mode)} at stage {os.fsdecode(stage)}",
            file=sys.stderr,
        )
        raise SystemExit(1)

    components = display.split("/")
    if (
        not display
        or display.startswith("/")
        or any(component in {"", ".", ".."} for component in components)
    ):
        print(
            f"Error: [RELEASE_INVENTORY_PATH] unsafe tracked path: {display!r}",
            file=sys.stderr,
        )
        raise SystemExit(1)

    current = repo_root
    missing_ancestor = False
    for component in components[:-1]:
        current /= component
        try:
            component_mode = current.lstat().st_mode
        except FileNotFoundError:
            missing_ancestor = True
            break
        except OSError as error:
            print(
                f"Error: [RELEASE_INVENTORY_ANCESTOR] {display}: "
                f"cannot inspect {current}: {error}",
                file=sys.stderr,
            )
            raise SystemExit(1)
        if stat.S_ISLNK(component_mode):
            print(
                f"Error: [RELEASE_INVENTORY_ANCESTOR] {display}: "
                f"tracked path component is a symlink: {current}",
                file=sys.stderr,
            )
            raise SystemExit(1)
        if not stat.S_ISDIR(component_mode):
            print(
                f"Error: [RELEASE_INVENTORY_ANCESTOR] {display}: "
                f"tracked path component is not a directory: {current}",
                file=sys.stderr,
            )
            raise SystemExit(1)

    leaf = repo_root.joinpath(*components)
    if missing_ancestor:
        if raw_relative in deleted_paths:
            continue
        print(
            f"Error: [RELEASE_INVENTORY_ENTRY] {display}: "
            "tracked worktree path is unavailable",
            file=sys.stderr,
        )
        raise SystemExit(1)
    try:
        leaf_mode = leaf.lstat().st_mode
    except FileNotFoundError:
        if raw_relative in deleted_paths:
            continue
        print(
            f"Error: [RELEASE_INVENTORY_ENTRY] {display}: "
            "tracked worktree path is unavailable",
            file=sys.stderr,
        )
        raise SystemExit(1)
    except OSError as error:
        print(
            f"Error: [RELEASE_INVENTORY_ENTRY] {display}: "
            f"cannot inspect tracked worktree path: {error}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if stat.S_ISLNK(leaf_mode) or not stat.S_ISREG(leaf_mode):
        print(
            f"Error: [RELEASE_INVENTORY_ENTRY] {display}: "
            "tracked worktree path must be a real regular non-symlink file",
            file=sys.stderr,
        )
        raise SystemExit(1)
    records.append(raw_relative)

with inventory_path.open("wb") as inventory:
    for relative in records:
        inventory.write(relative + b"\0")
PY

python3 -B "$REPO_ROOT/scripts/validation/runtime.py" harness-contract

echo "Validating governed example admissions..."
OMITTED_EXAMPLE_ROOTS=()
if ! omitted_example_output="$(
  python3 "$REPO_ROOT/scripts/validation/workspace.py" example-admissions \
    --root "$REPO_ROOT" \
    --surface tracked \
    --print-release-omissions
)"; then
  echo "Error: failed to load governed release omissions." >&2
  exit 1
fi
if [[ -n "$omitted_example_output" ]]; then
  mapfile -t OMITTED_EXAMPLE_ROOTS <<<"$omitted_example_output"
fi
unset omitted_example_output

DISTRIBUTION_INVENTORY="$REPO_ROOT/scripts/validation/workspace_distribution.py"
PROJECT_CONTENT_DIRS=()
mapfile -t PROJECT_CONTENT_DIRS < <(python3 -B "$DISTRIBUTION_INVENTORY" content-dirs)
[[ ${#PROJECT_CONTENT_DIRS[@]} -gt 0 ]] || { echo "Error: release content directory inventory is unavailable." >&2; exit 1; }

ALLOWED_FILES=()
mapfile -t ALLOWED_FILES < <(python3 -B "$DISTRIBUTION_INVENTORY" allowed-files)
[[ ${#ALLOWED_FILES[@]} -gt 0 ]] || { echo "Error: release skeleton inventory is unavailable." >&2; exit 1; }


is_allowed() {
  local rel="$1"
  local allowed
  for allowed in "${ALLOWED_FILES[@]}"; do
    [[ "$rel" == "$allowed" ]] && return 0
  done
  return 1
}

collect_cleanup_targets() {
  local root="$1"
  local dir
  local target
  local rel
  for dir in "${PROJECT_CONTENT_DIRS[@]}"; do
    [[ -d "$root/$dir" ]] || continue
    while IFS= read -r -d '' target; do
      rel="${target#"$root"/}"
      if is_allowed "$rel"; then
        continue
      fi
      printf '%s\0' "$target"
    done < <(find "$root/$dir" -type f -print0)
  done
}

echo "=== Release Template Prep ==="
echo "Source: $REPO_ROOT"
echo "Output: $OUTPUT_DIR"
echo "Dry Run: $DRY_RUN"

if [[ "$DRY_RUN" == "true" ]]; then
  echo ""
  echo "Files that would be omitted from the release-template preview:"
  cleanup_count=0
  while IFS= read -r -d '' target; do
    rel="${target#"$REPO_ROOT"/}"
    echo "  - $rel"
    cleanup_count=$((cleanup_count + 1))
  done < <(collect_cleanup_targets "$REPO_ROOT")
  for example_root in "${OMITTED_EXAMPLE_ROOTS[@]}"; do
    echo "  - $example_root/"
  done
  echo ""
  echo "Dry run complete. $cleanup_count dev-history file(s) would be omitted."
  exit 0
fi

mkdir -p "$PREVIEW_ROOT"
rm -rf "$OUTPUT_DIR"
mkdir -p "$OUTPUT_DIR"

echo "Copying tracked template files from the working tree..."
tar -C "$REPO_ROOT" --null -T "$RELEASE_INVENTORY_FILE" -cf - |
  tar -xf - -C "$OUTPUT_DIR"

# A derived skeleton receives its own runtime model choices during intake.
# Project the copied provider manifests and their native adapters together.
python3 -B "$OUTPUT_DIR/scripts/harness/render-provider-projections.py" --derive-intake

# The development checkout has no canonical changelog. A release projection
# retains the exact committed main-side history and must not synthesize it.
if [[ -n "$CHANGELOG_REF" ]]; then
  if ! git -C "$REPO_ROOT" cat-file -e "${CHANGELOG_REF}^{commit}"; then
    echo "Error: changelog reference is not an available commit." >&2
    exit 1
  fi
  changelog_mode="$(git -C "$REPO_ROOT" ls-tree --format='%(objectmode) %(objecttype)' "$CHANGELOG_REF" -- CHANGELOG.md)"
  if [[ -n "$changelog_mode" && "$changelog_mode" != '100644 blob' ]]; then
    echo "Error: committed main CHANGELOG.md must be a regular nonexecutable file." >&2
    exit 1
  fi
  if [[ "$changelog_mode" == '100644 blob' ]]; then
    git -C "$REPO_ROOT" show "${CHANGELOG_REF}:CHANGELOG.md" > "$OUTPUT_DIR/CHANGELOG.md"
  else
    rm -f -- "$OUTPUT_DIR/CHANGELOG.md"
  fi
fi

# The migration receipt belongs to this repository's development history.
# Only the copied preview loses the one-use declaration.
python3 - "$OUTPUT_DIR/docs/99.templates/registry.json" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
registry = json.loads(path.read_text(encoding="utf-8"))
controls = registry["lifecycle_controls"]
controls.pop("profile_migrations", None)
controls.pop("spec_plan_authority_adoption", None)
path.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
PY

echo "Removing dev-only project-content documents from preview..."
while IFS= read -r -d '' target; do
  rel="${target#"$OUTPUT_DIR"/}"
  echo "  - $rel"
  rm -f "$target"
  printf '%s\0' "$rel" >> "$RELEASE_OMISSIONS_FILE"
done < <(collect_cleanup_targets "$OUTPUT_DIR")

for example_root in "${OMITTED_EXAMPLE_ROOTS[@]}"; do
  [[ -e "$OUTPUT_DIR/$example_root" ]] || continue
  echo "  - $example_root/"
  while IFS= read -r -d '' target; do
    rel="${target#"$OUTPUT_DIR"/}"
    printf '%s\0' "$rel" >> "$RELEASE_OMISSIONS_FILE"
  done < <(find "$OUTPUT_DIR/$example_root" -type f -print0)
  rm -rf "${OUTPUT_DIR:?}/$example_root"
done

for dir in "${PROJECT_CONTENT_DIRS[@]}"; do
  [[ -d "$OUTPUT_DIR/$dir" ]] || continue
  find "$OUTPUT_DIR/$dir" -depth -type d -empty ! -path "$OUTPUT_DIR/$dir" -delete
done

echo "Refreshing release preview README indexes..."
for readme in "${ALLOWED_FILES[@]}"; do
  dir="${readme#docs/}"
  dir="${dir%/README.md}"
  PROJECT_TEMPLATE_ROOT="$OUTPUT_DIR" bash "$OUTPUT_DIR/scripts/docs/update-doc-readme-index.sh" --reset-history "$dir"
done

# A current navigation README can mention a maintenance document intentionally
# omitted from the release skeleton. Project only those now-absent local links;
# links already broken in the source remain visible to cross-link validation.
python3 - "$REPO_ROOT" "$OUTPUT_DIR" "${ALLOWED_FILES[@]}" <<'PY'
from pathlib import Path
import re
import sys

source_root, preview_root = (Path(value).resolve() for value in sys.argv[1:3])
link = re.compile(r"\[([^]]+)\]\(([^)#]+\.md)(?:#[^)]*)?\)")
for relative in sys.argv[3:]:
    if not relative.endswith("README.md"):
        continue
    source, preview = source_root / relative, preview_root / relative
    if not source.is_file() or not preview.is_file():
        continue
    projected = []
    for line in preview.read_text(encoding="utf-8").splitlines(keepends=True):
        removed = []
        for match in link.finditer(line):
            href = match.group(2)
            original = (source.parent / href).resolve()
            target = (preview.parent / href).resolve()
            if (original.is_relative_to(source_root) and target.is_relative_to(preview_root)
                    and original.is_file() and not target.exists()):
                removed.append(match)
        if removed and re.fullmatch(r"\s*(?:-\s*)?" + re.escape(removed[0].group(0)) + r"(?:과|와)?\s*", line):
            continue
        for match in reversed(removed):
            line = line[:match.start()] + match.group(1) + line[match.end():]
        projected.append(line)
    preview.write_text("".join(projected), encoding="utf-8")
PY

python3 -B - "$REPO_ROOT" "$OUTPUT_DIR" "$RELEASE_OMISSIONS_FILE" <<'PY'
import os
from pathlib import Path
import sys

source_root, preview_root, omissions_file = map(Path, sys.argv[1:4])
sys.path.insert(0, str(source_root / "scripts" / "lib"))
from release_secret_baseline import project_release_secret_baseline

try:
    raw = omissions_file.read_bytes()
    if raw and not raw.endswith(b"\0"):
        raise ValueError
    paths = [os.fsdecode(entry) for entry in raw.split(b"\0") if entry]
    omitted = set(paths)
    if len(omitted) != len(paths):
        raise ValueError
    count = project_release_secret_baseline(source_root, preview_root, omitted)
except (OSError, UnicodeError, ValueError):
    print("Error: release preview baseline projection is unsafe.", file=sys.stderr)
    raise SystemExit(1) from None
print(f"Projected {count} omitted nonsecret baseline finding(s) into preview.")
PY

if ! project_template_root_is_base_template "$OUTPUT_DIR"; then
  echo "Error: release preview does not carry a valid template workspace identity." >&2
  exit 1
fi

echo "Running strict distribution validation on preview..."
PROJECT_TEMPLATE_ROOT="$OUTPUT_DIR" python3 "$OUTPUT_DIR/scripts/validation/workspace.py" template-distribution --strict

echo ""
echo "✅ Release-template preview ready: $OUTPUT_DIR"
