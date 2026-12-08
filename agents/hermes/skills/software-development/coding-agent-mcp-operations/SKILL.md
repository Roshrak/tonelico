---
name: coding-agent-mcp-operations
description: "Use when registering or syncing MCP servers across coding CLIs."
version: 1.0.0
author: Morgan (Hermes) — adapted for NixOS tonelico-nix & Windows SoftFac v2
license: MIT
platforms: [linux, windows]
metadata:
  hermes:
    tags: [mcp, agy, antigravity, claude-code, codex, hermes, config, softfac]
    category: software-development
    related_skills: [softfac-windows-auth-switching, softfac-windows-operations-runtime, stdio-mcp-server-authoring, hermes-tool-and-skill-hygiene]
---

# Coding Agent MCP & Skills Registration Operations

Standardized commands and pitfalls for registering MCP servers and syncing global skills across **AGY CLI**, **Antigravity Desktop IDE**, **Claude Code CLI**, **OpenAI Codex CLI**, and **Hermes Agent** on both **NixOS (`tonelico-nix`)** and **Windows (SoftFac v2)**.

> **Standing Boundary (`tonelico-nix`):** Never print or commit tokens/API keys from MCP configs (Rule 1). Claude (Tonelico — and **ONLY Claude**, not AGY, Hermes, Codex, or OpenCode) must never write, commit, push, or run commands inside `~/tonelico` or `Roshrak/*` repos.

## 1. AGY CLI (`agy` / `agy.exe`)

```bash
agy mcp add [flags] <name> -- <commandOrUrl> [args...]
# Example:
agy mcp add my-server -e FOO=bar -- /abs/path/to/server --mcp
```

### Pitfalls & Rules
1. **Strict flag ordering:** Every CLI flag (`-e`, `--env`, `-H`, `--header`, `-t`, `--type`) **MUST precede `<name>`**. Any flag placed after `<name>` is rejected by the CLI.
2. **Always include `--` separator** before the executable/arguments whenever any argument begins with `-` (e.g. `--mcp`).
3. **Config file:** Stored at `~/.gemini/config/mcp_config.json`.
4. **Verify:** Run `agy mcp list` and confirm the server reports `enabled`.

## 2. Antigravity Desktop IDE (Multi-Path Sync)

Antigravity Desktop (Electron/VS Code fork) manages MCP servers separately from AGY CLI.
- **Primary file:** `~/.antigravity/mcp_settings.json` (`mcpServers.<name>` with `command`, `args`, `disabled: false`, `alwaysAllow: []`).
- **Session/profile sync:** Mirror the same `mcpServers` entry to both paths so every Antigravity session/profile loads it:
  - `~/.gemini/antigravity/mcp_config.json`
  - `~/.gemini/antigravity-ide/mcp_config.json`

## 3. Claude Code CLI (`claude`)

```bash
claude mcp add --scope user <name> -- "<abs_path_to_executable_or_cmd>" [args...]
claude mcp list   # verify "✓ Connected"
```

### Windows `spawn npx ENOENT` / `EINVAL` Pitfall
- Third-party installer wizards (`npx <pkg> setup`, `<tool> mcp add --agent claude-code`) frequently call `spawn("npx", ...)` without `shell: true` or the `.cmd` suffix on Windows, failing with `MCP_ADD_FAILED: spawn npx ENOENT` or `EINVAL`.
- **Fix:** Skip the third-party wizard; register directly with `claude mcp add --scope user <name> -- "<full_path_to_wrapper.cmd_or_binary>" [args...]` and verify `claude mcp list` shows `✓ Connected`.
- **NixOS note:** Point to a stable path (`/home/aesc/.local/bin/...`, `/etc/profiles/per-user/aesc/bin/...`, or venv wrapper) rather than an ephemeral `/nix/store/...` hash that breaks after `nixos-rebuild` / GC.

## 4. OpenAI Codex CLI (`codex` / `codex.exe`)

Add a `[mcp_servers.<name>]` block to `~/.codex/config.toml`:

```toml
[mcp_servers.<name>]
command = "/abs/path/to/bin"   # or "node" on Windows
args = ["/abs/path/to/server.js"]
startup_timeout_sec = 30
```

- On Windows, use forward slashes (`/`) or escaped backslashes (`\\`) inside TOML strings.
- Restart Codex CLI / start a fresh session to load changes.

## 5. Hermes Agent (`hermes` / `hermes.cmd`)

```bash
# Non-TTY safe registration:
echo y | hermes mcp add <name> --command <abs_command> --args <arg1> <arg2>
hermes mcp list   # verify "✓ enabled"
```

### Pitfalls & NixOS Live Invariants
1. **Protected `config.yaml`:** Hermes blocks direct agent overwrites of its own `config.yaml` (`Refusing to write to Hermes config file`). Always use `hermes mcp add` / `hermes config set`.
2. **Non-TTY interactive prompt cancellation:** `hermes mcp add` prompts `Enable all N tools? [Y/n/select]:` and immediately aborts (`Cancelled`) in non-TTY shells. Pipe `echo y |` in scripts/tool calls.
3. **`tonelico-nix` lazy-loading RAM invariant:** Keep registered local MCP servers configured with `lazy: true` and `idle_timeout_seconds: 120` (matching live `~/.hermes/config.yaml`) so idle servers consume near-zero RAM. Verify with `hermes mcp list`.

## 6. Shared Global Skills Directory (`~/.agents/skills/`)

- Both AGY CLI and Antigravity Agent automatically scan `~/.agents/skills/` (`C:\Users\<user>\.agents\skills\` on Windows, `/home/aesc/.agents/skills/` on Linux).
- Use framework sync commands (`<tool-cli> skills add`) when available instead of ad-hoc manual copies, and verify no duplicate/conflicting skill names shadow live `~/.hermes/skills/`.
