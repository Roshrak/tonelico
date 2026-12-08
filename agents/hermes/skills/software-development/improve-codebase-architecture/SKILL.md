---
name: improve-codebase-architecture
description: "Scan codebases for deepening candidates and HTML reports."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, improve-codebase-architecture) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [architecture, refactoring, deep-modules, html-report, mermaid, codebase-audit]
    related_skills: [codebase-design, domain-modeling, grill-me]
---

# Improve Codebase Architecture

Surfaces architectural friction in a repository and proposes **deepening opportunities** (refactors that collapse shallow modules into deep ones with clean seams). Presents candidates as a self-contained visual HTML report (Tailwind + Mermaid + custom SVG/CSS diagrams), then grills through whichever candidate the user picks.

## When to Use

- User asks to audit, review, or improve codebase architecture or modularity
- After `systematic-debugging` reveals that no clean seam exists for a regression test
- Periodic codebase health sweeps before major feature work

## Procedure

1. **Scope hotspots first (YAGNI):**
   - If the user named a subsystem or directory, focus there.
   - Otherwise, run `terminal(command="git log --oneline -n 80 --stat")` to identify high-churn files and hotspots.
   - Read `GLOSSARY.md` (or `GLOSSARY-MAP.md`) and `docs/adr/` if present via `read_file`. Done when target scope and domain terms are known.
2. **Explore friction & shallow modules:**
   - Load `skill_view(name="codebase-design")` for the canonical vocabulary (`module`, `interface`, `depth`, `seam`, `adapter`, `leverage`, `locality`).
   - Use `search_files` / `read_file` or dispatch an exploration worker via `delegate_task` / `mcp__agy_control__agy_delegate` to find:
     * Concepts that require bouncing across many small files to understand
     * Shallow pass-through modules failing the **deletion test**
     * Pure helpers extracted for unit testing while real bugs hide in caller wiring (low **locality**)
     * Tightly coupled modules leaking across seams
   Done when 3-6 concrete deepening candidates are identified with exact file paths and dependency categories.
3. **Generate and open the visual HTML report:**
   - Follow `references/html-report.md` to write a self-contained HTML file to `/home/aesc/.hermes/cache/scratch/architecture-review-<timestamp>.html` (`$TMPDIR`) using `write_file` so nothing pollutes the repo.
   - Include Before/After visuals (Mermaid flowcharts/sequences + mass/cross-section diagrams), badge strength (`Strong`, `Worth exploring`, `Speculative`), dependency category tags, and a **Top Recommendation** card.
   - Open it detached on the desktop via `terminal(command="nohup xdg-open /home/aesc/.hermes/cache/scratch/architecture-review-<timestamp>.html >/dev/null 2>&1 &")` and state the absolute path. Ask: `"Which candidate would you like to explore?"` Done when the HTML file exists on disk and the user is prompted.
4. **Grill and Design It Twice on the chosen candidate:**
   - Once the user picks a candidate, run frontier rounds (`grill-me`) and `domain-modeling` inline: update `GLOSSARY.md` for new module concepts, offer an ADR if the user rejects a candidate for a load-bearing architectural reason, and use `codebase-design`'s Design-It-Twice parallel subagent pattern to compare interface shapes. Done when the target module interface and test seam are agreed.

## Pitfalls

1. **Writing the HTML report into the git repository.** Always write to `$TMPDIR` (`/home/aesc/.hermes/cache/scratch/`).
2. **Using generic words ("clean up service", "refactor API").** Speak strictly in `codebase-design` and `GLOSSARY.md` terms.
3. **Proposing code diffs before the user picks a candidate.** Step 2 is an architectural survey report, not premature implementation.

## Verification

- [ ] Hotspots and `GLOSSARY.md` / `docs/adr/` inspected before scanning
- [ ] Self-contained HTML report written to `/home/aesc/.hermes/cache/scratch/architecture-review-<timestamp>.html`
- [ ] Every candidate card includes exact files, dependency category, Before/After visual, Problem, Solution, and locality/leverage wins
- [ ] Top recommendation section included at the bottom of the report
