# AGY Control & Optimization Stack

AGY Control is configured as the user-scoped `agy-control` MCP server and is
available across projects. In Claude Code sessions, Claude is the commander:
keep architecture, important judgment, integration, and final decisions with
Claude. AGY tools may describe their commander generically (or as Codex); in a
Claude Code session the commander is Claude.

Claude uses `/home/aesc/.local/state/agy-control-mcp-claude` for AGY job state.
Keep this root separate from other clients' AGY state: server startup recovers
persisted jobs and workflows, so sharing a root can interfere with another live
client. Each client is registered through `scripts/agy-control-mcp --client <name>`
(see the repo README).

## 0. Claude Default Model & Model Layout (since 2026-11-26)
- **Default Claude version (Tonelico & Telegram bridge)**: **Sonnet High** (`--model sonnet --effort high` / `claude-sonnet-5-5` with `effortLevel: "high"`).
- **Morgan / Hermes (CLI, Telegram, Discord)**: **no workload split**. Always use `neon`; backups apply only when it runs out or fails. `hydrogen` is only that automatic backup or Roshrak's explicit request. Global reasoning effort is `high` with per-model overrides (600s silence limit so long xHigh thinking is not killed at 120s). Order:
  1. Neon xHigh, AIStudio (static setting chosen once on 2026-11-26; never probed at runtime)
  2. Neon xHigh, Antigravity
  3. Hydrogen High, AIStudio
  4. Hydrogen xHigh, Antigravity
  5. 3.8 Flash High, AIStudio
  6. 3.8 Flash High, Antigravity (last-resort lifeline)
