#!/usr/bin/env bash
# Source-only bootstrap-documents responsibilities for bootstrap-project.sh.

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  echo "Error: bootstrap-documents is source-only; run scripts/setup/bootstrap-project.sh." >&2
  exit 2
fi

replace_project_name() {
  local target_file="$1"
  bootstrap_assert_no_symlink_components "$target_file"
  if ! grep -qF "Project-Template" "$target_file"; then
    return 0
  fi
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "  [DRY] $target_file: Project-Template -> $PROJECT_NAME"
  else
    echo "  Processing $target_file"
    replace_file_literal "$target_file" "Project-Template" "$PROJECT_NAME"
  fi
}

initialize_design_file() {
  local design_file="$REPO_ROOT/DESIGN.md"
  bootstrap_assert_no_symlink_components "$design_file"
  if [[ ! -f "$design_file" ]]; then
    return 0
  fi

  if [[ "$DRY_RUN" == "true" ]]; then
    echo "  [DRY] DESIGN.md: initialize frontmatter version/name/description"
    return 0
  fi

  replace_exact_line "$design_file" "version: <string>" "version: \"alpha\""
  replace_exact_line "$design_file" "name: <string>" "name: $(yaml_string_literal "$PROJECT_NAME")"
  replace_exact_line "$design_file" "description: <string>" "description: $(yaml_string_literal "$DESCRIPTION")"
}
codeowner_value() {
  local value="$1"
  if [[ "$value" == @* ]]; then
    printf '%s' "$value"
  else
    printf '%s/%s' "${CODEOWNERS_PREFIX%/}" "$value"
  fi
}

replace_github_metadata() {
  local owner_repo=""
  local maintainers=""
  local architects=""
  local planners=""
  local devops=""
  local security=""

  if [[ -z "$GITHUB_OWNER" && -z "$SECURITY_EMAIL" && -z "$CODEOWNERS_PREFIX" ]]; then
    echo "GitHub metadata placeholders retained by explicit --allow-template-github-placeholders."
    return 0
  fi

  echo "Replacing GitHub metadata placeholders..."
  if [[ -n "$GITHUB_OWNER" ]]; then
    owner_repo="$GITHUB_OWNER/$GITHUB_REPO"
  fi
  if [[ -n "$CODEOWNERS_PREFIX" ]]; then
    maintainers=$(codeowner_value "$MAINTAINERS_TEAM")
    architects=$(codeowner_value "$ARCHITECTS_TEAM")
    planners=$(codeowner_value "$PLANNERS_TEAM")
    devops=$(codeowner_value "$DEVOPS_TEAM")
    security=$(codeowner_value "$SECURITY_TEAM")
  fi

  while IFS= read -r -d '' f; do
    if [[ -n "$owner_repo" ]]; then
      replace_literal "$f" "OWNER/REPO" "$owner_repo"
      replace_literal "$f" "<owner>/<repo>" "$owner_repo"
      replace_literal "$f" "<org>/<repo>" "$owner_repo"
    fi
    if [[ -n "$SECURITY_EMAIL" ]]; then
      replace_literal "$f" "security@example.com" "$SECURITY_EMAIL"
    fi
    if [[ -n "$CODEOWNERS_PREFIX" ]]; then
      replace_literal "$f" "@your-org/maintainers" "$maintainers"
      replace_literal "$f" "@your-org/architects" "$architects"
      replace_literal "$f" "@your-org/planners" "$planners"
      replace_literal "$f" "@your-org/devops" "$devops"
      replace_literal "$f" "@your-org/security" "$security"
      replace_literal "$f" "@your-org/" "${CODEOWNERS_PREFIX%/}/"
      replace_literal "$f" "your-github-username-or-team" "${maintainers#@}"
    fi
  done < <(find "$REPO_ROOT/.github" -type f -print0)
}
bootstrap_replace_project_documents() {
# find -path reads the root as a pattern, so its glob characters are escaped.
local root_pattern
root_pattern=$(printf '%s' "$REPO_ROOT" | sed 's/[][*?\\]/\\&/g')
# Find all relevant files (ignoring .git, node_modules, .venv)
echo "Replacing project identity placeholders..."
while IFS= read -r -d '' f; do
  replace_project_name "$f"
done < <(find "$REPO_ROOT" -type f \
  -not -path "*/.git/*" \
  -not -path "*/node_modules/*" \
  -not -path "*/.next/*" \
  -not -path "*/dist/*" \
  -not -path "*/build/*" \
  -not -path "*/.venv/*" \
  -not -path "*/_workspace/*" \
  -not -path "*/graphify-out/*" \
  -not -path "*/.agent-work/*" \
  -not -path "*/.claude/*" \
  -not -path "$root_pattern/.agents/*" \
  -not -path "$root_pattern/scripts/*" \
  -not -path "*/docs/99.templates/*" \
  -not -path "*/bootstrap-project.sh" \
  -not -path "$root_pattern/.project-template.json" \
  \( -name "*.md" -o -name "*.json" -o -name "*.yaml" -o -name "*.yml" -o -name "*.toml" -o -name "*.py" -o -name "*.dart" -o -name "Dockerfile" \) \
  -print0)

initialize_design_file
replace_github_metadata
}

