---
name: wayfinder
description: "Chart multi-session work as a map of decision tickets."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, wayfinder) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [wayfinder, planning, architecture, fog-of-war, decision-map, multi-session]
    related_skills: [grill-me, domain-modeling, to-spec, prototype]
---

# Wayfinder (Fog-of-War Decision Map)

Plans a massive, multi-session effort where the route to the destination is initially wrapped in **fog of war**. Charts a **shared map** on the issue tracker (`.scratch/<effort>/map.md`, GitHub issue labelled `wayfinder:map`, or Kanban parent card) and resolves **decision tickets** one at a time until the route is clear enough to hand off to `to-spec`.

## When to Use

- Huge greenfield architectures, cross-cutting migrations, or ambiguous multi-session efforts too large to settle in one `grill-me` session
- User says `/wayfinder`, "chart a wayfinder map", or "work the next wayfinder ticket"

Do NOT use for well-scoped features that fit in a single `grill-me` -> `to-spec` session.

## Core Principles

1. **Plan, Don't Do:** Wayfinder produces **decisions, not deliverables**. Each ticket is a question whose resolution is a decision. When nothing remains to decide, hand off to `to-spec`.
2. **Refer by Name, Never Bare IDs:** Always write `[Choose event store schema](#14)` rather than `#14`.
3. **Fog of War vs. Tickets:**
   - **Ticket** when you can state the question sharply right now (even if blocked by an earlier decision).
   - **`Not yet specified` (Fog)** when you know an area lies ahead toward the destination, but cannot phrase the sharp question until an earlier ticket resolves.
   - **`Out of scope`** when work sits *beyond* the destination (never graduates).

## Ticket Types (`wayfinder:<type>`)

- **`grilling` (HITL, default):** Live interview with the user using `grill-me` + `domain-modeling`.
- **`research` (AFK):** Primary-source investigation delegated to a fresh background subagent (`delegate_task` or `mcp__agy_control__agy_delegate`), saving cited markdown notes on a `research/<slug>` branch or `.scratch/<effort>/research/`.
- **`prototype` (HITL):** Throwaway logic/UI experiment built via `prototype` to answer "does this state model/UI feel right?"
- **`task` (HITL/AFK):** Concrete prerequisite action (provisioning an account, inspecting a dataset shape) required solely to unblock a decision.

## Procedure

### Mode 1: Chart the Map (From a Loose Idea)
1. **Name the Destination:** Run a focused `grill-me` + `domain-modeling` exchange to lock down the 1-2 line **Destination** (what reaching the end of the map produces). Done when the destination is agreed.
2. **Map the Initial Frontier (Breadth-First):** Interview breadth-first across the problem space to surface sharp open questions vs. downstream fog. If no fog exists, stop and use `to-spec` directly. Done when initial questions and fog patches are listed.
3. **Write the Map:** Create `.scratch/<effort>/map.md` (or GitHub `wayfinder:map` issue):
   ```markdown
   ## Destination
   <1-2 lines defining the end state of this map>

   ## Notes
   <domain context, active skills, standing constraints>

   ## Decisions so far
   <!-- - [Ticket Title](link): one-line gist of the decision -->

   ## Not yet specified
   <!-- In-scope fog that will graduate into tickets once upstream decisions land -->

   ## Out of scope
   <!-- Explicitly excluded work beyond the destination -->
   ```
4. **Create and Wire Initial Tickets:** Create only the tickets whose questions are sharp now (`.scratch/<effort>/issues/NN-<slug>.md` or child issues), wire blocking edges in a second pass, and fire parallel subagents (`delegate_task`) for any unblocked `research` tickets. Stop after charting — never resolve HITL tickets in the charting session. Done when the map, initial tickets, and research subagents are launched.

### Mode 2: Work One Ticket Through the Map
1. **Load the Map & Claim One Frontier Ticket:** Read `map.md` (low-res index), pick the user-specified ticket or first unblocked unclaimed ticket on the frontier, and mark it `claimed` before starting work. Done when one ticket is claimed.
2. **Resolve by Type:** Execute `grilling`, `research`, `prototype`, or `task`. Update `GLOSSARY.md` and `docs/adr/` inline as domain terms settle. Done when the ticket's question has a confirmed answer.
3. **Record & Graduate Fog:**
   - Record the answer on the ticket, mark it `resolved`/closed, and append `- [<Ticket Title>](link): <one-line gist>` to `## Decisions so far` in `map.md`.
   - Graduate any `## Not yet specified` fog that is now sharp into new tickets (and remove that fog bullet from `map.md`).
   - Close and move to `## Out of scope` any ticket exposed as sitting past the destination.
   Done when the map and frontier are updated for the next session.

## Pitfalls

1. **Resolving multiple HITL tickets in one session.** Resolve one decision ticket per session so context stays in the smart zone.
2. **Answering `grilling` tickets yourself.** Never roleplay the human's side of a HITL decision ticket.
3. **Pre-slicing fog into vague tickets.** Keep fuzzy downstream questions in `## Not yet specified` until upstream answers sharpen them.

## Verification

- [ ] Map contains `Destination`, `Notes`, `Decisions so far`, `Not yet specified`, and `Out of scope`
- [ ] Every ticket carries an explicit type (`grilling`, `research`, `prototype`, `task`) and blocking edges
- [ ] Resolved tickets are summarized in one line with a link under `Decisions so far`
- [ ] Graduated fog is removed from `Not yet specified` when converted into tickets
