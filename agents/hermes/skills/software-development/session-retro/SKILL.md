---
name: session-retro
description: "Run a coding session retrospective to improve agent setup."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, retro) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [retrospective, continuous-improvement, agents-md, linters, skills, coding-standards]
    related_skills: [writing-for-agents, hermes-agent-skill-authoring, requesting-code-review]
---

# Session Retrospective

Conducts a post-session retrospective to improve Hermes Agent's **environment** (navigation pointers, deterministic checks, `CODING_STANDARDS.md`, `AGENTS.md`, and Hermes skills) so future runs are faster and don't repeat mistakes.

## When to Use

- After a complex build, a debugging session (`systematic-debugging`), or a session that hit friction
- User says `/retro`, "run a retro", or "what should we improve in our setup after that session?"

## Procedure

1. **Load writing discipline & session evidence:**
   - Load `skill_view(name="writing-for-agents")`.
   - Inspect the current conversation or search recent transcripts via `session_search` (if reviewing a prior session) plus `AGENTS.md`, `CODING_STANDARDS.md`, and `package.json` / `flake.nix` / CI checks. Done when session friction points and current repo guardrails are mapped.
2. **Audit across the 7 Environment Categories:**
   - **Navigation:** Did the agent burn turns hunting for files or hidden dependencies? Propose a one-line context pointer in `AGENTS.md`.
   - **Automated Checks (Deterministic First):** Did the agent make a mechanical mistake (imports, types, formatting, banned API, module boundary)? Check existing lint/test scripts first; if missing or unwired, propose a deterministic linter rule, pre-commit check, or CI step.
   - **Coding Standards (`CODING_STANDARDS.md`):** Reserve `CODING_STANDARDS.md` strictly for **judgment calls** (cross-file consistency, naming taste) enforced during `requesting-code-review` (where context pressure is low), never for mechanical rules a linter can check.
   - **`AGENTS.md` Hygiene:** Are review-only rules or stale file-tree caches bloating `AGENTS.md`? Propose moving them to `CODING_STANDARDS.md` or `references/*.md`.
   - **Tool Economy:** Did the agent make expensive or sequential tool calls where parallel calls, `search_files`, `mcp__agy_control__*`, or a helper script would save tokens/time?
   - **No-Op Pruning:** Identify sentences in `AGENTS.md` or skills that do not change model behavior relative to default and mark them for deletion.
   - **Hermes Skill Updates (`skill_manage`):** Did a Hermes skill miss a pitfall, command, or NixOS quirk discovered in this session?
   Done when findings are ranked most-severe-first.
3. **Present ranked candidates & apply approved fixes:**
   - Present the candidates ordered by severity with the exact file/skill each modifies.
   - Once the user approves, apply the edits via `patch`, `write_file`, or `skill_manage(action="patch")`. Done when approved environment improvements are written and verified.

## Pitfalls

1. **Writing prose rules in `AGENTS.md` for mechanical checks.** If a linter, typechecker, or test can enforce it deterministically, build the check instead of adding prompt text.
2. **Bloating implementation context with review standards.** Put judgment-call coding standards in `CODING_STANDARDS.md` (read by the reviewer), not `AGENTS.md`.

## Verification

- [ ] Mechanical mistakes routed to deterministic checks/linters rather than prose rules
- [ ] Judgment-call rules routed to `CODING_STANDARDS.md` rather than bloating `AGENTS.md`
- [ ] Reusable workflow lessons patched into the relevant Hermes skill via `skill_manage`
