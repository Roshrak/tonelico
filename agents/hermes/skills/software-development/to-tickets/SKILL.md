---
name: to-tickets
description: "Break a spec into vertical tracer-bullet tickets with DAG."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, to-tickets) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [tickets, decomposition, tracer-bullets, vertical-slices, task-graph, kanban, github-issues]
    related_skills: [to-spec, grill-me, test-driven-development, subagent-driven-development]
---

# To Tickets

Breaks a plan, spec, or conversation into a dependency graph (DAG) of **tracer-bullet vertical slice tickets**, each declaring its **blocking edges**, and publishes them to the configured tracker (GitHub Issues, Hermes Kanban, GitLab, or `.scratch/<feature-slug>/issues/NN-<slug>.md`).

## When to Use

- After `to-spec` or `grill-me` when a feature spans multiple steps or subagents
- User says "break this into tickets", `/to-tickets`, or "decompose this spec"
- Preparing a task graph for `implement-spec`, `kanban_create`, or `mcp__agy_control__agy_workflow_start`

## Core Slicing Rules

1. **Vertical Tracer Bullets (Default):**
   - Every ticket cuts a narrow but **complete** end-to-end path through all layers (schema, logic, interface, tests) — never a horizontal layer-only slice ("1. all schemas, 2. all endpoints, 3. all tests").
   - Each completed slice is independently verifiable/demoable and fits cleanly in a single fresh subagent context window.
   - Prefactoring ("make the change easy, then make the easy change") goes into the earliest unblocked ticket(s).
2. **Wide Refactors (Expand-Contract Exception):**
   - When one mechanical change (renaming a core column or shared type) has a blast radius across the whole repo so no vertical slice can land green alone, sequence it as **Expand -> Migrate Batches -> Contract**:
     * *Expand ticket* (unblocked): add the new form beside the old so CI stays green.
     * *Migrate batch tickets* (blocked by Expand): migrate call sites per package/directory while CI stays green.
     * *Contract ticket* (blocked by all Migrate batches): remove the old form.

## Procedure

1. **Load spec & codebase context:**
   - Read the spec issue/file and `GLOSSARY.md` / `docs/adr/` if not already in context.
   - Identify any prefactoring needed before feature slices. Done when full scope is mapped.
2. **Draft the vertical-slice DAG:**
   For each proposed ticket, define:
   - **Title**: concise behavioral name using `GLOSSARY.md` terms
   - **Blocked by**: only tickets that genuinely gate this slice (`None` if startable immediately)
   - **What it delivers**: observable end-to-end behavior (no fragile file/line lists)
   - **Acceptance criteria**: checkable bullets
   Done when every requirement in the spec maps to at least one ticket.
3. **Quiz the user on the breakdown:**
   Present the numbered ticket list and dependency edges. Ask (or use `clarify`):
   - Does the slice granularity feel right?
   - Are blocking edges minimal and accurate?
   - Should any tickets be merged or split?
   Done when the user approves the breakdown.
4. **Publish in topological order (blockers first):**
   - **Local Markdown:** Write one file per ticket to `.scratch/<feature-slug>/issues/<NN>-<slug>.md` via `write_file`:
     ```markdown
     # <NN>: <Ticket title>
     **What to build:** <end-to-end behavior>
     **Blocked by:** <NN, NN or None (can start immediately)>
     **Status:** ready-for-agent
     - [ ] Acceptance criterion 1
     ```
   - **Hermes Kanban:** Create cards blockers-first via `kanban_create` and wire edges with `parents=[...]` or `kanban_link(parent_id=..., child_id=...)`.
   - **GitHub Issues:** Create issues blockers-first via `gh issue create --label ready-for-agent` (linking `--parent <spec>` and `--blocked-by <id>` or `Blocked by: #<id>`).
   Done when all tickets and blocking edges exist and the initial ready **frontier** (tickets with zero open blockers) is reported.

## Pitfalls

1. **Horizontal slicing.** Never create separate tickets for "Write database migration", "Write backend service", and "Write tests" unless doing an Expand-Contract wide refactor.
2. **Over-constraining blocking edges.** Serializing independent slices into a linear chain kills parallel execution in `implement-spec`.
3. **Writing all tickets into a single combined markdown file.** Local tracker requires one file per ticket under `.scratch/<feature-slug>/issues/`.

## Verification

- [ ] Every ticket is a demoable vertical slice (or explicit Expand-Contract step)
- [ ] User reviewed and approved ticket granularity and blocking edges before publishing
- [ ] Tickets published blockers-first with valid blocking references
- [ ] Initial unblocked frontier clearly listed for execution
