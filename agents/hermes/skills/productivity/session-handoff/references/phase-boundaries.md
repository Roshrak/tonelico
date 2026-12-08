# Phase Boundaries Decision Tree

At the boundary between two phases (e.g., Grilling -> Spec, Spec -> Implementation, Implementation -> Review), evaluate these five options **in order**. The first **YES** wins:

1. **Can you CONTINUE in this session?**
   - *Yes* when the next phase needs this conversation as a **primary source** (e.g., `grill-me` -> `to-spec` -> `to-tickets`) AND you are still inside the model's **smart zone** (< ~150k tokens). Costs nothing, loses zero nuance.
2. **Is the current context IRRELEVANT to what comes next?**
   - *Yes* when every decision is already persisted into self-contained tickets (`.scratch/<slug>/issues/` or GitHub Issues) and the old exploration is disposable. Start a fresh session (`/clear` / `/new`).
3. **Do you need PORTABILITY across harnesses, directories, or people?**
   - *Yes* when switching harnesses (Hermes <-> Claude Code <-> Codex), moving to another repo directory, or forking a side task mid-phase -> Run `session-handoff`.
4. **Can the next phase run AFK (unattended)?**
   - *Yes* when the work is tightly scoped with a checkable criterion (e.g., two-axis code review, background primary-source research, or an isolated ticket implementation) -> Dispatch a fresh subagent via `delegate_task`, `mcp__agy_control__agy_delegate`, or `hermes-code-factory-v2`.
5. **Otherwise, COMPACT.**
   - Same harness, same directory, human-in-the-loop required, and context is approaching the smart-zone ceiling.