reset_stage_history() {
  echo "Resetting template stage history for derived project..."
  local skeleton_readmes
  skeleton_readmes=$(bootstrap_distribution_inventory allowed-files) || return
  local stage_dirs
  stage_dirs=$(bootstrap_distribution_inventory content-dirs) || return

  local content_dir
  while IFS= read -r content_dir; do
    local stage="${content_dir#docs/}"
    local stage_dir="$REPO_ROOT/docs/$stage"
    bootstrap_assert_no_symlink_components "$stage_dir"
    [[ -d "$stage_dir" ]] || continue

    if [[ "$DRY_RUN" == "true" ]]; then
      echo "  [DRY] Reset docs/$stage to README-only stage state"
      continue
    fi

    while IFS= read -r -d '' file_path; do
      rel_path="${file_path#"$REPO_ROOT"/}"
      if [[ "$rel_path" == "docs/$stage/README.md" || $'\n'"$skeleton_readmes"$'\n' == *$'\n'"$rel_path"$'\n'* ]]; then
        continue
      fi
      bootstrap_assert_no_symlink_components "$file_path"
      rm -f "$file_path"
    done < <(find "$stage_dir" -type f -print0)

    find "$stage_dir" -depth -type d -empty ! -path "$stage_dir" -delete
    # Refresh all retained guides together after history removal.
  done <<< "$stage_dirs"
  if [[ "$DRY_RUN" != "true" ]]; then
    while IFS= read -r readme; do
      local guide_stage="${readme#docs/}"
      run_readme_updater "${guide_stage%/README.md}" --reset-history
    done <<< "$skeleton_readmes"
  fi
}

