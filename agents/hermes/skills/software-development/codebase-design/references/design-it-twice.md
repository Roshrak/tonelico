# Design It Twice (Parallel Interface Exploration)

Based on John Ousterhout's *Design It Twice*: your first interface design is rarely the deepest.

## Process

1. **Frame the problem space:** State the constraints, inputs/outputs, invariants, and dependency category (`references/deepening.md`) in a brief summary for the user.
2. **Spawn 3+ parallel subagents (`delegate_task` or `mcp__agy_control__agy_workflow_start`):**
   Give each fresh-context worker the technical brief, `GLOSSARY.md` terms, and a distinct design axis:
   - **Subagent 1 (Radical Simplicity):** "Minimize the interface to 1-3 entry points max. Maximize leverage per entry point."
   - **Subagent 2 (Flexibility & Extension):** "Design for composition and extension across future callers without breaking existing ones."
   - **Subagent 3 (Ergonomic Default Case):** "Optimize for the 90% caller: make the common path zero-config and trivial."
   - **Subagent 4 (Ports & Adapters, if I/O-bound):** "Isolate transport behind a minimal port with an in-memory test adapter."
3. **Compare and Recommend:** Present each interface signature, caller usage snippet, hidden implementation details, and trade-offs. Contrast them by **depth**, **locality**, and **seam placement**, then give an opinionated recommendation (or hybrid).
