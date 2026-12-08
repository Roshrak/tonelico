---
name: claude-cli-hardening-and-agy-ops
description: "Use when optimizing, wiring, or hard-guarding Claude Code."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [claude-code, agy-control, mcp, hooks, security, nixos, optimization]
    related_skills: [claude-code, antigravity-cli, nixos-wayland-session-management]
---

# Claude Code CLI Optimization, AGY Integration & Hard Guardrails

Procedure for optimizing the local Claude Code CLI (`~/.claude/` + `~/.claude.json`) on NixOS, maximizing `agy-control-mcp` delegation to conserve Claude quota, and enforcing unbypassable repo/GitHub write protections.

## When to Use
- Installing or tuning MCP servers, plugins, hooks, slash commands, or NixOS CLI/LSP optimizers for local Claude Code CLI (`~/.claude/`).
- Enforcing `agy-control-mcp` offloading (blocking unnecessary native `Explore` subagents or heavy review plugins).
- Hardcoding repository or GitHub write/commit/push protections into Claude Code that still hold under `bypassPermissions`.

## Procedure

### 1. Provision NixOS CLI Optimizers & LSP Backends
1. Declare language servers and CLI optimizers in the user's NixOS package module (`rtk`, `ast-grep`, `uv`, `ruff`, `nixd`, `pyright`, `typescript-language-server`, `lua-language-server`) and rebuild so binaries live cleanly in `/run/current-system/sw/bin`.
   - **Pitfall:** Always invoke `ast-grep` by its full binary name in hooks, skills, and prompts — on NixOS/Linux, `sg` resolves to the shadow `newgrp` command (`exit` / group switch failure).

### 2. Wire MCP Servers & Selective Plugins (`~/.claude.json` & `settings.json`)
1. Register user-scoped MCP servers via `claude mcp add -s user`:
   - `agy-control`: point to the local runner wrapper with an isolated client flag (`--client claude`, isolated state under `~/.local/state/agy-control-mcp-claude`).
   - `context7`, `serena` (`uvx --from git+https://github.com/oraios/serena ... --project-from-cwd --open-web-dashboard false --enable-gui-log-window false`), `craft-anything` (local binary), and `playwright` (`--executable-path /run/current-system/sw/bin/chromium --headless` on NixOS so Playwright reuses the system Chromium instead of downloading unpatched binaries).
2. Enable token/cache efficiency env vars in `~/.claude/settings.json`:
   - `ENABLE_TOOL_SEARCH=true` (defers large MCP tool schemas until needed), `ENABLE_PROMPT_CACHING_1H=1`, `MAX_MCP_OUTPUT_TOKENS=40000`, `CLAUDE_CODE_NO_FLICKER=1`, `CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR=1`, `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`.
3. Install workflow and LSP plugins (`superpowers`, `code-simplifier`, `claude-md-management`, `hookify`, `session-report`, `pyright-lsp`, `typescript-lsp`, `lua-lsp`), and avoid or uninstall quota-heavy automatic subagent plugins (`pr-review-toolkit`, `security-guidance`) in favor of `agy-control` review workflows.

### 3. Enforce AGY-First Delegation & Post-Edit Lint Hooks (`~/.claude/hooks/`)
1. Wire hook lifecycle scripts in `~/.claude/settings.json`:
   - `SessionStart`: inject active optimizer availability, `agy-control` status, and repo guardrails into session context.
   - `UserPromptSubmit`: nudge multi-file exploration, codebase audits, reviews, and bounded implementations toward `mcp__agy-control__agy_workflow_start` / `agy_delegate`.
   - `PreToolUse` (`Bash`): run `rtk hook claude` to compact verbose CLI outputs.
   - `PreToolUse` (`Agent`): block unnecessary native `Explore` subagents when a task can run through `mcp__agy-control__agy_workflow_start` (`kind="research"`/`"analysis"`), saving Claude Pro quota.
   - `PostToolUse` (`Edit|Write|MultiEdit`): run lightweight linters (`ruff check --no-fix --output-format concise` for `.py`, `nix-instantiate --parse` for `.nix`) and surface violations directly back to Claude.
     - **Pitfall:** Never append `|| true` inside command substitution when capturing `ruff` output (`err=$(ruff ... || true)` hides non-zero failure state and makes exit-code gates pass silently); capture status via `out=$(ruff ... 2>&1) || err="$out"`.
   - `PreCompact`: preserve AGY delegation rules, active `workflow_id`/`run_id` pointers, and repo protection invariants across compaction.
2. Add custom slash commands under `~/.claude/commands/` (`/agy`, `/agy-review`, `/token-audit`) and natural-language skills under `~/.claude/skills/`.

### 4. Default Model/Effort Synchronization & Multi-Agent Delegation
1. When changing Claude's standing default model or reasoning effort (currently **Sonnet High**: `sonnet` + `high`), update ALL entrypoints together so none drift:
   - `~/.claude/settings.json`: set top-level `"model": "sonnet"`, `"effortLevel": "high"`, and `"modelSettings": {"claude-sonnet-5-5": {"effortLevel": "high"}}`.
   - `claude-telegram-bridge`: update `DEFAULT_CLAUDE_MODEL`/`DEFAULT_CLAUDE_EFFORT` in `/home/aesc/tonelico/nixos/home/files/bin/claude-telegram-bridge` AND persisted `~/.claude/telegram-bridge/state.json`. Unlink `~/.local/bin/claude-telegram-bridge` (`rm -f`) before copying over it — Home Manager symlinks it into the read-only Nix store — then restart `claude-telegram-bridge.service`.
   - `~/discord-coop`: configure `claude_model`/`claude_effort` defaults in `coop/config.py` (`COOP_CLAUDE_MODEL`/`COOP_CLAUDE_EFFORT`) and pass `--model`/`--effort` via `coop/runners.py`.
     - **Pitfall:** Before adding optional keyword arguments (`model`, `effort`) to a runner call site inside an orchestrator like `TaskEngine`, inspect the test suite for hand-rolled fake runners or check `inspect.signature(runner)` before forwarding — rigid test doubles fail with `TypeError` or exact-argv mismatches if new CLI flags are injected unconditionally when unset.