write_intake_document() {
  local intake_doc registry_path
  intake_doc="$REPO_ROOT/docs/01.requirements/0001-project-intake.md"
  registry_path="$REPO_ROOT/docs/99.templates/registry.json"
  bootstrap_assert_no_symlink_components "$intake_doc"

  if [[ "$DRY_RUN" == "true" ]]; then
    echo "  [DRY] Create docs/01.requirements/0001-project-intake.md from the registered sdlc:requirement profile"
    echo "  [DRY] docs/99.templates/registry.json: issued high-water -> REQ 1"
    return 0
  fi

  [[ -f "$registry_path" ]] || {
    echo "ERROR: document registry is missing: $registry_path" >&2
    return 1
  }
  python3 - \
    "$REPO_ROOT" "$registry_path" \
    "docs/01.requirements/0001-project-intake.md" "$PROJECT_NAME" \
    "$DESCRIPTION" "$PRODUCT_PURPOSE" "$TARGET_USERS" "$CORE_FEATURES" \
    "$SUCCESS_CRITERIA" "$DATA_CONSTRAINTS" "$SECURITY_CONSTRAINTS" \
    "$EXTERNAL_SERVICES" "$ENVIRONMENTS" "$OBSERVABILITY" "$SLO_NEEDED" \
    "$APP_TYPE" "$LANGUAGE_STACK" "$FRAMEWORK_STACK" "$RUNTIME_STACK" \
    "$PACKAGE_MANAGER" "$DATABASE_STACK" "$DEPLOYMENT_TARGET" "$CI_TARGET" \
    "$RELEASE_MODEL" "$INTAKE_FILE" <<'PY' | bootstrap_write_stream "$intake_doc"
from __future__ import annotations

import datetime as dt
import fnmatch
import json
import re
import sys
from pathlib import Path

(
    root_text,
    registry_text,
    target_text,
    project_name,
    description,
    purpose,
    target_users,
    core_features,
    success_criteria,
    data_constraints,
    security_constraints,
    external_services,
    environments,
    observability,
    slo_needed,
    app_type,
    language_stack,
    framework_stack,
    runtime_stack,
    package_manager,
    database_stack,
    deployment_target,
    ci_target,
    release_model,
    intake_file,
) = sys.argv[1:]

root = Path(root_text)
registry_path = Path(registry_text)
relative_target = target_text


def fail(message: str) -> "None":
    raise SystemExit(f"ERROR: {message}")


def cell(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).replace("|", "\\|") or "Unresolved"


registry_data = json.loads(registry_path.read_text(encoding="utf-8"))
matches = [item for item in registry_data.get("profiles", []) if item.get("id") == "sdlc:requirement"]
if len(matches) != 1:
    fail("registry must contain exactly one sdlc:requirement profile")
profile = matches[0]
if not any(fnmatch.fnmatchcase(relative_target, pattern) for pattern in profile["targets"]):
    fail("bootstrap Requirement Package seed path does not match the registered target")
template = root / profile["template"]
if not template.is_file():
    fail(f"registered Requirement Package form is missing: {profile['template']}")

intake_note = "No separate intake file was supplied."
if intake_file:
    source = Path(intake_file)
    try:
        source_text = source.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        fail(f"cannot read intake source: {error}")
    intake_note = "Source intake:\n\n> " + source_text.strip().replace("\n", "\n> ")

content_by_section = {
    "Overview": (
        f"This draft Requirement Package records the reviewed initialization inputs for "
        f"{project_name}. It authorizes no downstream decision until review.\n\n"
        f"Product purpose: {cell(purpose)}\n\n{intake_note}"
    ),
    "Problem and Goals": (
        f"Problem: {cell(description)}\n\n"
        "| Kind | Statement |\n| --- | --- |\n"
        f"| Goal | {cell(success_criteria)} |\n"
        f"| Intended capability | {cell(core_features)} |"
    ),
    "Stakeholders / Personas / Use Cases": (
        "| Stakeholder or persona | Need | Primary use case | Decision boundary |\n"
        "| --- | --- | --- | --- |\n"
        f"| Target users | {cell(target_users)} | Use the scoped capabilities | Product Manager review |\n"
        "| Project owner | Confirm scope, stack, security, and downstream transitions | Govern delivery from reviewed requirements | Human approval |"
    ),
    "Scope and Non-goals": (
        "| Kind | Statement |\n| --- | --- |\n"
        f"| In scope | {cell(core_features)} |\n"
        "| Non-goal | Treating bootstrap inputs as approved architecture, implementation, rollout, or operations decisions. |"
    ),
    "Functional Requirements": (
        "| ID | Requirement | Priority | Evidence |\n| --- | --- | --- | --- |\n"
        "| REQ-0001-FR-0001 | Preserve reviewed intake before downstream authoring. | Must | Bootstrap inputs |\n"
        f"| REQ-0001-FR-0002 | Deliver the scoped capabilities: {cell(core_features)} | Must | Product review |\n"
        "| REQ-0001-FR-0003 | Use registered profiles for every downstream governed record. | Must | Document registry |"
    ),
    "Non-functional Requirements": (
        "| ID | Quality constraint | Observable threshold | Verification |\n| --- | --- | --- | --- |\n"
        f"| REQ-0001-NFR-0001 | Security | {cell(security_constraints)} | Security review |\n"
        f"| REQ-0001-NFR-0002 | Data | {cell(data_constraints)} | Data review |\n"
        f"| REQ-0001-NFR-0003 | Operations | environments={cell(environments)}; observability={cell(observability)}; SLO needed={cell(slo_needed)} | Derived validation |"
    ),
    "Interface Requirements": (
        "This package declares no interface requirement yet. Add one as "
        "`REQ-0001-IF-0001`, stating behaviour and constraints only; concrete "
        "OpenAPI, GraphQL, or Proto artifacts belong to the implementing Spec "
        "Package."
    ),
    "Constraints and Assumptions": (
        "| Area | Constraint or assumption | Review owner |\n| --- | --- | --- |\n"
        f"| Stack | app={cell(app_type)}, language={cell(language_stack)}, framework={cell(framework_stack)}, runtime={cell(runtime_stack)}, package manager={cell(package_manager)}, database={cell(database_stack)} | System Architect |\n"
        f"| Integration | external services={cell(external_services)} | System Architect |\n"
        f"| Delivery | deployment={cell(deployment_target)}, CI={cell(ci_target)}, release={cell(release_model)} | Delivery Lead |\n"
        "| Assumption | All bootstrap inputs remain draft until the owning review approves them. | Product Manager |"
    ),
    "Acceptance Criteria": (
        "| ID | Given | When | Then | Requirement |\n| --- | --- | --- | --- | --- |\n"
        "| AC-001 | Reviewed initialization inputs | Bootstrap completes | This draft Requirement Package exists at the registered Stage 01 path | REQ-0001-FR-0001 |\n"
        "| AC-002 | A downstream record is needed | Its governed transition is reached | The matching registered profile and trace links are used | REQ-0001-FR-0003 |"
    ),
    "Traceability": (
        "| Requirement | Covered by | Success measure |\n| --- | --- | --- |\n"
        "| `REQ-0001-FR-0001` | Acceptance criterion `AC-001` | Reviewed intake is preserved |\n"
        "| `REQ-0001-FR-0003` | Acceptance criterion `AC-002` | Derived validation passes with registered profiles |\n"
        f"| Product outcome | Product review | {cell(success_criteria)} |"
    ),
    "Related Documents": (
        "- [Requirements Guide](README.md)\n"
        "- [Project Initialization Intake Policy](../../.agents/governance/project-initialization-intake.md)\n"
        "- [Template Document Lifecycle](../../.agents/governance/template-document-lifecycle.md)\n"
        "- [Requirement Package Form](../99.templates/templates/requirements/requirement-package.template.md)"
    ),
}

sections = profile["required_sections"]
if set(sections) != set(content_by_section):
    fail("registered Requirement Package sections are unsupported by bootstrap")
metadata_values = {
    "title": '"Project Initialization Intake"',
    "version": '"1.0.0"',
    "owner": '"Product Manager"',
    "layer": '"requirements"',
    "status": '"draft"',
    "updated": f'"{dt.date.today().isoformat()}"',
    "type": f'"{profile["type"]}/{profile["profile"]}"',
    "artifact_id": '"REQ-0001"',
}
if set(profile["required_keys"]) != set(metadata_values):
    fail("registered Requirement Package metadata keys are unsupported by bootstrap")

output = ["---"]
output.extend(f"{key}: {metadata_values[key]}" for key in profile["required_keys"])
output.extend(["---", "", "# Project Initialization Intake", ""])
for section in sections:
    output.extend([f"## {section}", "", content_by_section[section], ""])
pending = "\n".join(output).rstrip() + "\n"
actual_sections = re.findall(r"^##\s+(.+?)\s*$", pending, re.MULTILINE)
if actual_sections != sections:
    fail("generated Requirement Package sections drifted from the registered profile")
if "<!--" in pending or re.search(r"<[^>\n]+>", pending):
    fail("generated Requirement Package contains unresolved form prompts")
sys.stdout.write(pending)
PY

  # The intake is the project's first issued owner; numbering starts with it.
  python3 - "$registry_path" <<'PY' | bootstrap_write_stream "$registry_path"
import json
import sys
from pathlib import Path

registry = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
registry["lifecycle_controls"].pop("profile_migrations", None)
registry["lifecycle_controls"].pop("spec_plan_authority_adoption", None)
registry["identity_controls"]["issued_high_water"] = {"REQ": 1}
sys.stdout.write(json.dumps(registry, indent=2, ensure_ascii=False) + "\n")
PY

  run_readme_updater "01.requirements" --include-untracked
}
