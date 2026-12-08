---
name: codebase-design
description: "Design deep modules with small interfaces at clean seams."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, codebase-design) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [architecture, deep-modules, seams, interfaces, refactoring, ousterhout, design-it-twice]
    related_skills: [domain-modeling, test-driven-development, grill-me]
---

# Codebase Design (Deep Modules & Seams)

Shared discipline and canonical vocabulary for designing **deep modules**: a lot of behavior behind a small interface, placed at a clean seam, testable through that interface.

## When to Use

- Designing or refactoring a module's interface or deciding where a seam belongs
- Making coupled or shallow code more testable and AI-navigable
- Exploring radically different interface designs in parallel ("Design It Twice")
- Referenced by `improve-codebase-architecture`, `test-driven-development`, `to-spec`, or `grill-me`

## Canonical Vocabulary

Use these exact terms; do not substitute "component", "service", "API", or "boundary":

- **Module**: Anything with an interface and an implementation (function, class, package, or subsystem). *Avoid*: unit, component, service, layer.
- **Interface**: Everything a caller must know to use the module correctly (types, invariants, ordering constraints, error modes, performance). *Avoid*: API, signature.
- **Implementation**: The body of code hidden inside a module.
- **Depth**: Leverage at the interface — the amount of behavior a caller or test exercises per unit of interface learned. **Deep** = small interface + rich implementation. **Shallow** = interface nearly as complex as implementation.
- **Seam** *(Michael Feathers)*: The location where a module's interface lives and where behavior can be altered or tested without editing inside. *Avoid*: boundary.
- **Adapter**: A concrete implementation that satisfies an interface at a seam (e.g., HTTP adapter in prod, in-memory adapter in tests).
- **Leverage**: Capability gained by callers per unit of interface learned.
- **Locality**: Concentration of change, bugs, and verification inside one module rather than scattered across callers.

## Core Principles

1. **The Deletion Test:** Imagine deleting the module. If complexity vanishes, it was a shallow pass-through wrapper. If complexity reappears across N callers, the module is earning its keep.
2. **The Interface Is the Test Surface:** Callers and tests cross the same seam. If you feel forced to mock internal collaborators or reach past the interface to verify state, the module shape is wrong.
3. **One Adapter = Hypothetical Seam; Two Adapters = Real Seam:** Never introduce a port/interface indirection unless at least two concrete adapters exist (e.g., production + in-memory test stand-in).
4. **Accept Dependencies & Return Values:** Pass external dependencies at system boundaries rather than instantiating them inside; prefer returning values over side effects where possible.

## Procedure

1. **Classify dependencies (`references/deepening.md`):** Determine whether the cluster's dependencies are (1) *In-process*, (2) *Local-substitutable*, (3) *Remote but owned (Ports & Adapters)*, or (4) *True external (Mock)*. Done when dependency category and adapter count are explicit.
2. **Apply the deletion test to shallow clusters:** Identify pass-through wrappers, fragmented helpers, and leaking seams using `search_files` and `read_file`. Done when the target module boundary is chosen.
3. **Design It Twice (`references/design-it-twice.md`):** For non-trivial interfaces, frame the constraints and dispatch 3+ parallel subagents via `delegate_task` (or `mcp__agy_control__agy_workflow_start`) with distinct design constraints (e.g., *Minimize entry points*, *Maximize flexibility*, *Optimize for common caller*, *Ports & Adapters*). Done when 3+ distinct interfaces are compared on depth, locality, and seam placement with an opinionated recommendation.
4. **Replace, don't layer tests:** When deepening a cluster, write tests at the new deep module's interface and delete obsolete unit tests coupled to the old shallow internals. Done when tests exercise the new seam directly.

## Pitfalls

1. **Drifting from the vocabulary.** Calling everything a "service" or "API" obscures whether you are talking about a module, an interface, a seam, or an adapter.
2. **Creating single-adapter seams.** An interface with only one implementation and no test adapter is shallow indirection.
3. **Keeping old shallow unit tests after deepening.** They lock internal structure in place and defeat locality.

## Verification

- [ ] Terminology strictly uses `module`, `interface`, `implementation`, `depth`, `seam`, `adapter`, `leverage`, `locality`
- [ ] Dependencies classified into one of the four categories in `references/deepening.md`
- [ ] Every proposed seam is justified by at least two adapters or direct in-process/local-substitutable testing
- [ ] Parallel alternatives compared via `references/design-it-twice.md` when interface shape is non-obvious
