# Full-System LLM Client & Fallback Inventory

Use this map when auditing live models/fallbacks across all tools on the machine or when fanning out a model-layout change. Inspect live files and running units rather than assuming docs or memory match; always redact API keys/tokens before printing output.

## Inspection Order

1. Check active user services and timers first so no background LLM consumer is missed:
   `systemctl --user list-units --type=service --type=timer --all --no-pager`
   Use `systemctl --user cat <unit>` on active bridges/services to catch systemd drop-in overrides (`ExecStart=`).
2. Check each component below and flag drift against the standing routing policy.

## Component Map

| Component | Live Config / Source | Keys / Symbols to Check | Notes |
| --- | --- | --- | --- |
| **AIStudio2API (`:2048`)** | `~/aistudio2api/.env`, `~/.local/bin/argon-quota-router.py`, `aistudio2api.service` | `MODEL_MAPPING`, `build_aistudio_model_mapping()` | Maps requested effort suffixes to upstream `(xhigh|high|medium|low)` targets. |
| **AGY Gateway / Local Bridge** | `~/.config/environment.d/20-agy-gateway.conf`, `~/.hermes/agy_bridge.py`, `agy-bridge.service` | `GOOGLE_GEMINI_BASE_URL`, `DEFAULT_MODEL`, `MODEL_IDS` | `agy-bridge.service` (`:8765`) is a local OpenAI adapter wrapping `agy`. |
| **Hermes (CLI, TG, DC) & Cron** | `~/.hermes/config.yaml`, `~/.hermes/cron/jobs.json`, `~/.hermes/sessions/sessions.json`, `~/.hermes/plugins/instant-model-control/__init__.py` | `model.{provider,default,aliases}`, `providers.<name>.api`, `fallback_providers`, `agent.{reasoning_effort,reasoning_overrides,api_max_retries,local_stream_stale_timeout}`, `cron.{model,model_provider,fallback_providers}`, `jobs[].{model,provider}` | Run `hermes fallback list`. Use `hermes config set --force` for `cron.fallback_providers`. `sessions.json` maps `agent:...` keys directly at top level (not nested under `"sessions"`). Keep `instant-model-control` alias maps synced with `config.yaml`. |
| **AGY Control MCP** | `~/agy-control-mcp/src/modelPolicy.ts`, `~/agy-control-mcp/src/studyRunner.ts` | `CLAUDE_CHAIN`, `OPUS_CHAIN`, `MANUAL_ONLY_MODEL_IDS`, `candidateChainForClient()`, `resolveDefaultWorkerModel()` | Call `mcp__agy_control__agy_capabilities` to verify live `model_policy` for the active client; check `~/.claude.json`, `~/.codex/config.toml`, `~/.config/opencode/opencode.json`, and `~/.hermes/config.yaml` for `--client <name>` wiring. |
| **AGY CLI (standalone)** | `~/.local/bin/agy` | `normalize_args()` default model, `STANDALONE_CASCADE`, `RESPONSE_IDLE_TIMEOUT` | Cascade runs only on non-TTY / `-p` calls without `AGY_CONTROL_CLIENT` or `AGY_CONTROL_NO_CASCADE=1`. |
| **Claude Code & TG Bridge** | `~/.claude/settings.json`, `~/.claude.json`, `~/.claude/telegram-bridge/state.json`, `claude-telegram-bridge.service` | `model`, `effortLevel`, `modelSettings`, `env.ANTHROPIC_BASE_URL`, `state.json` `{model, effort}` | Telegram bridge stores live `/model` & `/effort` overrides in `state.json`; check `systemctl --user cat claude-telegram-bridge.service` for active script path. |
| **Discord Co-op (Tonelico + Morgan)** | `~/discord-coop/coop/{config.py,general.py,lifecycle.py,runners.py}`, `~/discord-coop/.env`, `claude-discord-coop.service` | `COOP_CLAUDE_MODEL` / `COOP_CLAUDE_EFFORT` (Tonelico); `GUEST_MODEL`, `OWNER_MODEL`, `DEFAULT_MORGAN_MODEL` (Morgan) | Morgan passes `-m <alias>` to `hermes chat`, inheriting Hermes aliases and fallback chain. |
| **Codex CLI** | `~/.codex/config.toml` | `model_provider`, `model`, `model_reasoning_effort`, `[mcp_servers.agy-control]` | Delegates bounded tasks via `agy-control --client codex`. |
| **OpenCode** | `~/.config/opencode/opencode.json` | `model`, `provider.{agy-gateway,aistudio2api}.models`, `mcp.agy-control` | Contains inline `apiKey` fields — redact when printing. |
| **CFUK / Minecraft Helpers** | `~/.local/bin/cfuk_memory_sync.py`, `~/.local/bin/cfuk_web_archive_sync.py`, `~/.local/bin/mc_chat_responder.py`, `~/.local/bin/cfuk_hermes_brain.py`, `cfuk-memory-sync.timer` | Endpoint tuples in `cfuk_memory_sync.py` & `_load_proxy_endpoints()` in `cfuk_web_archive_sync.py`, `FAST_BRIDGE_ENDPOINTS`, `req_model` / `req_provider` / `fb_chain` | Check `ls -l` for `/nix/store` Home-Manager symlinks before editing. MC responder/brain default to `gemini-4-hydrogen-low` (`agy-gateway` -> `aistudio2api`) with `gemini-4-neon-low` fallback; raw `urllib` calls to `agy-gateway` require a custom `User-Agent` header. |
| **Fast Chat MCP, OCR & AGY TG Bot** | `~/.local/lib/fast_chat_mcp.py`, `~/.local/lib/parallel_ops_mcp.py`, `~/.local/lib/vn_ocr.py`, `~/.local/bin/agy_telegram_bot.py` | `FAST_ENDPOINTS`, OCR `endpoints`, `--model` flag | Mirror edits to `~/tonelico/agents/softfac/lib/fast_chat_mcp.py` and `~/tonelico/agents/bin/agy_telegram_bot.py`. Always point `agy-gateway` calls at `https://agy.hh18.dpdns.org/v1/chat/completions` with a custom `User-Agent` header (never stopped `:8045`). |
| **Craft Anything** | `~/.config/craft-anything/config.toml` | `[ai].fallback_chain`, `[[ai.backends]]`, `[ai.roles]` | Contains inline `api_key` fields — redact when printing. |
| **Software Factory v2** | `~/.local/lib/hermes_factory_v2.py` | `DEFAULT_PLANNER_MODEL`, `DEFAULT_SOL_MODEL`, `DEFAULT_REVIEWER_MODEL`, `DEFAULT_BUILDER_MODEL` | On-demand CLI (`~/.local/bin/hermes-code-factory-v2`). |
