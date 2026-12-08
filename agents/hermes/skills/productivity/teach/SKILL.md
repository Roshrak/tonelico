---
name: teach
description: "Teach any topic across sessions with Tufte HTML lessons."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, teach) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [teaching, learning, education, html-lessons, spaced-repetition, retrieval-practice, tufte]
    related_skills: [memento-flashcards, llm-wiki]
---

# Teach (Stateful Multi-Session Learning Workspace)

Teaches the user any skill or subject over multiple sessions using the current directory as a stateful teaching workspace. Optimizes for **long-term storage strength** (via retrieval practice, spacing, and interleaving) over momentary fluency, delivering short, Tufte-styled interactive HTML lessons and printable reference sheets.

## When to Use

- User says `/teach`, "teach me X", or asks for a structured multi-session course/tutor in a workspace directory

## Workspace Layout

Relative to the teaching workspace directory:
- `MISSION.md`: Concrete real-world goal, success criteria, constraints, and out-of-scope (`references/formats.md`)
- `RESOURCES.md`: Annotated high-trust primary sources (`Knowledge`) and practitioner communities (`Wisdom`) (`references/formats.md`)
- `GLOSSARY.md`: Opinionated domain glossary built as the user masters concepts (`references/formats.md`)
- `./learning-records/NNNN-<slug>.md`: ADR-style records of demonstrated understanding, prior knowledge, or corrected misconceptions used to compute the **Zone of Proximal Development (ZPD)** (`references/formats.md`)
- `./assets/*`: Shared CSS stylesheet (`./assets/style.css`), quiz widgets, and interactive simulators reused across lessons
- `./lessons/NNNN-<slug>.html`: Short, self-contained interactive HTML lessons
- `./reference/*.html`: High-density cheat sheets and printable reference summaries
- `NOTES.md`: User learning preferences and teacher scratchpad

## Procedure

1. **Ground the Mission (`MISSION.md`):**
   - Read existing workspace files (`MISSION.md`, `RESOURCES.md`, `./learning-records/`, `NOTES.md`) via `read_file`.
   - If `MISSION.md` is missing or vague ("learn Rust"), interview the user first until you have a concrete real-world mission ("ship a Rust CLI tool for my workflow") and write `MISSION.md` (`references/formats.md`). Done when `MISSION.md` is concrete.
2. **Gather High-Trust Primary Sources (`RESOURCES.md`):**
   - Never rely on unverified parametric memory alone. Use `web_search` and `web_extract` to populate `RESOURCES.md` with annotated primary sources (`Knowledge`) and practitioner communities (`Wisdom`). Done when `RESOURCES.md` backs the current topic.
3. **Locate the Zone of Proximal Development (ZPD):**
   - Read `./learning-records/` and `MISSION.md` to pick the single next skill/concept that challenges the user "just enough" without overwhelming working memory. Done when the single lesson objective is selected.
4. **Build Shared Assets & Author the HTML Lesson (`./lessons/NNNN-<slug>.html`):**
   - Check `./assets/` first (`search_files`); create `./assets/style.css` (clean Tufte-inspired typography, generous margins, warm paper background) and reusable JS quiz/simulator components if not yet present.
   - Write `./lessons/NNNN-<slug>.html` via `write_file`:
     * Teaches only the knowledge required for one tangible skill win
     * Cites primary sources from `RESOURCES.md` inline
     * Includes an **interactive retrieval feedback loop** (equal-length quiz options with randomized answer positions, or an in-browser interactive task/simulator)
     * Links to `./reference/*.html` and prior lessons
   - Open the lesson detached via `terminal(command="nohup xdg-open ./lessons/NNNN-<slug>.html >/dev/null 2>&1 &")` and state the absolute path. Done when the lesson HTML is written and opened.
5. **Update Reference Docs, Glossary & Learning Records:**
   - Distill durable syntax/algorithms/tables into `./reference/<topic>.html`.
   - Once the user demonstrates mastery of a concept (not mere exposure), record `./learning-records/NNNN-<slug>.md` and add newly mastered terms to `GLOSSARY.md` (`references/formats.md`). Done when learning state is persisted on disk.

## Pitfalls

1. **Confusing coverage with learning.** Never write a learning record or promote a term to `GLOSSARY.md` until the user demonstrates retrieval or application.
2. **Inlining duplicate CSS/JS in every lesson.** Always extract shared styles and quiz engines into `./assets/`.
3. **Giving away quiz answers by option length.** Keep all multiple-choice options roughly equal in word/character count and vary the correct index.

## Verification

- [ ] `MISSION.md` and `RESOURCES.md` exist and ground the lesson in cited primary sources
- [ ] `./lessons/NNNN-<slug>.html` links shared `./assets/` components and includes an interactive retrieval check
- [ ] `./learning-records/NNNN-<slug>.md` written only for demonstrated understanding or disclosed prior knowledge
