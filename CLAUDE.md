# CLAUDE.md

> Thin Claude runtime shim.

## Runtime Route

@AGENTS.md
@.agents/governance/bootstrap.md
@.agents/governance/approval-boundaries.md

Read [bootstrap](.agents/governance/bootstrap.md) and
[approval boundaries](.agents/governance/approval-boundaries.md), select a
[canonical role](.agents/roles/README.md), and read an applicable
[common Skill](.agents/skills/README.md). Resolve forms through the
Stage 99 Registry (`docs/99.templates/registry.json`).
Use the [Claude native surface](.claude/README.md) for provider differences.

`.agents/` remains the common policy authority. Claude settings and hooks are
provider-local. Follow [postflight](.agents/governance/postflight.md) for
final-input verification and handoff evidence.
