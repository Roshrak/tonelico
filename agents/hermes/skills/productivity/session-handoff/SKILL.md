---
name: session-handoff
description: "Compact conversation state into a portable handoff doc."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, handoff & ask-matt) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [handoff, context-management, phase-boundaries, session, continuity]
    related_skills: [concise-planning, subagent-driven-development]
---

# Session Handoff & Phase Boundaries

Compacts the current conversation into a portable Markdown handoff file in `$TMPDIR` (`/home/aesc/.hermes/cache/scratch/handoff-<slug>-<timestamp>.md`) so a fresh session, another harness (Claude Code, Codex, AGY), or a subagent can pick up work without losing decisions. Also provides the 5-option **Phase Boundary** decision tree (`references/phase-boundaries.md`).

## When to Use

- User says `/handoff`, "write a handoff doc", or wants to switch directories/harnesses mid-effort
- Detouring into or returning from an isolated `prototype` or `spike` session
- Deciding whether to Continue, Clear, Handoff, Delegate to a Subagent, or Compact at a phase boundary (`references/phase-boundaries.md`)

## Procedure

1. **Check the Phase Boundary tree (`references/phase-boundaries.md`):**
   If the user is asking *how* to transition between phases (e.g., `grill-me` -> `implement-spec`), walk the 5-step tree in `references/phase-boundaries.md` (1. Continue -> 2. Clear -> 3. Handoff -> 4. Subagent -> 5. Compact). Done when the right boundary action is chosen.
2. **Author the portable handoff document:**
   Write `/home/aesc/.hermes/cache/scratch/handoff-<slug>-<timestamp>.md` via `write_file` containing:
   - **Next Session Goal:** Tailored to any argument/focus the user specified.
   - **Decisions Settled:** Bullet summary of decisions that live only in this conversation.
   - **Context Pointers (Never Duplicate Artifacts):** Exact absolute paths, git branches, commit SHAs, or issue URLs for specs, tickets, `GLOSSARY.md`, ADRs, and diffs — never copy-paste whole files that already exist on disk.
   - **Open Questions / Blockers:** Anything unresolved.
   - **Suggested Hermes Skills:** Which skills the next agent should load via `skill_view(name=...)` (e.g., `implement-spec`, `test-driven-development`, `prototype`).
   Done when the file is written to `/home/aesc/.hermes/cache/scratch/` with all secrets redacted (`<REDACTED>`).
3. **Report the path:** Print the exact absolute file path in plain text so the user or next agent can load it immediately. Done when path is reported.

## Pitfalls

1. **Writing the handoff file inside the git repository.** Always write to `$TMPDIR` (`/home/aesc/.hermes/cache/scratch/`).
2. **Duplicating specs, diffs, or `GLOSSARY.md` contents inline.** Point to their paths/SHAs instead; duplication wastes tokens and rots immediately.
3. **Leaking secrets into the handoff file.** Redact API keys, tokens, and passwords as `<REDACTED>`.

## Verification

- [ ] Handoff file written under `/home/aesc/.hermes/cache/scratch/handoff-<slug>-<timestamp>.md`
- [ ] Existing on-disk artifacts referenced by path/SHA/URL rather than duplicated inline
- [ ] Includes a `## Suggested Skills` section naming exact Hermes skills to load next
- [ ] Zero credentials or secrets present in the file
