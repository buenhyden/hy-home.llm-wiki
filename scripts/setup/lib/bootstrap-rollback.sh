#!/usr/bin/env bash
# Source-only bootstrap-rollback responsibilities for bootstrap-project.sh.

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  echo "Error: bootstrap-rollback is source-only; run scripts/setup/bootstrap-project.sh." >&2
  exit 2
fi

BOOTSTRAP_TRANSACTION_STATE="inactive"
BOOTSTRAP_TRANSACTION_DIR=""
BOOTSTRAP_TRANSACTION_ARCHIVE=""
BOOTSTRAP_TRANSACTION_MEMBERS=()

BOOTSTRAP_LOCK_FD=""
acquire_bootstrap_lock() {
  local lock_path
  lock_path=$(git rev-parse --git-path project-template-bootstrap.lock)
  exec {BOOTSTRAP_LOCK_FD}>"$lock_path"
  flock -x "$BOOTSTRAP_LOCK_FD"
}

bootstrap_transaction_excludes() {
  case "$1" in
    .git | _workspace | .agent-work | node_modules | .next | dist | build | .venv | graphify-out | .claude)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

begin_bootstrap_transaction() {
  BOOTSTRAP_TRANSACTION_DIR=$(mktemp -d "${TMPDIR:-/tmp}/project-template-bootstrap.XXXXXX")
  BOOTSTRAP_TRANSACTION_ARCHIVE="$BOOTSTRAP_TRANSACTION_DIR/repository.tar"
  local entry
  local name
  while IFS= read -r -d '' entry; do
    name="${entry##*/}"
    if ! bootstrap_transaction_excludes "$name"; then
      BOOTSTRAP_TRANSACTION_MEMBERS+=("$name")
    fi
  done < <(find "$REPO_ROOT" -mindepth 1 -maxdepth 1 -print0)

  if [[ ${#BOOTSTRAP_TRANSACTION_MEMBERS[@]} -eq 0 ]]; then
    echo "Error: cannot start bootstrap transaction for an empty repository." >&2
    return 1
  fi
  tar -C "$REPO_ROOT" -cf "$BOOTSTRAP_TRANSACTION_ARCHIVE" -- "${BOOTSTRAP_TRANSACTION_MEMBERS[@]}"
  BOOTSTRAP_TRANSACTION_STATE="active"
}

rollback_bootstrap_transaction() {
  echo "Bootstrap failed; restoring the pre-bootstrap repository state." >&2
  local rollback_status=0
  local cleanup_list="$BOOTSTRAP_TRANSACTION_DIR/rollback-entries"
  local entry
  local name
  if ! find "$REPO_ROOT" -mindepth 1 -maxdepth 1 -print0 > "$cleanup_list"; then
    rollback_status=1
  fi
  if [[ -f "$cleanup_list" ]]; then
    while IFS= read -r -d '' entry; do
      name="${entry##*/}"
      if ! bootstrap_transaction_excludes "$name" && ! rm -rf -- "$entry"; then
        rollback_status=1
      fi
    done < "$cleanup_list"
  fi
  if ! tar -C "$REPO_ROOT" -xf "$BOOTSTRAP_TRANSACTION_ARCHIVE" \
    2> "$BOOTSTRAP_TRANSACTION_DIR/rollback-stderr.log"; then
    rollback_status=1
  fi
  return "$rollback_status"
}

finish_bootstrap_transaction() {
  trap '' PIPE
  BOOTSTRAP_TRANSACTION_STATE="committed"
  if [[ -n "$BOOTSTRAP_TRANSACTION_DIR" ]]; then
    if rm -rf -- "$BOOTSTRAP_TRANSACTION_DIR"; then
      BOOTSTRAP_TRANSACTION_DIR=""
      BOOTSTRAP_TRANSACTION_STATE="inactive"
    else
      if ! printf 'Warning: bootstrap committed; transaction residue retained: %s\n' \
        "$BOOTSTRAP_TRANSACTION_DIR" >&2; then
        :
      fi
      BOOTSTRAP_TRANSACTION_DIR=""
    fi
  fi
  return 0
}

bootstrap_transaction_exit() {
  local status=$?
  local rollback_status=0
  trap - EXIT
  trap '' HUP INT TERM PIPE
  set +e
  if [[ "$BOOTSTRAP_TRANSACTION_STATE" == "active" ]]; then
    if ! rollback_bootstrap_transaction; then
      rollback_status=1
    fi
  fi
  if [[ -n "$BOOTSTRAP_TRANSACTION_DIR" && $rollback_status -eq 0 ]]; then
    if ! rm -rf -- "$BOOTSTRAP_TRANSACTION_DIR"; then
      if [[ "$BOOTSTRAP_TRANSACTION_STATE" == "committed" ]]; then
        echo "Warning: bootstrap committed; transaction residue retained: $BOOTSTRAP_TRANSACTION_DIR" >&2
      else
        rollback_status=1
      fi
    fi
  fi
  if [[ $rollback_status -ne 0 ]]; then
    if [[ -f "$BOOTSTRAP_TRANSACTION_ARCHIVE" ]]; then
      echo "Recovery archive retained: $BOOTSTRAP_TRANSACTION_ARCHIVE" >&2
    else
      echo "Recovery archive unavailable at: $BOOTSTRAP_TRANSACTION_ARCHIVE" >&2
    fi
    echo "Error: bootstrap rollback failed." >&2
    exit 70
  fi
  exit "$status"
}
