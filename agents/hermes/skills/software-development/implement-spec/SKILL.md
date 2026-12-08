---
name: implement-spec
description: "Execute a spec ticket graph across the ready frontier."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, implement & implement-spec) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [implementation, orchestration, task-graph, frontier, worktrees, tdd, agy-control, software-factory]
    related_skills: [to-spec, to-tickets, test-driven-development, requesting-code-review, subagent-driven-development]
---

# Implement Spec (Frontier Task-Graph Orchestrator)

Implements either a single ticket (`implement`) or an entire multi-ticket specification (`implement-spec`) on an **integration branch**. Treats tickets as a dependency DAG with a live **frontier** of unblocked work, dispatches isolated fresh-context implementer workers in parallel, enforces `test-driven-development` at pre-agreed seams, and closes with a two-axis `requesting-code-review` before final commit/PR readiness.

## When to Use

- Implementing the output of `to-spec` and `to-tickets`
- User says "implement this spec", `/implement-spec`, `/implement`, or "work through the ticket graph"
- Executing a DAG of `.scratch/<slug>/issues/*.md`, GitHub Issues, or Kanban cards

## Hermes Execution Engines (Choose by Scope)

1. **Single repository feature / bugfix ticket:** Run `/home/aesc/.local/bin/hermes-code-factory-v2 run "<repo_path>" "<ticket_brief>"` via `terminal` (Sol plan + Gemini Medium Aider + Luna debug + Sol review) OR dispatch an isolated worktree worker via `mcp__agy_control__agy_delegate`.
2. **Parallel frontier across a ticket DAG:** Use `mcp__agy_control__agy_workflow_start` (up to 4 parallel workers in isolated git worktrees) or `delegate_task` with sparse context pointers.

## Procedure

1. **Load the task graph & compute the frontier:**
   - Read the spec and all tickets from `.scratch/<slug>/issues/`, GitHub (`gh issue list`), or Kanban (`kanban_list`).
   - Build the dependency DAG and identify the initial **frontier**: tickets whose blockers are all closed/resolved. Done when every ticket's state and blockers are mapped.
2. **Pre-explore shared context once (optional):**
   - If multiple tickets need the same codebase or API lookup, run one exploration pass (`search_files` / `read_file` or a fast `mcp__agy_control__agy_delegate` analysis) and write a concise shared notes file in `/home/aesc/.hermes/cache/scratch/<slug>-context.md` (`$TMPDIR`) so implementer workers receive a pointer instead of re-exploring. Done when shared context pointer exists.
3. **Create the integration branch:**
   - Create or switch to `feat/<slug>` (or current branch for a single ticket). Done when `git status` confirms a clean integration branch.
4. **Execute the ready frontier in parallel worktrees:**
   For each ticket on the current frontier:
   - Dispatch a fresh worker (`mcp__agy_control__agy_delegate`, `mcp__agy_control__agy_workflow_start`, `hermes-code-factory-v2`, or `delegate_task`) in an isolated worktree based on the integration branch.
   - Pass **sparse context pointers** (spec path, ticket path, `GLOSSARY.md`, pre-agreed test seam, test command) rather than bloated history.
   - Each worker must follow `test-driven-development` (RED -> GREEN at the seam), run typechecks and relevant test files, and merge/rebase cleanly onto the integration branch tip.
   - Never add `Co-Authored-By: Claude` trailers to commits.
   Done when the current wave of frontier workers finishes and their diffs are verified and merged onto the integration branch.
5. **Advance the frontier:**
   - Mark completed tickets resolved (update `.scratch/.../NN-*.md` `Status: resolved`, close GitHub issue, or `kanban_complete`).
   - Recompute the unblocked frontier and repeat Step 4 until zero tickets remain open. Done when all tickets in the DAG are resolved.
6. **Two-Axis Integration Review & Fix:**
   - Run the full test suite and typechecker on the integration branch via `terminal`.
   - Run `requesting-code-review` (Security + Standards/Fowler 12-Smell Baseline + Spec compliance against the original spec).
   - If review raises issues, fix them in one fresh remediation pass and re-verify tests.
   - Clean up temporary worktrees (`git worktree prune` / `mcp__agy_control__agy_cleanup`). Done when the integration branch passes all tests and two-axis review with zero open worktrees.

## Pitfalls

1. **Running dependent tickets concurrently.** Only tickets with zero open blockers belong on the active frontier.
2. **Dumping entire conversation transcripts into worker prompts.** Pass crisp context pointers and ticket acceptance criteria.
3. **Skipping final integration review.** Individual slices can pass in isolation while conflicting at the integration seam.

## Verification

- [ ] Every ticket in the DAG executed only after its blockers completed
- [ ] Each slice tested at its pre-agreed seam via `test-driven-development`
- [ ] Full test suite and two-axis review (`Standards` + `Spec`) pass on the integration branch
- [ ] All tickets marked resolved and temporary worktrees cleaned up
