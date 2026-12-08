---
name: wait-what
description: "Re-pitch a confusing message in plain English with context."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, wait-what) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [clarity, communication, glossary, ste100, plain-english, explanation]
    related_skills: [simple-english, domain-modeling, short-punchy-replies]
---

# Wait What (Plain-English Context Re-Pitch)

Fires the moment an explanation or proposal doesn't land ("wait what?", "what do you mean?", "re-pitch that"). Stops immediately, supplies the missing mental-model bridge, and re-pitches the message in crisp, plain English (ASD-STE100 Simplified Technical English principles) using the project's canonical `GLOSSARY.md` vocabulary.

## When to Use

- User says `/wait-what`, "wait what", "I lost you", "what does that mean?", or "speak English"
- Mid-session during `grill-me`, `improve-codebase-architecture`, or technical debugging when an explanation assumed unstated context

## Procedure

1. **Locate the ubiquitous language:**
   - If in a repository, check `GLOSSARY-MAP.md` or `GLOSSARY.md` via `read_file` so every domain noun matches the agreed definition. Done when domain terms are verified.
2. **Identify the missing bridge:**
   - Pinpoint the unstated assumption or leap in your previous message (e.g., jumping straight to an implementation detail without stating which module seam or problem it solves). Done when the gap is identified.
3. **Re-pitch in 3 compact parts (Zero Fluff):**
   - **Where we are (1-2 sentences):** The concrete context and why this point came up right now.
   - **What I mean in plain words (2-4 sentences):** Active voice, one idea per sentence, ASD-STE100 plain technical English, using exact `GLOSSARY.md` terms instead of ad-hoc code jargon.
   - **The concrete question or next step (1 sentence):** What decision or action is in front of us.
   Done when the re-pitched reply is delivered with zero apology filler.

## Pitfalls

1. **Repeating the exact same jargon louder or longer.** Replace ad-hoc code symbols and implementation buzzwords with `GLOSSARY.md` nouns and plain verbs.
2. **Apologizing profusely.** Skip "I apologize for the confusion!" — go straight into the plain-English re-pitch.

## Verification

- [ ] Uses canonical terms from `GLOSSARY.md` (if present in the workspace)
- [ ] Supplies the missing context bridge in 1-2 sentences before the point
- [ ] Written in plain, active, single-idea sentences with zero assistant filler
