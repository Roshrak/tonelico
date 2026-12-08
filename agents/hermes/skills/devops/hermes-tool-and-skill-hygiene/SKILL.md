---
name: hermes-tool-and-skill-hygiene
description: "Use when auditing Hermes skills, MCP servers, or config."
version: 1.0.0
platforms: [linux]
metadata:
  hermes:
    tags: [hermes, mcp, skills, optimization, config, audit]
    category: devops
---

# Hermes Tool, MCP, & Skill Library Hygiene

Audit and trim `~/.hermes/skills/`, `mcp_servers` in `~/.hermes/config.yaml`, and unused toolsets based on empirical usage rather than guesswork, keeping prompt overhead and tool-search latency low.

## When to Use
- The user asks to audit, benchmark, or optimize Hermes skills, tools, or MCP servers.
- System prompt overhead grows due to auto-generated wrapper skills or redundant multi-tool MCP servers.
- Updating `~/.hermes/config.yaml` settings (such as enabling or disabling MCP servers) from an agent session.

## Procedure

### 1. Measure Actual Usage & Prompt Footprint
1. Query `~/.hermes/state.db` (`messages.tool_calls` JSON and `role='tool'` `tool_name`) to count real `skill_view` calls, native tool calls, and actual `mcp__*` invocations (inspect both direct `mcp__*` calls and deferred `tool_call` payloads).
   - **Pitfall:** Scanning raw `tool_calls` text with a regex for `"name":` inside `skill_view` turns picks up sibling tool names in the same turn; always parse `tool_calls` as JSON and extract `function.arguments.name` for `skill_view` and `calls[].name` for `tool_call`.
2. Measure `<available_skills>` prompt overhead (count `SKILL.md` files, sum `name` + `description` character length, check duplicate folder names across categories, and separate substantive skills from 1-to-1 `*-workflow` / `Primary MCP Tool` wrappers).
3. Inspect each enabled MCP server script and run `hermes mcp list` to identify:
   - Servers with zero real invocations whose tools wrap basic shell/Python utilities (`df`, `ss`, `curl`, `jq`, `journalctl`) that `terminal` and `execute_code` run in 1 step instead of the 3-step `tool_search` -> `tool_describe` -> `tool_call` flow.
   - Stale servers referencing disabled plugins, masked services, or a retired desktop compositor/display socket.
4. Verify the actual outbound per-request wire footprint by inspecting the latest `request_logs.request_body` row in `/home/aesc/.antigravity_tools/proxy_logs.db` (separating `messages[0]` system prompt + `<available_skills>`, `messages[1:]` history, and `tools` — especially `tool_search`'s deferred MCP catalog size).

### 2. Back Up Before Modifying
1. Archive `~/.hermes/skills` (`tar -czf ~/.hermes/backups/skills-pre-audit.tar.gz -C ~/.hermes skills`) and copy `~/.hermes/config.yaml` to `~/.hermes/backups/` before pruning or toggling anything.

### 3. Prune Redundant Skills Safely
1. Remove only verified duplicate directories (byte-identical copies across categories) and auto-generated 1-to-1 MCP-wrapper / `*-workflow` skills while preserving all substantive hand-authored or repo-tracked skills.
2. Remove any category directories left with zero `SKILL.md` files (skipping hidden directories such as `.hub`), then re-measure remaining `SKILL.md` count and `<available_skills>` character size.

### 4. Register & Toggle MCP Servers via `hermes config set` & Verify
1. Preview third-party client installers with `--dry-run` before applying so default entries do not overwrite custom flags (such as `--all-tools`), and disable or tune MCP servers via the CLI rather than editing `config.yaml` directly:
   ```bash
   hermes config set "mcp_servers.<server_name>.enabled" false
   hermes config set --force "mcp_servers.<server_name>.lazy" true
   hermes config set --force "mcp_servers.<server_name>.idle_timeout_seconds" 120
   ```
   - **Pitfall:** `patch` and `write_file` refuse edits to `~/.hermes/config.yaml` as a security-sensitive file, and `hermes config set` rejects dynamic per-server keys (`lazy`, `idle_timeout_seconds`, `connect_timeout`) under `mcp_servers.<name>` unless `--force` is passed. Use `hermes config set` (adding `--force` for per-server subkeys) instead of hand-editing YAML.
2. Validate config syntax and confirm every remaining enabled MCP server connects and discovers tools cleanly:
   ```bash
   hermes config check
   hermes mcp list
   hermes mcp test <kept_server>
   ```
3. Run `~/.local/bin/hermes-memory-guard` if installed so the vault snapshots the updated `config.yaml` cleanly.
   - **Pitfall:** Never run `systemctl --user restart hermes-gateway.service` from inside an active Telegram gateway turn or while tracked background jobs are still running — it sends `SIGTERM` to the running parent process mid-turn and kills all child background processes. Note that CLI sessions pick up MCP changes immediately while a running gateway applies them on its next clean restart after background jobs complete.
