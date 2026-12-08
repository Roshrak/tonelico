---
name: writing-for-agents
description: "Author high-leverage skills, AGENTS.md, and agent docs."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, writing-for-agents) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [authoring, skills, agents-md, context-engineering, prompt-engineering, progressive-disclosure]
    related_skills: [hermes-agent-skill-authoring, prompt-master]
---

# Writing for Agents

Reference discipline for writing documents consumed by AI agents: Hermes skills (`SKILL.md`), `AGENTS.md` / `CLAUDE.md`, and reference docs reached via context pointers. Optimizes for **process predictability** (the agent reliably follows the same useful steps) while minimizing permanent context load.

## When to Use

- Creating, refactoring, or pruning a Hermes skill (`skill_manage`)
- Editing `AGENTS.md`, `CLAUDE.md`, or `CODING_STANDARDS.md`
- Designing progressive-disclosure `references/*.md` files
- Running a session retrospective (`retro`) to improve steering files

## Core Levers

### 1. Context Pointers & The Two Loads
- **Context load**: Token and attention cost of material loaded on every turn (`AGENTS.md`, skill `description`).
- **Cognitive load**: Cost on the human to remember a command or unlinked file exists.
- A **context pointer** (a skill `description` or a one-line `AGENTS.md` link) states *what* the target material is and *which distinct branches* trigger loading it:
  * Front-load the leading trigger word within the first 57 characters.
  * One trigger per branch; collapse synonyms.
  * Cut identity that the body already repeats.

### 2. Information Hierarchy & Progressive Disclosure
Rank material across three rungs:
1. **In-file steps**: Ordered actions the agent executes on every run.
2. **In-file reference**: Rules/definitions consulted on every run.
3. **Disclosed reference (`references/*.md`)**: Branch-specific templates, formats, or deep dives loaded via `skill_view(name, file_path)` only when that branch fires.

Keep a concept's definition, rules, and caveats **co-located** under one heading rather than scattered across the file.

### 3. Steps & Completion Criteria
Every procedural step must end with a checkable **completion criterion** (`Done when ...`):
- **Clarity** prevents premature completion (rushing ahead to visible post-completion steps).
- **Demand** drives legwork (`"Done when every modified module is accounted for"` beats `"Summarize changes"`).

### 4. Leading Words & Positive Steering
- Use compact pretrained **leading words** (*tight loop*, *red-capable*, *frontier*, *tracer bullet*, *fog of war*, *deep module*, *seam*) to anchor complex behavior in a single token.
- **Steer positively:** Prohibitions ("don't write verbose comments") activate the forbidden concept in attention. State the positive target ("write one-line comments") first; use prohibitions only as hard guardrails paired with the positive action.

### 5. Ruthless Pruning (Anti-Sediment)
- **Single source of truth:** Never duplicate a rule across two files.
- **Environment is truth:** Do not cache trivial lookups (`package.json` scripts, directory trees) in `AGENTS.md` where they go stale; cache only non-obvious conventions and gotchas.
- **Delete no-ops:** If removing a sentence does not change the model's behavior relative to its default ("be careful", "follow best practices"), delete the entire sentence.

## Pitfalls

1. **Stuffing branch-specific templates into `SKILL.md`.** Move templates and format specs into `references/*.md`.
2. **Steering by negation alone.** Always pair a guardrail with the positive target behavior.
3. **Letting `AGENTS.md` accumulate sediment.** Move review-only rules into `CODING_STANDARDS.md` or deterministic linter checks.

## Verification

- [ ] Skill `description` is ≤ 60 chars, front-loads the capability/trigger, and ends with a period
- [ ] Branch-specific material is disclosed into `references/*.md`
- [ ] Every procedural step ends with a checkable, high-demand completion criterion
- [ ] No-op sentences and duplicated environment lookups are deleted
