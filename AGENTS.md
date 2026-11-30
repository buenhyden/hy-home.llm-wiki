# AGENTS.md

> Common agent entrypoint for every provider.

`Project-Template` is a language-agnostic, AI-native template for governed autonomous SDLC work.

## Start Here

- Load [bootstrap](.agents/governance/bootstrap.md), check [approval boundaries](.agents/governance/approval-boundaries.md), and select a [canonical role](.agents/roles/README.md).
- Work only inside the owning Spec Task's scope. That Task alone records status, blockers, approvals and evidence; memory, chat and summaries never replace it.
- Resolve document identity and forms through the Stage 99 registry (`docs/99.templates/registry.json`).
- Select an applicable procedure from the [common Skill catalog](.agents/skills/README.md) and read its linked `SKILL.md` before using it.
- A state-changing action outside the approved scope stops for user approval; a passing check never authorizes it.
- Follow [postflight](.agents/governance/postflight.md) for final-input verification and handoff evidence.
- Provider differences, including native delegation syntax, live in the [Claude surface](.claude/README.md) and the [Codex surface](.codex/README.md).
