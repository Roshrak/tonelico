# Skill Mechanics (Hermes Agent Edition)

How invocation, splitting, and tool bindings apply specifically when authoring Hermes skills.

## 1. Description as Always-Loaded Pointer
In Hermes Agent, every skill's `name` and `description` appear in `<available_skills>` on every turn, truncated around 57-60 characters.
- Keep `description` ≤ 60 characters, one sentence, ending with a period.
- State the capability and primary trigger clearly without marketing adjectives.

## 2. Splitting Skills
Split one skill into two only when:
- **By sequence:** Seeing later phases in the same prompt tempts the agent to rush the current phase (e.g., keep `grill-me` separate from `implement-spec`).
- **By trigger:** A sub-discipline has its own distinct trigger word that other skills or prompts reach for independently (e.g., `domain-modeling` and `codebase-design`).

## 3. Binding to Hermes Native Tools
Always instruct the agent in terms of Hermes tools rather than raw shell commands:
- File ops: `read_file`, `write_file`, `patch`, `search_files`
- Execution: `terminal`
- User choices: `clarify`
- Parallel fresh-context workers: `delegate_task` and `mcp__agy_control__*` (`agy_delegate`, `agy_workflow_start`)
- Multi-file implementation pipeline: `/home/aesc/.local/bin/hermes-code-factory-v2`
- Task & issue state: `kanban_*` tools, `gh` CLI, or `.scratch/` markdown files
