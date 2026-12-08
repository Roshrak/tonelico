---
name: prototype
description: "Build throwaway HTML logic or multi-variant UI prototypes."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, prototype) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [prototype, ui-variants, state-machine, logic-demo, throwaway, html, design]
    related_skills: [spike, sketch, grill-me, to-spec]
---

# Prototype (Logic Demo & Multi-Variant UI)

Builds **throwaway code that answers a single design question** before production implementation. Splits into two distinct branches based on the question:
1. **Logic / State Branch (`references/logic.md`):** "Does this state model or business logic feel right?" -> A single self-contained HTML file with a pure liftable reducer/state machine, free-play buttons, and tabbed guided scenario walkthroughs.
2. **UI Branch (`references/ui.md`):** "What should this look like?" -> 3-5 structurally distinct UI variants mounted on the existing route (or a `/prototype/<name>` route), switchable via `?variant=A/B/C` and a floating bottom switcher bar.

## When to Use

- Detouring from `grill-me` or `wayfinder` when a state-machine or UI question cannot be settled on paper
- User asks to prototype a state model, business rule, or UI layout variation

Do NOT use for backend benchmark/library feasibility comparisons (use `spike` instead).

## Procedure

1. **Pick the branch (`references/logic.md` vs `references/ui.md`):**
   - State machine, reducer, transitions, or business rules -> load `references/logic.md`.
   - Page layout, visual hierarchy, or component structure -> load `references/ui.md`.
   Done when the branch and the exact one-sentence design question are stated.
2. **Build the prototype under throwaway constraints:**
   - **Logic branch:** Write a single zero-dependency HTML file to `/home/aesc/.hermes/cache/scratch/prototype-<slug>.html` (or in-repo prototype folder), isolating the pure state module inside `<script>` and rendering live state, free-play action buttons, and tabbed walkthrough scenarios in domain language (`GLOSSARY.md`). Open detached via `terminal(command="nohup xdg-open <path> >/dev/null 2>&1 &")`.
   - **UI branch:** Create 3 structurally different variants (`VariantA`, `VariantB`, `VariantC`) on the target route gated by `?variant=`, plus a floating bottom switcher pill (`←` / `→` keyboard + click navigation, gated off in production).
   Done when the prototype is runnable in one click/command and surfaces full state on every action/switch.
3. **Capture the validated decision & archive the prototype:**
   - Once the user picks a winning variant or validates the state model, fold the pure logic or winning UI layout into the real codebase (or inline the state machine snippet into `to-spec`).
   - Preserve the full prototype on a throwaway `prototype/<slug>` git branch (never merged to `main`) and remove throwaway switcher/scaffold code from the working branch.
   Done when the decision is captured and the working branch is clean.

## Pitfalls

1. **Mixing DOM code into the Logic prototype's state module.** Keep the reducer/state machine pure so it lifts cleanly into production code.
2. **Creating UI variants that only differ in color or copy.** Variants must differ in layout, information hierarchy, and primary affordance.
3. **Leaving prototype switchers or dead variants on `main`.** Archive prototypes on `prototype/<slug>` branches.

## Verification

- [ ] Branch (`references/logic.md` or `references/ui.md`) chosen explicitly to match the design question
- [ ] Logic prototype isolates a pure state module + free-play buttons + tabbed scenario walkthroughs
- [ ] UI prototype provides 3-5 structurally distinct variants with a `?variant=` floating switcher bar
- [ ] Validated decision folded into spec/code and throwaway prototype archived off `main`
