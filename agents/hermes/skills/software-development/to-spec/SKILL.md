---
name: to-spec
description: "Synthesize conversation into a spec on the issue tracker."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, to-spec) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [spec, specification, planning, user-stories, seams, issue-tracker]
    related_skills: [grill-me, codebase-design, domain-modeling, test-driven-development]
---

# To Spec

Synthesizes the current conversation and codebase understanding into a complete, durable specification and publishes it to the project's configured tracker (GitHub Issues via `gh`, Hermes Kanban via `kanban_create`, GitLab via `glab`, or `.scratch/<feature-slug>/spec.md`). Performs no further interview — only synthesis plus seam confirmation.

## When to Use

- After `grill-me` or `wayfinder` has resolved all open design branches
- User says "turn this into a spec", `/to-spec`, or "write up the spec"
- Before breaking a multi-session build into tracer-bullet tickets (`to-tickets`)

Do NOT use when major design decisions are still unsettled (use `grill-me` first).

## Procedure

1. **Ground in domain & codebase:**
   - Read `GLOSSARY.md` (or `GLOSSARY-MAP.md`), `docs/adr/`, and `docs/agents/issue-tracker.md` (if present) using `read_file`.
   - Use `search_files` / `read_file` to confirm existing module interfaces if not already explored. Done when domain terms and existing seams are known.
2. **Propose and confirm testing seams:**
   - Identify the highest public interface seam(s) at which the feature will be tested (prefer existing seams over new ones; ideal count is one).
   - Confirm with the user (via `clarify` or a direct check) that these seams match expectations. Done when testing seams are agreed.
3. **Draft the Spec (Durable, No Stale Paths):**
   Write the spec using the structure below. Use `GLOSSARY.md` vocabulary throughout. Omit specific file paths and raw line numbers (which rot quickly); inline a concise code snippet only when a prototype produced a state machine, reducer, or schema shape that is clearer than prose.

   ```markdown
   ## Problem Statement
   The problem from the user's perspective.

   ## Solution
   The solution from the user's perspective.

   ## User Stories
   Exhaustive numbered list covering all behaviors and edge cases:
   1. As an <actor>, I want <feature>, so that <benefit>

   ## Implementation Decisions
   - Modules to build or modify and their interface contracts
   - Architectural decisions, schema shapes, API contracts, and interactions

   ## Testing Decisions
   - What makes a good test (observable behavior at the seam, never internals)
   - Which module interfaces will be tested and prior art in the codebase

   ## Out of Scope
   Explicit boundaries excluded from this spec.

   ## Further Notes
   Any additional constraints or context pointers.
   ```
4. **Publish to the tracker:**
   - **GitHub Issues (`docs/agents/issue-tracker.md` or `gh` remote):** Run `terminal(command="gh issue create --title ... --body ... --label ready-for-agent")` (verify target repo with `gh repo view --json nameWithOwner` first).
   - **Hermes Kanban:** Call `kanban_create(title=..., assignee=..., body=...)`.
   - **Local Markdown (default when no remote tracker is configured):** Write `.scratch/<feature-slug>/spec.md` via `write_file`.
   Done when the published issue URL, Kanban card ID, or absolute file path is reported.

## Pitfalls

1. **Re-interviewing the user.** `to-spec` synthesizes decisions already made; only confirm the testing seams.
2. **Hardcoding file paths and line numbers.** Describe module interfaces and contracts so the spec stays valid as files move.
3. **Filing issues to an upstream fork.** Always check `gh repo view --json nameWithOwner` before `gh issue create`.

## Verification

- [ ] `GLOSSARY.md` vocabulary used consistently throughout the spec
- [ ] Testing seams proposed at the highest module interface and confirmed with the user
- [ ] All six spec sections populated (`Problem Statement`, `Solution`, `User Stories`, `Implementation Decisions`, `Testing Decisions`, `Out of Scope`)
- [ ] Published to the target tracker (`gh`, `kanban_create`, or `.scratch/<slug>/spec.md`) with handle reported
