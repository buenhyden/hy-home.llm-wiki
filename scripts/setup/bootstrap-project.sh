#!/usr/bin/env bash
# bootstrap-project.sh
# Personalizes the template for a new project and performs initial hygiene.

set -euo pipefail

# The template must be the top level of its own repository: outside Git, or
# inside another repository, every later step would act on the wrong tree.
SCRIPT_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
if ! REPO_ROOT=$(git -C "$SCRIPT_ROOT" rev-parse --show-toplevel 2>/dev/null) ||
  [[ "$(cd "$REPO_ROOT" && pwd -P)" != "$SCRIPT_ROOT" ]]; then
  echo "Error: bootstrap must run at the top level of its own Git repository." >&2
  echo "Create the repository from main with \"Use this template\", or clone with: git clone --single-branch --branch main <url>" >&2
  exit 1
fi
source "$REPO_ROOT/scripts/lib/project-template-identity.sh"
source "$REPO_ROOT/scripts/setup/lib/bootstrap-common.sh"
source "$REPO_ROOT/scripts/setup/lib/bootstrap-documents.sh"
source "$REPO_ROOT/scripts/setup/lib/bootstrap-identity.sh"
source "$REPO_ROOT/scripts/setup/lib/bootstrap-rollback.sh"
DRY_RUN=false
ALLOW_TEMPLATE_GITHUB_PLACEHOLDERS=false
PROJECT_NAME=""
PROJECT_SLUG=""
AUTHOR="Autonomous Agent"
DESCRIPTION="A new project initialized from Project-Template."
GITHUB_OWNER=""
GITHUB_REPO=""
GITHUB_URL=""
SECURITY_EMAIL=""
CODEOWNERS_PREFIX=""
MAINTAINERS_TEAM="maintainers"
ARCHITECTS_TEAM="architects"
PLANNERS_TEAM="planners"
DEVOPS_TEAM="devops"
SECURITY_TEAM="security"
INTAKE_FILE=""
PRODUCT_PURPOSE=""
TARGET_USERS=""
CORE_FEATURES=""
SUCCESS_CRITERIA=""
APP_TYPE=""
LANGUAGE_STACK=""
FRAMEWORK_STACK=""
RUNTIME_STACK=""
PACKAGE_MANAGER=""
DATABASE_STACK=""
DEPLOYMENT_TARGET=""
CI_TARGET=""
DATA_CONSTRAINTS=""
SECURITY_CONSTRAINTS=""
EXTERNAL_SERVICES=""
ENVIRONMENTS=""
OBSERVABILITY=""
SLO_NEEDED=""
RELEASE_MODEL=""

