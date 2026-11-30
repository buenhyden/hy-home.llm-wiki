#!/usr/bin/env bash
# Source-only bootstrap-identity responsibilities for bootstrap-project.sh.

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  echo "Error: bootstrap-identity is source-only; run scripts/setup/bootstrap-project.sh." >&2
  exit 2
fi

bootstrap_validate_project_name() {
  local project_name="${1:?project name is required}"
  if ! python3 "$REPO_ROOT/scripts/setup/project-template-identity.py" \
    validate-name -- "$project_name"; then
    echo "Error: --name is invalid." >&2
    return 1
  fi
}

bootstrap_require_template_workspace() {
  local workspace_mode
  if ! workspace_mode="$(project_template_workspace_mode "$REPO_ROOT")"; then
    echo "Error: workspace identity manifest is missing or invalid." >&2
    return 1
  fi
  if [[ "$workspace_mode" != "template" ]]; then
    echo "Error: bootstrap requires workspace_mode 'template'; found '$workspace_mode'." >&2
    return 1
  fi
}

# A project derives only from main: history from any ref that retained Archive
# records is the maintenance surface, whose checks a new project cannot pass.
bootstrap_require_release_history() {
  local retained
  if [[ "$(git -C "$REPO_ROOT" rev-parse --is-shallow-repository)" != "false" ]]; then
    echo "Error: this clone is shallow, and issuing identities needs its complete history; run: git fetch --unshallow" >&2
    return 1
  fi
  if ! retained="$(git -C "$REPO_ROOT" log --all --diff-merges=first-parent \
    --diff-filter=A --no-renames --name-only --format= \
    -- docs/98.archive ':(exclude)docs/98.archive/README.md')"; then
    echo "Error: cannot read the repository history." >&2
    return 1
  fi
  if [[ -n "$retained" ]]; then
    echo "Error: this history carries the template maintenance surface; derive a project only from main." >&2
    echo "Create the repository from main with \"Use this template\", or clone with: git clone --single-branch --branch main <url>" >&2
    return 1
  fi
}

bootstrap_transition_workspace_identity() {
  local project_name="${1:?project name is required}"
  python3 "$REPO_ROOT/scripts/setup/project-template-identity.py" \
    transition "$REPO_ROOT" \
    --expected-mode template \
    --new-mode derived \
    --project-name="$project_name"
}
