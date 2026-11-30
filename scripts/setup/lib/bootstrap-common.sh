#!/usr/bin/env bash
# Source-only bootstrap-common responsibilities for bootstrap-project.sh.

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  echo "Error: bootstrap-common is source-only; run scripts/setup/bootstrap-project.sh." >&2
  exit 2
fi

bootstrap_assert_no_symlink_components() {
  local target="$1"
  local relative
  local current="$REPO_ROOT"
  local component
  local components=()

  case "$target" in
    "$REPO_ROOT")
      relative=""
      ;;
    "$REPO_ROOT"/*)
      relative="${target#"$REPO_ROOT"/}"
      ;;
    *)
      echo "Error: bootstrap mutation target escapes the repository: $target" >&2
      return 1
      ;;
  esac

  if [[ -L "$current" ]]; then
    echo "Error: bootstrap mutation target has a symlink component: $current" >&2
    return 1
  fi
  IFS='/' read -r -a components <<< "$relative"
  for component in "${components[@]}"; do
    [[ -n "$component" ]] || continue
    current="$current/$component"
    if [[ -L "$current" ]]; then
      echo "Error: bootstrap mutation target has a symlink component: $current" >&2
      return 1
    fi
    if [[ ! -e "$current" ]]; then
      break
    fi
  done
}

preflight_bootstrap_mutation_paths() {
  local target
  local stage
  local stage_dir
  local targets=(
    "$REPO_ROOT/.project-template.json"
    "$REPO_ROOT/DESIGN.md"
    "$REPO_ROOT/docs/01.requirements/0001-project-intake.md"
    "$REPO_ROOT/docs/99.templates/registry.json"
  )

  local content_dirs
  content_dirs=$(bootstrap_distribution_inventory content-dirs) || return
  while IFS= read -r stage; do
    stage_dir="$REPO_ROOT/$stage"
    targets+=("$stage_dir" "$stage_dir/README.md")
  done <<< "$content_dirs"
  for target in "${targets[@]}"; do
    bootstrap_assert_no_symlink_components "$target" || return
  done
}

# Print the release skeleton READMEs or the stage directories a reset clears.
bootstrap_distribution_inventory() {
  python3 -B "$REPO_ROOT/scripts/validation/workspace_distribution.py" "$1"
}

run_readme_updater() {
  local stage="$1"
  local updater="$REPO_ROOT/scripts/docs/update-doc-readme-index.sh"
  preflight_bootstrap_mutation_paths
  bootstrap_assert_no_symlink_components "$updater"
  bash "$updater" "${@:2}" "$stage"
  preflight_bootstrap_mutation_paths
}

bootstrap_publish() {
  local operation="$1"
  local target_file="$2"
  shift 2
  bootstrap_assert_no_symlink_components "$target_file"
  python3 -c '
import os
from pathlib import Path
import secrets
import stat
import sys

root = Path(os.path.abspath(sys.argv[1]))
target = Path(os.path.abspath(sys.argv[2]))
operation = sys.argv[3]
transform_arguments = sys.argv[4:]


def fail(message: str) -> "None":
    raise RuntimeError(f"bootstrap safe filesystem error: {message}")


required_flags = (
    "O_CLOEXEC",
    "O_CREAT",
    "O_DIRECTORY",
    "O_EXCL",
    "O_NOFOLLOW",
    "O_NONBLOCK",
    "O_RDONLY",
    "O_WRONLY",
)
missing_flags = [name for name in required_flags if not hasattr(os, name)]
if missing_flags:
    fail(
        "required safe filesystem flags are unavailable: "
        + ", ".join(missing_flags)
    )

dir_fd_support = getattr(os, "supports_dir_fd", None)
follow_symlink_support = getattr(os, "supports_follow_symlinks", None)
dir_fd_operations = (os.open, os.rename, os.stat, os.unlink)
if dir_fd_support is None or any(
    operation not in dir_fd_support for operation in dir_fd_operations
):
    fail("required descriptor-relative filesystem operations are unavailable")
if follow_symlink_support is None or os.stat not in follow_symlink_support:
    fail("required no-follow descriptor-relative stat is unavailable")

if operation == "stream":
    if transform_arguments:
        fail("stream publication does not accept transform arguments")
elif operation in {"literal", "exact-line"}:
    if len(transform_arguments) != 2:
        fail(f"{operation} publication requires pattern and replacement")
else:
    fail(f"unsupported publication operation: {operation}")

try:
    relative = target.relative_to(root)
except ValueError:
    fail(f"write target escapes the repository: {target}")
parts = relative.parts
if not parts or any(component in {"", ".", ".."} for component in parts):
    fail(f"write target is not a canonical repository-relative file: {target}")

directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
read_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
temporary_flags = (
    os.O_WRONLY
    | os.O_CREAT
    | os.O_EXCL
    | os.O_NOFOLLOW
    | os.O_CLOEXEC
)
directory_descriptors: list[int] = []
temporary_descriptor: int | None = None
temporary_name: str | None = None


def read_all(descriptor: int) -> bytes:
    chunks: list[bytes] = []
    while True:
        chunk = os.read(descriptor, 1024 * 1024)
        if not chunk:
            return b"".join(chunks)
        chunks.append(chunk)


def replace_literal(content: bytes, pattern: str, replacement: str) -> bytes:
    text = content.decode("utf-8")
    return text.replace(pattern, replacement).encode("utf-8")


def replace_line(content: bytes, pattern: str, replacement: str) -> bytes:
    lines = content.decode("utf-8").splitlines(keepends=True)
    for index, line in enumerate(lines):
        newline = ""
        body = line
        if line.endswith("\r\n"):
            body = line[:-2]
            newline = "\r\n"
        elif line.endswith("\n"):
            body = line[:-1]
            newline = "\n"
        if body == pattern:
            lines[index] = f"{replacement}{newline}"
    return "".join(lines).encode("utf-8")


try:
    root_descriptor = os.open(root, directory_flags)
    directory_descriptors.append(root_descriptor)
    parent_descriptor = root_descriptor
    for component in parts[:-1]:
        parent_descriptor = os.open(
            component,
            directory_flags,
            dir_fd=parent_descriptor,
        )
        directory_descriptors.append(parent_descriptor)

    final_name = parts[-1]
    source_identity: tuple[int, int] | None = None
    publication_mode: int | None = None
    if operation == "stream":
        content = sys.stdin.buffer.read()
        try:
            final_status = os.stat(
                final_name,
                dir_fd=parent_descriptor,
                follow_symlinks=False,
            )
        except FileNotFoundError:
            final_status = None
        if final_status is not None and (
            not stat.S_ISREG(final_status.st_mode) or final_status.st_nlink != 1
        ):
            fail(
                "write target must be absent or a single-link regular file: "
                f"{relative}"
            )
        if final_status is not None:
            publication_mode = stat.S_IMODE(final_status.st_mode)
    else:
        source_descriptor = os.open(
            final_name,
            read_flags,
            dir_fd=parent_descriptor,
        )
        try:
            source_status = os.fstat(source_descriptor)
            if (
                not stat.S_ISREG(source_status.st_mode)
                or source_status.st_nlink != 1
            ):
                fail(
                    "transform target must be a single-link regular file: "
                    f"{relative}"
                )
            original = read_all(source_descriptor)
            source_identity = (source_status.st_dev, source_status.st_ino)
            publication_mode = stat.S_IMODE(source_status.st_mode)
        finally:
            os.close(source_descriptor)
        pattern, replacement = transform_arguments
        if operation == "literal":
            content = replace_literal(original, pattern, replacement)
        else:
            content = replace_line(original, pattern, replacement)
        if content == original:
            content = None

    if content is not None:
        for _ in range(128):
            candidate = f".{final_name}.bootstrap-{secrets.token_hex(16)}.tmp"
            try:
                temporary_descriptor = os.open(
                    candidate,
                    temporary_flags,
                    publication_mode if publication_mode is not None else 0o644,
                    dir_fd=parent_descriptor,
                )
            except FileExistsError:
                continue
            temporary_name = candidate
            break
        if temporary_descriptor is None or temporary_name is None:
            fail(f"cannot allocate an exclusive temporary file for: {relative}")
        temporary_status = os.fstat(temporary_descriptor)
        if (
            not stat.S_ISREG(temporary_status.st_mode)
            or temporary_status.st_nlink != 1
        ):
            fail(f"exclusive temporary target is not a regular file: {relative}")
        if publication_mode is not None:
            os.fchmod(temporary_descriptor, publication_mode)

        offset = 0
        while offset < len(content):
            written = os.write(temporary_descriptor, content[offset:])
            if written <= 0:
                fail(f"cannot write publication bytes for: {relative}")
            offset += written
        os.fsync(temporary_descriptor)
        os.close(temporary_descriptor)
        temporary_descriptor = None

        try:
            final_status = os.stat(
                final_name,
                dir_fd=parent_descriptor,
                follow_symlinks=False,
            )
        except FileNotFoundError:
            final_status = None
        if final_status is not None and (
            not stat.S_ISREG(final_status.st_mode) or final_status.st_nlink != 1
        ):
            fail(f"write target changed to an unsafe file: {relative}")
        if source_identity is not None:
            if final_status is None or (
                final_status.st_dev,
                final_status.st_ino,
            ) != source_identity:
                fail(f"transform target changed before publication: {relative}")

        os.rename(
            temporary_name,
            final_name,
            src_dir_fd=parent_descriptor,
            dst_dir_fd=parent_descriptor,
        )
        temporary_name = None
        os.fsync(parent_descriptor)
finally:
    active_error = sys.exc_info()[1]
    cleanup_errors: list[OSError] = []
    if temporary_descriptor is not None:
        try:
            os.close(temporary_descriptor)
        except OSError as cleanup_error:
            cleanup_errors.append(cleanup_error)
    if temporary_name is not None and directory_descriptors:
        try:
            os.unlink(temporary_name, dir_fd=directory_descriptors[-1])
        except FileNotFoundError:
            pass
        except OSError as cleanup_error:
            cleanup_errors.append(cleanup_error)
    for descriptor in reversed(directory_descriptors):
        try:
            os.close(descriptor)
        except OSError as cleanup_error:
            cleanup_errors.append(cleanup_error)
    if cleanup_errors:
        details = "; ".join(str(error) for error in cleanup_errors)
        if active_error is None:
            fail(f"filesystem cleanup failed: {details}")
        active_error.add_note(f"filesystem cleanup failed: {details}")
' "$REPO_ROOT" "$target_file" "$operation" "$@"
}

bootstrap_write_stream() {
  local target_file="$1"
  bootstrap_publish "stream" "$target_file"
}
replace_file_literal() {
  local target_file="$1"
  local pattern="$2"
  local replacement="$3"

  bootstrap_publish "literal" "$target_file" "$pattern" "$replacement"
}

replace_exact_line() {
  local target_file="$1"
  local pattern="$2"
  local replacement="$3"

  bootstrap_publish "exact-line" "$target_file" "$pattern" "$replacement"
}

yaml_string_literal() {
  local value="$1"

  python3 - "$value" <<'PY'
import json
import sys

print(json.dumps(sys.argv[1]))
PY
}
replace_literal() {
  local target_file="$1"
  local pattern="$2"
  local replacement="$3"
  bootstrap_assert_no_symlink_components "$target_file"
  if ! grep -qF "$pattern" "$target_file"; then
    return 0
  fi
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "  [DRY] $target_file: $pattern -> $replacement"
  else
    replace_file_literal "$target_file" "$pattern" "$replacement"
  fi
}