# Parse arguments
while [[ $# -gt 0 ]]; do
  case $1 in
    --dry-run) DRY_RUN=true; shift ;;
    --allow-template-github-placeholders) ALLOW_TEMPLATE_GITHUB_PLACEHOLDERS=true; shift ;;
    --name) PROJECT_NAME="$2"; shift 2 ;;
    --slug) PROJECT_SLUG="$2"; shift 2 ;;
    --author) AUTHOR="$2"; shift 2 ;;
    --desc) DESCRIPTION="$2"; shift 2 ;;
    --github-owner) GITHUB_OWNER="$2"; shift 2 ;;
    --github-repo) GITHUB_REPO="$2"; shift 2 ;;
    --github-url) GITHUB_URL="$2"; shift 2 ;;
    --security-email) SECURITY_EMAIL="$2"; shift 2 ;;
    --codeowners-prefix) CODEOWNERS_PREFIX="$2"; shift 2 ;;
    --maintainers-team) MAINTAINERS_TEAM="$2"; shift 2 ;;
    --architects-team) ARCHITECTS_TEAM="$2"; shift 2 ;;
    --planners-team) PLANNERS_TEAM="$2"; shift 2 ;;
    --devops-team) DEVOPS_TEAM="$2"; shift 2 ;;
    --security-team) SECURITY_TEAM="$2"; shift 2 ;;
    --intake-file) INTAKE_FILE="$2"; shift 2 ;;
    --product-purpose) PRODUCT_PURPOSE="$2"; shift 2 ;;
    --target-users) TARGET_USERS="$2"; shift 2 ;;
    --core-features) CORE_FEATURES="$2"; shift 2 ;;
    --success-criteria) SUCCESS_CRITERIA="$2"; shift 2 ;;
    --app-type) APP_TYPE="$2"; shift 2 ;;
    --language) LANGUAGE_STACK="$2"; shift 2 ;;
    --framework) FRAMEWORK_STACK="$2"; shift 2 ;;
    --runtime) RUNTIME_STACK="$2"; shift 2 ;;
    --package-manager) PACKAGE_MANAGER="$2"; shift 2 ;;
    --database) DATABASE_STACK="$2"; shift 2 ;;
    --deployment-target) DEPLOYMENT_TARGET="$2"; shift 2 ;;
    --ci-target) CI_TARGET="$2"; shift 2 ;;
    --data-constraints) DATA_CONSTRAINTS="$2"; shift 2 ;;
    --security-constraints) SECURITY_CONSTRAINTS="$2"; shift 2 ;;
    --external-services) EXTERNAL_SERVICES="$2"; shift 2 ;;
    --environments) ENVIRONMENTS="$2"; shift 2 ;;
    --observability) OBSERVABILITY="$2"; shift 2 ;;
    --slo-needed) SLO_NEEDED="$2"; shift 2 ;;
    --release-model) RELEASE_MODEL="$2"; shift 2 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

if [[ -z "$PROJECT_NAME" ]]; then
  echo "Error: --name is required."
  exit 1
fi

