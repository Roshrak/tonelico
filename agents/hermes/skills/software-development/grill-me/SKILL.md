---
name: grill-me
description: "Adversarial plan interview before implementation."
version: 2.2.0
author: "Rafael Zendron (rafaumeu) + Matt Pocock (mattpocock/skills, grilling & grill-with-docs) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [planning, adversarial, interview, decision-tree, pre-implementation, domain-modeling, glossary, adr]
    related_skills: [domain-modeling, codebase-design, to-spec, to-tickets, requesting-code-review, subagent-driven-development, test-driven-development]
---

# Grill Me (with Inline Domain Modeling)

Stress-tests a plan through structured adversarial questioning before any
code is written. Models the plan as a **design tree** (every decision branches
into the decisions that hang off it) and interviews the user in **frontier
rounds** until every branch is resolved and nothing is silently assumed.

When run inside a repository, this skill also acts as **`grill-with-docs`**:
it sharpens domain terminology against `GLOSSARY.md` and records hard-to-reverse
architectural decisions in `docs/adr/` as decisions crystallize.

## When to Use

- User says "grill me", "grill with docs", "interview my plan", "stress test this idea"
- Before complex work: auth flows, schema changes, migrations, payments, new modules
- A plan has unresolved decisions or overloaded terminology
- Before `to-spec`, `to-tickets`, `subagent-driven-development`, or `hermes-code-factory-v2`

Do NOT use for existing diffs (use `requesting-code-review`) or trivial one-off tasks.

## Prerequisites

None. The skill works on any plan or raw idea.

## Core Mechanic: Bounded Single-Question Rounds & Ambiguity Taxonomy

Map the plan as a design tree, but score ambiguity before asking anything:

1. **Facts first:** Inspect the repo/docs/config via `search_files`, `read_file`,
   `terminal`, `delegate_task`, or `mcp__agy_control__agy_delegate`. Never ask
   for facts you can look up.
2. **Silent Ambiguity Taxonomy (10 categories):** Score each `Clear`, `Partial`,
   or `Missing` against material in hand:
   `Scope & behavior`, `Domain & data`, `Interaction flow`, `Quality attributes`,
   `Security & privacy`, `Integration surface`, `Edge cases`,
   `Constraints & tradeoffs`, `Terminology`, `Completion signals`.
   Report the scored map only when zero questions are needed (proving why).
3. **Prioritize worst-first:** Promote a `Partial`/`Missing` category only when
   different answers change what gets built, how it is tested, or acceptance
   (drop easily reversible implementation details). Rank survivors on the
   current dependency frontier by `impact × uncertainty`.
4. **One question per round (bounded to 6 rounds max):** Ask only the single
   top-ranked frontier question per turn; never print the upcoming queue
   (prevents multi-question answers collapsing into one blob). Track progress
   against 3 fixed clarity dimensions (`outcome`, `constraints and non-goals`,
   `success criteria`) in a compact header only — never inside the question text:

```
Round {n}/6 · Clarity: {0|33|67|100}% ({resolved}/3) · Targeting: {dimension}

❓ <standalone interrogative ending in ?>
<One plain sentence on what this answer changes.>
1. <Recommended option — one-line why>
2. <Alternative option — trade-off>
(Or reply in your own words.)
```

   When presenting 2–4 pickable choices via `clarify`, pass a single question
   with options in `choices` (recommended first; never bare numbers as options)
   and keep free-text acceptance intact. Clarifying follow-ups on the same
   question do not consume a round.
5. **Write answers back immediately:** Append each accepted answer to the
   clarified brief/spec (or `GLOSSARY.md`) and update or replace any statement
   it invalidates before advancing, so decisions survive compaction.
6. **Mid-interview check & stop rules:** Before Round 4 (without consuming a
   round), briefly state clarity progress and offer `Keep going` vs `Plan now`.
   Stop at the first of: (a) all 3 dimensions and high-impact categories
   resolved, (b) user says stop/proceed, or (c) Round 6 answered.

## Inline Domain Modeling (When in a Repo)

Whenever working inside a repository, pair the interview with the
`domain-modeling` discipline:

1. **Read `GLOSSARY.md` (or `GLOSSARY-MAP.md`) and `docs/adr/` first** if they exist.
2. **Challenge fuzzy or conflicting terms immediately:** If the user says a term
   that conflicts with `GLOSSARY.md` or overloads two concepts ("account"),
   call it out and propose a canonical term.
3. **Update `GLOSSARY.md` inline (`write_file` / `patch`):** The moment a domain
   term is settled, write it to `GLOSSARY.md` (create lazily if absent) with a
   1-2 sentence definition and `_Avoid_:` aliases. Keep `GLOSSARY.md` free of
   implementation details.
4. **Offer ADRs sparingly:** Only offer to write `docs/adr/NNNN-<slug>.md` when
   a decision is (a) hard to reverse, (b) surprising without context, and (c)
   the result of a real trade-off.

## Question Coverage (work these branches into the tree)

**Understanding** — the real goal and boundaries:
- What is the ACTUAL objective? What is explicitly IN and OUT of scope?
- What are the constraints (time, tech, team, budget)? Who are the users?

**Technical decisions** — for each architectural choice:
- "Why this approach and not X?" / "What happens if Y fails?"
- "What's the worst case?" / "How would you roll back?"
- Cross-reference the existing codebase; if the project already has a
  pattern for this, call it out.

**Edge cases:**
- "What happens if the user does Z?" / "What if dependency X goes down?"
- "What if volume is 100x expected?" / "What are the security implications?"

## Synthesis (when stopped or frontier is clear)

1. Summarize ALL settled decisions (goals, non-goals, constraints, acceptance
   criteria) and point to updated `GLOSSARY.md` / brief / `docs/adr/` if any.
2. List any taxonomy categories still `Partial` or `Missing` alongside the
   **explicit assumption** made for each (never leave silent assumptions).
3. Ask: "Aligned? Should I start implementing, or adjust anything?"

Do not act on the plan until the user confirms shared understanding.

## Pitfalls

1. **Asking questions out of dependency order.** A question that depends on
   an unanswered question is a guess wearing a question mark. Keep it for a
   later round.
2. **Dumping a multi-question queue.** Ask one blocking question per round so
   answers stay attributable and bounded within 6 rounds.
3. **Skipping the codebase.** Find facts in code with Hermes tools instead of
   asking the user.
4. **Accepting "I don't know" as final.** Suggest options, explain
   trade-offs, make a recommendation.
5. **Writing code during the interrogation.** Alignment only — code after the
   explicit green light.
6. **Being too agreeable.** Your job is to find problems. If everything looks
   fine, look harder.
7. **Not adapting to the user's language.** Interview in whatever language
   the user speaks.

## Verification

- [ ] Scored all 10 ambiguity categories silently and explored codebase first
- [ ] Asked at most one frontier question per round within the 6-round cap (mid-check before Round 4)
- [ ] Provided a standalone `?` question, one-sentence stake, and recommended option first
- [ ] Wrote accepted answers back into the brief/`GLOSSARY.md` immediately
- [ ] Synthesized decisions and named explicit assumptions for any remaining `Partial`/`Missing` categories
- [ ] Confirmed user alignment before stopping
