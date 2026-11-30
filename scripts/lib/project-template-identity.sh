#!/usr/bin/env bash
# Shared manifest-backed helpers for distinguishing the reusable base template
# from a derived project without relying on the checkout directory name.

project_template_workspace_mode() {
  local root="${1:?repository root is required}"
  python3 "$root/scripts/setup/project-template-identity.py" mode "$root"
}

project_template_root_is_base_template() {
  local root="${1:?repository root is required}"
  local mode

  mode="$(project_template_workspace_mode "$root")" || return
  [[ "$mode" == "template" ]]
}
