# Issue Tracker Conventions (`docs/agents/`)

When configuring a repo for the engineering workflow, create `docs/agents/issue-tracker.md`, `docs/agents/triage-labels.md`, and `docs/agents/domain.md`, and link them under `## Agent skills` in `AGENTS.md`.

## Supported Trackers

1. **GitHub Issues (`gh` CLI):**
   - Check target repo before filing: `gh repo view --json nameWithOwner`
   - Create: `gh issue create --title "..." --body "..." --label "..."`
   - Sub-issues / blocking (`gh` 2.94+): `--parent <n>`, `--blocked-by <n>` (or fallback `Blocked by: #<n>` in body)
   - Close with comment: `gh issue comment <n> --body "..." && gh issue close <n>`

2. **Local Markdown (`.scratch/`):**
   - Spec: `.scratch/<feature-slug>/spec.md`
   - Tickets: `.scratch/<feature-slug>/issues/<NN>-<slug>.md` (one file per ticket, `Status:` and `Blocked by:` headers)
   - Wayfinder map: `.scratch/<effort>/map.md`

3. **Hermes Kanban (`kanban_*` tools):**
   - Create cards: `kanban_create(title=..., assignee=..., body=..., parents=[...])`
   - Wire blocking edges: `kanban_link(parent_id=..., child_id=...)`
   - List/inspect: `kanban_list`, `kanban_show`

4. **GitLab (`glab` CLI):**
   - `glab issue create`, `glab issue view <n> --comments`, `glab issue note <n> --message "..."`, `glab issue update <n> --label "..."`