bootstrap_validate_project_name "$PROJECT_NAME"
validate_intake() {
  if [[ -n "$INTAKE_FILE" ]]; then
    if [[ ! -f "$INTAKE_FILE" ]]; then
      echo "Error: --intake-file does not exist: $INTAKE_FILE"
      exit 1
    fi
    return 0
  fi

  local missing=()
  [[ -n "$PRODUCT_PURPOSE" ]] || missing+=("--product-purpose")
  [[ -n "$TARGET_USERS" ]] || missing+=("--target-users")
  [[ -n "$CORE_FEATURES" ]] || missing+=("--core-features")
  [[ -n "$SUCCESS_CRITERIA" ]] || missing+=("--success-criteria")
  [[ -n "$APP_TYPE" ]] || missing+=("--app-type")
  [[ -n "$LANGUAGE_STACK" ]] || missing+=("--language")
  [[ -n "$FRAMEWORK_STACK" ]] || missing+=("--framework")
  [[ -n "$RUNTIME_STACK" ]] || missing+=("--runtime")
  [[ -n "$PACKAGE_MANAGER" ]] || missing+=("--package-manager")
  [[ -n "$DATABASE_STACK" ]] || missing+=("--database")
  [[ -n "$DEPLOYMENT_TARGET" ]] || missing+=("--deployment-target")
  [[ -n "$CI_TARGET" ]] || missing+=("--ci-target")
  [[ -n "$DATA_CONSTRAINTS" ]] || missing+=("--data-constraints")
  [[ -n "$SECURITY_CONSTRAINTS" ]] || missing+=("--security-constraints")
  [[ -n "$EXTERNAL_SERVICES" ]] || missing+=("--external-services")
  [[ -n "$ENVIRONMENTS" ]] || missing+=("--environments")
  [[ -n "$OBSERVABILITY" ]] || missing+=("--observability")
  [[ -n "$SLO_NEEDED" ]] || missing+=("--slo-needed")
  [[ -n "$RELEASE_MODEL" ]] || missing+=("--release-model")

  if [[ ${#missing[@]} -gt 0 ]]; then
    echo "Error: project initialization intake is required."
    echo "Provide --intake-file <path> or all intake flags:"
    printf '  %s\n' "${missing[@]}"
    exit 1
  fi
}

validate_intake

PROJECT_SLUG=${PROJECT_SLUG:-$(echo "$PROJECT_NAME" | tr '[:upper:]' '[:lower:]' | tr ' ' '-')}
GITHUB_REPO=${GITHUB_REPO:-$PROJECT_SLUG}

if [[ -n "$GITHUB_URL" && -z "$GITHUB_OWNER" ]]; then
  GITHUB_PATH=${GITHUB_URL#git@github.com:}
  GITHUB_PATH=${GITHUB_PATH#https://github.com/}
  GITHUB_PATH=${GITHUB_PATH%.git}
  GITHUB_OWNER=${GITHUB_PATH%%/*}
  if [[ "$GITHUB_PATH" == */* && "$GITHUB_REPO" == "$PROJECT_SLUG" ]]; then
    GITHUB_REPO=${GITHUB_PATH#*/}
  fi
fi

if [[ -n "$GITHUB_OWNER" && -z "$CODEOWNERS_PREFIX" ]]; then
  CODEOWNERS_PREFIX="@$GITHUB_OWNER"
fi

validate_derived_metadata_args() {
  if [[ "$ALLOW_TEMPLATE_GITHUB_PLACEHOLDERS" == "true" ]]; then
    return 0
  fi

  local missing=()
  [[ -n "$GITHUB_OWNER" ]] || missing+=("--github-owner or --github-url")
  [[ -n "$SECURITY_EMAIL" ]] || missing+=("--security-email")

  if [[ ${#missing[@]} -gt 0 ]]; then
    echo "Error: derived bootstrap requires repository metadata for strict activation."
    echo "Provide:"
    printf '  %s\n' "${missing[@]}"
    echo "Use --allow-template-github-placeholders only for template maintenance or offline drafts."
    exit 1
  fi
}

validate_derived_metadata_args
bootstrap_require_release_history

python3 -B "$REPO_ROOT/scripts/validation/runtime.py" harness-contract

if [[ "$DRY_RUN" == "false" ]]; then
  acquire_bootstrap_lock
fi

bootstrap_require_template_workspace
echo "=== Project Bootstrapper ==="
echo "Name: $PROJECT_NAME"
echo "Slug: $PROJECT_SLUG"
echo "Author: $AUTHOR"
echo "Description: $DESCRIPTION"
if [[ -n "$GITHUB_OWNER" ]]; then
  echo "GitHub Repository: $GITHUB_OWNER/$GITHUB_REPO"
else
  echo "GitHub Repository: <unchanged template placeholders>"
fi
if [[ -n "$SECURITY_EMAIL" ]]; then
  echo "Security Email: $SECURITY_EMAIL"
else
  echo "Security Email: <unchanged template placeholder>"
fi
echo "Dry Run: $DRY_RUN"
echo "Allow Template GitHub Placeholders: $ALLOW_TEMPLATE_GITHUB_PLACEHOLDERS"
if [[ -n "$INTAKE_FILE" ]]; then
  echo "Intake File: $INTAKE_FILE"
else
  echo "Intake: explicit bootstrap flags"
fi
echo "============================"

trap bootstrap_transaction_exit EXIT
trap 'exit 130' HUP INT TERM
trap 'exit 141' PIPE

if [[ "$DRY_RUN" == "false" ]]; then
  preflight_bootstrap_mutation_paths
  begin_bootstrap_transaction
else
  echo "  [DRY] .project-template.json: template -> derived ($PROJECT_NAME)"
fi
bootstrap_replace_project_documents

reset_stage_history

write_intake_document

echo "Template stage history reset to README-driven stage folders."

if [[ "$DRY_RUN" == "true" ]]; then
  echo -e "\n✅ Bootstrapping dry run complete."
  echo "NOTE: This was a dry run. No files were modified."
else
  bootstrap_transition_workspace_identity "$PROJECT_NAME"
  echo "Running strict derived-project activation validation..."
  bash "$REPO_ROOT/scripts/ws.sh" validate-derived
  echo -e "\n✅ Bootstrapping complete."
  echo "Next Steps: Replace Requirement Package TODOs and continue through the governed SDLC transitions."
  finish_bootstrap_transaction
fi