- **Hermes cron jobs**: keep jobs unpinned; cron-only fallback uses Hydrogen Medium (AIStudio, then Antigravity), then 3.8 Flash High (AIStudio, then Antigravity).
- **Discord co-op**: Morgan defaults to `neon` everywhere.
- Every other Neon or Hydrogen call through Antigravity Tools uses **xHigh**.
- **`argon` (`gemini-4-argon-high`)**: strictly explicit-only when Roshrak asks for Argon — never select automatically.
- CFUK work stays on Neon or Argon by choice (#rules rule 19); Hydrogen only as the automatic backup.
- **AGY Control routing is per client**: see section 2.

## 1. AGY-First Delegation Doctrine (Maximize Utilization)
Treat **`mcp__agy-control__*`** as Claude's primary worker & execution pool to
conserve Anthropic Pro quota and keep Claude's context compact:

- Call `mcp__agy-control__agy_capabilities` or `mcp__agy-control__agy_status`
  once per session before routing work. Use the exact `mcp__agy-control__*` tool names.
- **Codebase exploration, audits, or reading >3 files**: use
  `agy_workflow_start` (`kind="research"` or `"analysis"`, `tier="fast"`)
  instead of spawning Claude's native `Explore` subagent or reading dozens of
  files directly into Claude's context.
- **Parallel code review, validation, debugging, test planning**: use
  `agy_workflow_start` with 2–4 scoped tasks (`max_parallel=3`, `tier="auto"` or
  `"reasoning"`).
- **Bounded implementation / refactoring / test authoring**: use `agy_delegate`
  (or `agy_workflow_start` DAG) with explicit `allowed_paths`, `forbidden_paths`,
  `success_criteria`, and `test_command`. Use `workspace_mode="auto"` (supports
  snapshot isolation on dirty working trees) and `delegation_mode="automatic"`
  on clean committed repositories with deterministic tests.
- **Large documents (PDF/DOCX/XLSX/audio/video/study sets)**: use
  `agy_document_ingest` -> `agy_scope_create` -> `agy_evidence_search` ->
  `agy_document_delegate`.
- **Keep directly in Claude ONLY**: architecture & integration judgment,
  trivial edits (<20 lines) to 1–2 already-open files, shell/git/NixOS/system
  commands (`nixos-rebuild`, `git commit`, `systemctl`), destructive actions,
  or tasks requiring network/Claude-only tools.
- Give every worker a tightly scoped objective, repository root, `allowed_paths`,
  `forbidden_paths`, and explicit `success_criteria`. Keep credentials and
  unrelated user files outside worker scope.
- Let workflows manage dependencies, scheduling, retries, context handoff,
  progress, and cancellation. Continue useful commander work while workers run,
  then inspect wait/status/report results and complete diffs.
- **Standing `agy_apply` approval (2026-10-13)**: Claude may call `agy_apply`
  without asking once the full review passes: run is `ready_for_review` with
  every gate passing; the whole diff was read (every page) and each objective
  case is matched; every changed path is inside `allowed_paths` (pass
  `allow_protected` only when the objective names those files); `test_command`
  runs real project tests and passes; repository `HEAD` has not moved; the run
  came from this task. If any check fails, do not apply — follow up, discard,
  or fix directly. Report the applied run ID and verified test results.
- Distinguish intended actions, command results, and independently verified
  outcomes. Report completion only after a fresh observation verifies it.

## 2. Installed Optimization Tools, MCPs & Plugins
- **MCPs** (`ENABLE_TOOL_SEARCH=true` keeps schemas lazy):
  - `agy-control`: Primary parallel analysis, validation, document, and patch worker engine; use it to its maximum capability. Routing is **per client**, same for every tier, **Antigravity Tools pool only** (never the `aistudio--` ids), with 600s silent-response timeouts so long xHigh thinking is not killed at 120s. From **Claude**: `gemini-4-neon-xhigh`, then `gemini-4-hydrogen-xhigh`. From **Hermes**: newest Claude Opus High (currently `claude-opus-5-5-high`), then `claude-opus-4-6-thinking`. Other clients (Codex, OpenCode, default): `claude-opus-5-5-high`, then `claude-opus-4-6-thinking`. If a client's allowed models are unavailable the task stops and Roshrak is told. Source of truth: `~/agy-control-mcp/src/modelPolicy.ts`; a session started before a routing change keeps the old routing until restarted.
  - `context7`: Live, version-accurate library/framework docs (`resolve-library-id` -> `query-docs`) — use instead of guessing APIs.
  - `serena`: Semantic symbol search & body edits (`find_symbol`, `find_referencing_symbols`) on large codebases.
  - `craft-anything`: Shipped-software, binary, APK, web, and cleanroom investigation (`core_session_show` -> `enable_toolset`).
- **CLI & LSP Stack**:
  - `rtk`: Transparent `PreToolUse` Bash output proxy (60–90% token reduction; `rtk gain` for stats).
  - `ast-grep`: Structural AST search & multi-file refactor. **Always run `ast-grep` by full name** (`sg` on NixOS is `/run/wrappers/bin/sg` shadow `newgrp`).
  - `ruff`, `nixd`, `pyright-lsp`, `typescript-lsp`, `lua-lsp`: Native LSP code intelligence + `PostToolUse` checks on `.py`, `.nix`, `.js/.mjs`, `.sh`.
- **Slash Commands & Plugins**:
  - `/agy <task>`, `/agy-review [scope]`, `/token-audit`, plus `superpowers`, `code-simplifier`, `claude-md-management`, `session-report`, and `hookify`.

## 2b. Computer & Browser Use Toolkit (`~/computer-use`, since 2026-11-19)
- For ANY computer/browser/desktop task use `~/computer-use/bin/cu <browser|desktop|playbook|ladder|runjob|gate>`
  (read `~/computer-use/README.md`). **Agents use Chromium** (`cu browser`, default `--engine chromium`: headless,
  CDP on 127.0.0.1:28292, own profile `~/computer-use/chromium-profile` with Roshrak's LibreWolf logins imported via
  `cu login-import`; see `LOGINS.md` for which sites still need a manual login). **Roshrak's own browser stays LibreWolf**
  (`app_id=librewolf`); never touch his main profile. `--engine librewolf` is only a fallback. There is no Playwright MCP.
  Music/video: `cu playbook media play|switch|pause|stop <url>` (headed, audible Chromium; `playerctl` verifies).
  `cu desktop` is the compositor-agnostic window/screenshot/input layer (works on sway, niri, hyprland, umbriel; ~50ms).
- Order: direct URL/CLI -> CLI/D-Bus -> DOM (`cu browser`) -> screenshot+input (`cu desktop`, local OCR) -> ask Roshrak.
  Never say a task is impossible until `cu ladder report` shows every layer tried. Run long jobs with `cu runjob`.
- Destructive clicks are held by `cu gate` until Roshrak approves. Non-GitHub rule blockers: ask Roshrak for a one-shot
  OK (`~/computer-use/OVERRIDE.md`). The GitHub/Roshrak repo rule above is never overridden.

## 3. Hardcoded GitHub Repo Protection & Security Rules
- **NEVER touch your GitHub repositories**:
  - Do **NOT** edit, write, delete, stage, commit, checkout, reset, stash, push, or run AGY `agy_delegate`/`agy_apply`/implementation tasks on `/home/aesc/tonelico` (`github.com/Roshrak/tonelico.git`) or any local/remote `Roshrak/*` repository.
  - Do **NOT** run `gh` CLI commands, `git push`, `git remote` mutations, or mutating `api.github.com` requests.
  - Both `permissions.deny` in `~/.claude/settings.json` and the `PreToolUse` hook `~/.claude/hooks/protect-github-repos.py` enforce this rule even under `bypassPermissions`.
- Never disclose credentials, API keys, OAuth tokens, or proxy passwords from `~/.hermes/`, `~/.antigravity_tools/`, `~/.claude/`, or `~/aistudio2api/`.