2. Keep Claude-to-Morgan (Hermes) workload-splitting rules aligned in `~/.claude/CLAUDE.md` and `~/discord-coop/coop/prompts/tonelico_lead.md`:
   - Assign `hydrogen` (`gemini-4-hydrogen-high`) for routine edits, single-file updates, configs, lookups, tests, docs, and quick checks.
   - Assign `neon` (`gemini-4-neon-high`) for complex multi-file implementation, deep debugging/root-cause analysis, architecture/refactors, parallel load balancing against Hydrogen, 2nd-failure escalation, and whenever the user asks for Neon.
   - Reserve `argon` strictly for explicit user requests; never select it automatically.

### 5. Hardcode GitHub & Local Repo Protection (Claude-Only; Works Under `bypassPermissions`)
When the user requires Claude (and **ONLY Claude** — standalone AGY, Hermes, Codex, and OpenCode remain unrestricted) never to touch their GitHub repositories (local clones or remote GitHub):
1. **Declarative `permissions.deny` in `~/.claude/settings.json`** (enforced even when `defaultMode` is `bypassPermissions`):
   - Use the `//` prefix for absolute filesystem paths (`Edit(//abs/path/to/repo/**)`, `Write(//abs/path/to/repo/**)`, `MultiEdit(//abs/path/to/repo/**)`, `NotebookEdit(//abs/path/to/repo/**)`) — a single `/` resolves relative to the settings directory and silently misses absolute targets.
   - Deny obvious remote shell patterns (`Bash(gh *)`, `Bash(git push*)`, `Bash(*git remote add*)`, `Bash(*git remote set-url*)`, `Bash(*github.com/<owner>*)`).
2. **Unconditional `PreToolUse` Guardrail Hook (`~/.claude/hooks/protect-github-repos.py`)**:
   - Register with **no `matcher`** so it intercepts every tool call across both the main session and subagents, returning JSON `hookSpecificOutput.permissionDecision = "deny"`.
   - Combine hardcoded protected clone paths with runtime `git remote -v` inspection of target directories so newly cloned repos for the same GitHub owner are also blocked automatically.
   - Block all bypass vectors:
     - `Edit`/`Write`/`MultiEdit`/`NotebookEdit` resolving into protected clones.
     - `Bash`: all `gh` invocations (including `sudo`, `xargs`, `env`, subshells, and full paths), all `git push` / `git remote` mutations globally, mutating `api.github.com` HTTP requests, and any mutating `git` subcommand (`commit`, `add`, `rm`, `reset`, `checkout`, `switch`, `merge`, `rebase`, `branch`, `stash`, `clean`, `pull`, `fetch`, `apply`) or file write (`rm`, `mv`, `cp`, `tee`, `sed -i`, `>`, `python -c`, `ast-grep -U`) targeting protected repos (including via `cd` or `git -C`).
     - `mcp__agy-control__*`: block `agy_delegate`, `agy_follow_up`, implementation `agy_workflow_start` targeting protected repos, AND block `agy_apply` by resolving the `run_id` against `~/.local/state/agy-control-mcp-claude` metadata (`agy_apply` input carries `run_id` without `repo_root`).
     - Mutating `mcp__serena__*` tools when active project `cwd` or target path falls inside a protected repo.
3. Update `~/.claude/CLAUDE.md` and `pre-compact-agy.sh` so no standing instruction encourages editing or committing to the protected repository.

### 6. Verify End-to-End & Check Live Pro Quota
1. Run health checks and a live model/effort smoke test:
   ```bash
   DOCTOR_CLIENTS=claude node /home/aesc/agy-control-mcp/scripts/doctor-agy.mjs
   claude doctor
   claude mcp list
   claude plugin list
   claude -p --model sonnet --effort high --output-format json "Reply with just OK"
   ```
2. Query live Claude Pro session (`five_hour`) and weekly (`seven_day`) utilization non-interactively instead of launching the `/usage` TUI or probing proxy endpoints:
   - Read `claudeAiOauth.accessToken` from `~/.claude/.credentials.json` in memory (never print tokens).
   - Call `GET https://api.anthropic.com/api/oauth/usage` with headers `Authorization: Bearer <token>` and `anthropic-beta: oauth-2025-04-20`.
   - Parse `five_hour.utilization` / `resets_at` and `seven_day.utilization` / `resets_at`, converting the UTC ISO timestamps to local host time (`datetime.fromisoformat(...).astimezone()`).
3. Unit-test every hook with synthetic `PreToolUse`/`PostToolUse` JSON payloads (asserting both deny and benign allow cases), then run a live `claude -p` smoke check verifying both MCP tool invocation (`mcp__agy-control__agy_status`) and that a blocked command (`gh repo list`) is recorded in `permission_denials` without executing.
