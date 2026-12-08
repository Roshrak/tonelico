---
name: domain-modeling
description: "Build and sharpen GLOSSARY.md and ADRs during design."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, domain-modeling) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [domain-modeling, ddd, glossary, adr, architecture, terminology]
    related_skills: [grill-me, codebase-design]
---

# Domain Modeling

Actively build and sharpen a project's ubiquitous language and architectural decision records (ADRs) as you design. This is the active discipline: challenging overloaded terms, stress-testing domain boundaries with concrete scenarios, cross-referencing claims against the codebase, and updating `GLOSSARY.md` and `docs/adr/` inline the moment decisions crystallize.

## When to Use

- Discussing or defining codebase terminology and domain concepts
- Creating or editing `GLOSSARY.md`, `GLOSSARY-MAP.md`, or `docs/adr/*.md`
- Paired alongside `grill-me`, `improve-codebase-architecture`, `wayfinder`, or `issue-triage`

Do NOT use when merely reading `GLOSSARY.md` passively for vocabulary.

## Repository Layout

Single-context repo (default):
- `GLOSSARY.md` at the repo root
- `docs/adr/NNNN-<slug>.md` for architectural decision records

Multi-context monorepo (when `GLOSSARY-MAP.md` exists at the root):
- `GLOSSARY-MAP.md` maps each bounded context (`src/<context>/GLOSSARY.md`) and its relationships
- `docs/adr/` holds system-wide decisions; `src/<context>/docs/adr/` holds context-scoped decisions

Create files lazily with `write_file` only when the first term or ADR is settled.

## Procedure

1. **Inspect existing domain docs:** Use `search_files` and `read_file` to check for `GLOSSARY-MAP.md`, `GLOSSARY.md`, and `docs/adr/`. Done when current terms and active ADRs are loaded.
2. **Challenge conflicting terms immediately:** When the user uses a word that contradicts `GLOSSARY.md`, call it out: `"Your glossary defines '<Term>' as X, but you mean Y here. Which is canonical?"` Done when conflict is surfaced.
3. **Sharpen overloaded language:** When a vague word ("account", "item", "record", "handler") does multiple jobs, propose distinct canonical terms and ask the user to confirm. Done when each concept has one unambiguous name.
4. **Stress-test with concrete edge-case scenarios:** Invent specific boundary scenarios ("What happens when a partially fulfilled Order is cancelled?") to force precision on relationships. Done when boundary behavior is explicit.
5. **Cross-reference with the codebase:** Use `search_files` / `read_file` (or `mcp__agy_control__agy_delegate` for broad repo checks) to verify whether existing types and functions match the user's claim. Surface discrepancies immediately. Done when code vs. mental model alignment is verified.
6. **Update `GLOSSARY.md` inline:** As soon as a term settles, update `GLOSSARY.md` via `patch` or `write_file` following `references/glossary-format.md`. Never batch updates to the end, and never put implementation details in `GLOSSARY.md`. Done when the term and its `_Avoid_:` list are written on disk.
7. **Offer ADRs sparingly:** Offer to create `docs/adr/NNNN-<slug>.md` (following `references/adr-format.md`) ONLY when all three hold:
   - **Hard to reverse:** changing course later is expensive
   - **Surprising without context:** a future reader would ask "why did they do it this way?"
   - **Real trade-off:** genuine alternatives existed and one was chosen for specific reasons
   Done when qualifying decisions are recorded or non-qualifying ones are skipped.

## Pitfalls

1. **Treating `GLOSSARY.md` as a spec or scratchpad.** Keep implementation details, file paths, and schemas out of `GLOSSARY.md`; define what each concept IS in 1-2 sentences.
2. **Writing ADRs for obvious or easily reversible choices.** Only write an ADR when all three criteria hold.
3. **Batching glossary edits until the end of the session.** Capture terms inline as they crystallize so later rounds use them immediately.

## Verification

- [ ] Existing `GLOSSARY.md` / `GLOSSARY-MAP.md` and `docs/adr/` checked before proposing changes
- [ ] Every newly settled domain term written to `GLOSSARY.md` with a 1-2 sentence definition and `_Avoid_:` aliases
- [ ] `GLOSSARY.md` contains zero implementation details or file paths
- [ ] Any created ADR in `docs/adr/NNNN-<slug>.md` satisfies all three criteria (hard to reverse, surprising, real trade-off)
