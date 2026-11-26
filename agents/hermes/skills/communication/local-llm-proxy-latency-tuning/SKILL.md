---
name: local-llm-proxy-latency-tuning
description: "Use when tuning local LLM proxies, 429s, or WARP exits."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [latency, aistudio2api, agy-rotator, fast-chat, gemini, inference, proxy]
---

# Local LLM Proxy & Chat Latency Tuning

## When to Use
- Interactive Hermes CLI or Gateway chat turns take >5–10 seconds to respond.
- Auditing `aistudio2api` (`127.0.0.1:2048`) or `antigravity-manager` (`127.0.0.1:8045`) accounts to see which accounts hit quota/rate limits (HTTP 429) and which still have quota.
- Inspecting, provisioning, or auditing per-account Cloudflare WARP proxy exits (`warp-multi-proxy.service` user unit on `127.0.0.1:14001..14028`).
- Background chat responders (`mc-chat-responder.service`, `fast-chat-mcp`, Telegram/Discord bridges) exhibit multi-second lag or empty responses.
- Routing or benchmarking across the local inference proxy stack:
  - `127.0.0.1:2048` (`aistudio2api.service` — Camoufox/SpiderMonkey adapter for Google AI Studio).
  - `127.0.0.1:8045` (`antigravity-manager` rootless Docker proxy — direct HTTP API pool).

## Procedure

### 1. Diagnose Interactive Hermes Chat Latency (`aistudio2api` on Port 2048)
1. Inspect recent request telemetry in the `aistudio2api` journal:
   ```bash
   journalctl --user -u aistudio2api -n 25 --no-pager | grep -E 'request\.finished|request\.progress'
   ```
   Check four fields on `request.finished` events:
   - `source`: Which Google account handled the turn. If `source` changes on every consecutive turn, `routing_strategy` is set to `round-robin`, which invalidates Google's server-side prompt cache (`cached_tokens`) on every message.
   - `queue_ms`: Time spent waiting for a Camoufox WAA browser worker rebuild or account switch after an HTTP 429 cooldown.
   - `parameters.thinking`: Thinking budget applied (`low`, `medium`, `high`, `xhigh`).
   - `first_event_ms`: Time to first streamed token.

2. Audit per-account quota and HTTP 429 cooldown state across `aistudio2api`:
   - Query `GET http://127.0.0.1:2048/api/accounts` (for `id`, `benefit_tier`, `state`, and `models`) and `GET http://127.0.0.1:2048/api/cooldowns` (or `/home/aesc/aistudio2api/auth/<email>/runtime-state.json`) for active cooldown entries.
   - Parse `/home/aesc/aistudio2api/runtime/logs/aistudio2api.log` by `source` (`<email>`) for `429` / `账号冷却` / `Account cooldown` (`resume=`) and `request.finished` events since the last daily quota reset (`15:00 +07:00` / `08:00 UTC`) to classify each account into:
     1. Actively serving or clean (no 429 since last 15:00 +07:00 reset).
     2. Actively in `/api/cooldowns`.
     3. Rate-limited upstream (`HTTP 429` logged with `resume=` still in the future) whose local cooldown tag was wiped by a service restart, auth backup restore, or manual clear.

3. Switch `aistudio2api` to sticky `fill-first` routing, `auto` first-event hedging, and SpiderMonkey WAA backend (both persistently in `/home/aesc/aistudio2api/.env` and live via `PUT /api/config`):
   - Update `/home/aesc/aistudio2api/.env`:
     - `ROUTING_STRATEGY=fill-first`
     - `FIRST_EVENT_HEDGE=auto`
     - `WAA_BACKEND=spidermonkey` (in-process engine saving ~400–600MB RAM per account vs browser workers)
     - `UPSTREAM_CHANNELS=playground` (bypasses deprecated build channel)
     - `WARM_WORKER_LIMIT=2`, `MAX_ACTIVE_WORKERS=4`, `WARM_STARTUP_CONCURRENCY=2`, `PER_ACCOUNT_CONCURRENCY=4`, `REQUEST_BODY_LOG=false`, `LOG_MAX_TOTAL_MB=50` (with `fill-first` routing only 1–2 workers are active at a time; capping warm/active SpiderMonkey workers at 2/4 and setting `GOGC=50` + `GOMEMLIMIT=256MiB` in `aistudio2api.service` keeps RSS around ~200 MB instead of 600–893 MB)
   - When configuring `PROXY_API_KEY` on `aistudio2api`, synchronize all calling clients (`~/.hermes/config.yaml`, `~/.local/bin/agy`, `~/.local/lib/fast_chat_mcp.py`) with matching tokens.
   - Apply live without restarting Camoufox workers by fetching the full config object from `GET http://127.0.0.1:2048/api/config` (using HTTP Basic Auth with `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `/home/aesc/aistudio2api/.env`), setting `"routing_strategy": "fill-first"` and `"first_event_hedge": "auto"`, and sending the complete modified JSON object back via `PUT http://127.0.0.1:2048/api/config`.

4. Enforce Primary AIStudio Hydrogen XHigh & the 5-Step High Fallback Cascade:
   - Keep `aistudio2api` (`http://127.0.0.1:2048/v1`) with `gemini-4-hydrogen-xhigh` as the primary default in `~/.hermes/config.yaml`, `~/.local/bin/mc_chat_responder.py`, and `~/.local/lib/fast_chat_mcp.py` (`gemini-4-hydrogen-high` via `~/.local/bin/agy` for `agy-control-mcp` `fast` tier). Reserve `gemini-4-argon-high` strictly for explicit user requests; do not put Argon in the automatic fallback sequence.
   - When primary Hydrogen on `:2048` runs out or fails, cascade through `fallback_providers` in strict order:
     1. `gemini-4-hydrogen-xhigh` via `antigravity-manager` (`http://127.0.0.1:8045/v1`; `-high` for AGY)
     2. `gemini-4-neon-xhigh` via `aistudio2api` (`http://127.0.0.1:2048/v1`; `-high` for AGY)
     3. `gemini-4-neon-xhigh` via `antigravity-manager` (`http://127.0.0.1:8045/v1`; `-high` for AGY)
     4. `gemini-3.8-flash-high` via `aistudio2api` (`http://127.0.0.1:2048/v1`)
     5. `gemini-3.8-flash-high` via `antigravity-manager` (`http://127.0.0.1:8045/v1`)
   - Treat HTTP 429 on `aistudio2api` and `antigravity-manager` as model-scoped in `CredentialPoolModelCooldownMixin._is_model_scoped_failure` so rate-limiting one model never marks `gemini-3.8-flash-high` on the same provider as exhausted.
   - Hot-reload gateway plugins in-place without restarting `hermes-gateway.service` or interrupting active turns by calling `from gateway.control_socket import reload_gateway_plugins; reload_gateway_plugins(get_hermes_home())`.

5. Orchestrate Concurrent Gateway Orders (`parallel-orders` & `parallel-ops-mcp`):
   - Route follow-up messages that reply directly to a running task's prompt/progress bubble, start with `+ ` / `steer:` / `add:`, or begin with continuation phrases (`"also ..."`, `"and ..."`, `"make sure ..."`, `"don't forget ..."`, `"instead ..."`) into the active agent via `agent.steer(...)` rather than spawning a duplicate parallel worker; prefix with `// ` or `parallel:` to force a separate parallel worker.
   - Cap parallel worker history snapshots (`<=10` recent messages / `16k` chars) and assign an isolated `session_id` (`par_<HHMMSS>_<hex>`) per worker so concurrent tasks neither trigger context compaction locks nor collide on the shared persistent bash session.
   - Use `parallel-ops-mcp` (`~/.local/lib/parallel_ops_mcp.py`) tools (`parallel_list_active_orders`, `parallel_steer_order`, `parallel_cancel_order`, `parallel_batch_shell`, `parallel_argon_pool_status`) to inspect/steer active orders or run up to 16 isolated shell commands in parallel.

### 2. Diagnose & Tune Antigravity Manager (:8045) & Hermes Gateway Latency
1. Inspect `:8045` request latency, cache efficiency, and error retries directly from proxy telemetry before changing models:
   - Query `/home/aesc/.antigravity_tools/proxy_logs.db` (`SELECT status, duration, model, input_tokens, output_tokens, length(request_body) FROM request_logs ORDER BY timestamp DESC LIMIT 15`) and `docker logs antigravity-manager --tail 60` (`Stage`, `Cache-Opt`, `Error Response`).
   - Compare cold-cache vs. warm-cache turn durations on `100k+`-token histories: if consecutive turns hop accounts (`acc` changes) or jump from ~5–6s to >20s, KV cache is being invalidated between turns.
   - Check for enabled accounts returning `403 VALIDATION_REQUIRED` (`cloudcode-pa.googleapis.com`): each broken account in rotation wastes ~1.2s+ retrying before failing over until disabled.
2. Switch Antigravity Manager scheduling from `Balance` to `CacheFirst` (with `api_key` affinity):
   - In `/home/aesc/.antigravity_tools/gui_config.json`, set `proxy.scheduling.mode` to `"CacheFirst"` and `affinity_scope` to `"api_key"` (following the Section 6 Single-Account Sticky Waterfall rules — never use `affinity_scope: "session"`), then restart `antigravity-manager` (`docker restart antigravity-manager`).
   - Disable, re-authenticate, or verify any account failing with `403 VALIDATION_REQUIRED` (see `references/antigravity-manager-account-sync.md` Section 4) so rotation never stalls on an unverified account.
3. Trim outbound payload size without downgrading model quality:
   - Inspect `request_logs.request_body` sizes (`messages[0]` system prompt, `messages[1:]` history, and `tools` array) to verify fixed per-call overhead.
   - Enable deterministic proactive tool-output pruning (`compression.proactive_prune_tokens: 64000`, `compression.proactive_prune_min_result_chars: 8000`, `compression.proactive_prune_min_reclaim_tokens: 8192`, `compression.micro_compact: false` in `~/.hermes/config.yaml`) so stale 8 KB+ tool logs compact episodically instead of growing to `400 KB+` (which inflates TTFT and risks HTTP 500 stream drops), without breaking the prompt cache on every normal turn (`micro_compact: false`).
   - Prune unused `<available_skills>` entries and idle `mcp_servers` (whose deferred tools bloat `tool_search`'s schema on every turn).
4. Eliminate Telegram dual-stack IPv6 retry stalls:
   - Check `~/.hermes/logs/gateway.log` for `Sticky Telegram path ... failed; re-walking IPv4 literals` (`3–10s` stalls per message/edit).
   - Test `curl -4` vs `curl -6` against `https://api.telegram.org`; when IPv6 times out on the host or a single DoH IP stalls, pin fast verified IPv4 literals under `platforms.telegram.extra.fallback_ips` in `~/.hermes/config.yaml` (e.g. `["149.154.167.220", "149.154.167.99", "149.154.166.110"]`) so `TelegramFallbackTransport` stays off dual-stack IPv6 without sacrificing live `streaming` or `tool_progress`.
5. Apply reasoning-tier trade-offs only after zero-loss fixes:
   - Stepping `gemini-4-hydrogen-xhigh` down to `gemini-4-hydrogen-high` (`effort=high`) cuts latency ~25%, and lowering `agent.reasoning_effort` to `medium` cuts latency ~40%, at the cost of shallower reasoning.
   - Do NOT route multi-account Google OAuth pools (`aistudio2api`, `antigravity-manager`) through free Cloudflare WARP IPv6 proxies: AS13335 egress ranges are flagged as Anonymous Proxy/VPN, many `/128` exits still share `/64` prefixes, and browser/TLS device fingerprints remain identical on the same host.

### 3. Tune Sub-Second / Fast-Chat Responder Cascade (`fast-chat-mcp` & `mc-chat-responder`)
1. Use a 3-tier response hierarchy for real-time chat bots:
   - **Tier 1 (0ms Reflex)**: Match deterministic commands (`/tpaccept`, `/spawn`, `/home`, `/warp`, jump), frequent status questions (`where u`, `where is roshrak`, `who are you`, greetings), and server-specific FAQs in-process before any network call. Exclude interrogative phrases (`what warp`, `which warp`) from `/warp` command regexes so questions about warps do not trigger teleport commands.
   - **Tier 2 (0ms LRU Cache)**: Cache normalized `(sender, message)` or `(persona, message)` replies in memory with TTL expiration.
   - **Tier 3 (No-Compromise High LLM Cascade)**: Route to `http://127.0.0.1:2048/v1/chat/completions` (`gemini-4-hydrogen-xhigh`) → `http://127.0.0.1:8045/v1/chat/completions` (`gemini-4-hydrogen-xhigh`) → `http://127.0.0.1:2048/v1/chat/completions` (`gemini-4-neon-xhigh`) → `http://127.0.0.1:8045/v1/chat/completions` (`gemini-4-neon-xhigh`) → `http://127.0.0.1:2048/v1/chat/completions` (`gemini-3.8-flash-high`) → `http://127.0.0.1:8045/v1/chat/completions` (`gemini-3.8-flash-high`), with `max_tokens: 1024` and `timeout: 12`.
2. When deploying updates to `/home/aesc/.local/bin/mc_chat_responder.py`:
   - Edit the source of truth at `/home/aesc/tonelico/nixos/home/files/bin/mc_chat_responder.py`.
   - Unlink `/home/aesc/.local/bin/mc_chat_responder.py` (`rm -f`) before copying the updated script over, then `chmod +x` and run `systemctl --user restart mc-chat-responder.service`.
3. Verify end-to-end latency with `mcp__fast_chat_mcp__fast_chat_mc_responder_turbo(action="test_reply")` or `mcp__fast_chat_mcp__fast_chat_benchmark_endpoints`.

### 4. Provider Isolation, Proxy Topology & Antigravity-Manager Pool Synchronization
1. Keep only two LLM providers configured across Hermes (`~/.hermes/config.yaml`, `~/.hermes/auth.json`) and local coding clients (`~/.config/opencode/opencode.json`, `~/.local/bin/agy`, `~/.local/bin/argon-quota-router.py`, `~/.local/lib/fast_chat_mcp.py`, `~/.local/lib/parallel_ops_mcp.py`, `/etc/nixos/home/files/bin/mc_chat_responder.py`):
   - `aistudio2api` (`http://127.0.0.1:2048/v1` local or active host endpoint, key env `AISTUDIO2API_API_KEY`, primary model `gemini-4-hydrogen-xhigh`, `gemini-4-argon-high` strictly on hard/high-reasoning tasks or explicit request).
   - `antigravity-manager` (`http://127.0.0.1:8045/v1` local or active host endpoint, key env `AGY_ROTATOR_API_KEY`, default model `gemini-4-hydrogen-xhigh`, `transport: chat_completions`, `discover_models: true`).
2. When offloading `aistudio2api` and `antigravity-manager` to a remote host to save local RAM and CPU:
   - Point all local client scripts (`~/.hermes/config.yaml`, `~/.local/bin/agy`, `~/.local/bin/argon-quota-router.py`, `~/.local/lib/fast_chat_mcp.py`, `~/.local/lib/parallel_ops_mcp.py`, `~/.config/opencode/opencode.json`, `/etc/nixos/home/files/bin/mc_chat_responder.py`) and desktop UI launchers (`~/.local/bin/aistudio2api-ui`, `~/.local/bin/antigravity-manager`) to the active proxy host URLs (`:2048` and `:8045`).
   - Remove `systemctl --user start aistudio2api.service` from `~/.local/bin/aistudio2api-ui` and `docker compose -f /home/aesc/agm-docker/compose.yml up -d` from `~/.local/bin/antigravity-manager`, make `~/.local/bin/aistudio2api-watchdog` exit `0` immediately, and set `restart: "no"` in `/home/aesc/agm-docker/compose.yml` (`docker update --restart=no antigravity-manager`).
   - Move local unit files in `~/.config/systemd/user/` (`aistudio2api.service`, `aistudio2api-watchdog.{service,timer}`, `argon-quota-router.{service,timer}`) to `~/.local/share/hermes-memory-vault/disabled-systemd-units/` and mask `aistudio2api.service`, `aistudio2api-watchdog.{service,timer}`, `argon-quota-router.{service,timer}`, `agy-bridge.service`, and `docker.service` (`systemctl --user mask ...`).
   - Update `/etc/nixos/modules/home/services/agents.nix` (remove `Wants = [ "aistudio2api.service" ]` and `Install.WantedBy = [ "default.target" ]`) and `/etc/nixos/modules/features/docker.nix` (`systemd.user.services.docker.wantedBy = lib.mkForce [ ];`) so rebuilds do not re-enable startup units.
3. Do not retain third-party provider credentials (`gemini`, `openai-codex`, `copilot`, `openrouter`, `anthropic`, `aioffer`, `orcarouter`, `miraiapi`) or backup config files containing private API keys.
4. To suppress `copilot` from auto-seeding `gh auth token` into `~/.hermes/auth.json`, run `hermes auth remove copilot <id>` so `suppressed_sources.copilot` is recorded in `auth.json`.
5. To upgrade `antigravity-manager` (`https://github.com/lbjlaq/Antigravity-Manager.git`), headlessly link all `aistudio2api` Google accounts into `antigravity-manager` using their existing Camoufox `storage-state.json` cookies, or export a portable 400-day account pool bundle (`AI_Pool_Bundle_*_400d.zip`), follow `references/antigravity-manager-account-sync.md`. For `antigravity-manager` (`http://127.0.0.1:8045`), the web dashboard login password (`WEB_PASSWORD`) and `/api/*` bearer token live at `proxy.admin_password` in `/home/aesc/.antigravity_tools/gui_config.json` (and `/home/aesc/agm-docker/.env`), while `proxy.api_key` (`API_KEY`) is the client key for `/v1/*` inference endpoints.

### 6. Antigravity Tools (`:8045`) Single-Account Sticky Waterfall Anti-Ban Architecture (CRITICAL)
Google Cloud Code PA (`cloudcode-pa.googleapis.com`) enforces a Sybil/Pool anti-abuse detector when multiple accounts on the same IP interleave similar system prompts within seconds (`TOS_VIOLATION` 403 bans). Never use round-robin (`affinity_scope: "session"`, `max_spillover_accounts > 1`, or duplicate `priority: 1` across accounts) on `:8045`.

Always enforce the **Single-Account Sticky Waterfall** configuration in `/home/aesc/.antigravity_tools/`:
1. **Lock 1 Active Account at a Time (`gui_config.json` -> `proxy.scheduling`)**:
   ```json
   "scheduling": {
     "mode": "CacheFirst",
     "max_wait_seconds": 15,
     "request_429_grace_ms": 3000,
     "max_spillover_accounts": 1,
     "affinity_scope": "api_key"
   }
   ```
   - `affinity_scope: "api_key"` pins **all** requests sharing the proxy API key (Hermes, Claude Code, AGY CLI, sub-agents) to the single highest-priority active account regardless of prompt prefix hashes.
   - `max_wait_seconds: 15` + `request_429_grace_ms: 3000` waits in place on short RPM bursts instead of failing over to a second account on the same IP.
2. **Unique Waterfall Priorities (`1 → N`, never duplicate priority numbers)**:
   - **Tier 1 (`Priority 1 → 4`)**: Full 23-model catalog (`Argon 100% + Claude 5.5 100%`) — `tronghoang060204` (`#1`), `trong20042.com` (`#2`), `trong20041.com` (`#3`), `hyhd18022004` (`#4`).
   - **Tier 2 (`Priority 5 → 8`)**: Full 23-model catalog (`Argon 100% + Claude 5.5 11–55%`) — `roshrak0602` (`#5`), `hoanga4k48pbc` (`#6`), `kennethsebastian221194` (`#7`), `elgaz559680051` (`#8`).
   - **Tier 3 (`Priority 9 → 11` active, `12 → 26` reserve `proxy_disabled: true`)**: Legacy 9-model catalog (`Flash 3.8 100% + Claude 4.6 100%`) with all **18 canonical `protected_models`** locked (`claude-opus-5-5`, `claude-opus-5-5-{high,medium,low,thinking}`, `claude-sonnet-5-5`, `claude-sonnet-5-5-{high,medium,low,thinking}`, `gemini-4-argon`, `gemini-4-argon-{high,medium,low}`, `gemini-4-hydrogen`, `gemini-4-hydrogen-{high,medium,low}`).
3. **Hardware Fingerprint Isolation, Model Mapping & Background Request Suppression**:
   - Every account (`26/26`) in `/home/aesc/.antigravity_tools/accounts/*.json` must have a unique `device_profile` (`machine_id`, `mac_machine_id`, `dev_device_id`, `sqm_id`) and `device_history` entry.
   - Disable background warmup storms: `scheduled_warmup.enabled: false`, `startup_refresh: false`, `refresh_concurrency: 1`, `refresh_slide_delay_secs: 5.0`, `refresh_interval: 60`, `sync_interval: 30`, `quota_protection: { "enabled": true, "threshold_percentage": 10 }` (listing all 18 canonical IDs in `monitored_models`), `qos_auto_jail: false`, `prompt_rewrite.normalize_identity: false`, `update_settings.json` `update_channel: "stable"` (`auto_check: false`), and `proxy.custom_mapping["gemini-4-argon"] = "gemini-4-argon-high"`.
   - **Pitfall (`restore_quota_protection` Strips Missing Base Models on Startup)**: On startup (`v5.0.4-beta.13+`), `antigravity-tools`'s `restore_quota_protection` removes any ID from `account.protected_models` whose exact string is not present in `account.quota.models` at or below `threshold_percentage` — stripping `"gemini-4-argon"` and `"gemini-4-hydrogen"` (`18 -> 16`) if only suffixed variants exist. Seed `{"name": "gemini-4-argon", "percentage": 0, ...}` and `{"name": "gemini-4-hydrogen", "percentage": 0, ...}` stub entries inside `quota.models` on Tier 3 legacy accounts alongside all 18 IDs in `quota_protection.monitored_models`, restart `antigravity-manager`, and verify both `18/18` preserved locks and consecutive sticky `X-Account-Email` headers / `proxy_logs.db` rows across varied prompts.

## Pitfalls
- Send the full configuration object returned by `GET /api/config` when calling `PUT http://127.0.0.1:2048/api/config` — partial JSON payloads fail validation with HTTP 400.
- Synchronize client API keys whenever configuring `PROXY_API_KEY` on `aistudio2api` — update `~/.hermes/config.yaml` (`api_key`), `~/.local/bin/agy` (`GEMINI_API_KEY`), and `~/.local/lib/fast_chat_mcp.py` to match, and clear any stale `"last_status": "exhausted"` / `401` entry under `credential_pool["custom:aistudio2api"]` in `~/.hermes/auth.json` so Hermes does not skip the primary provider for a transient 401 recorded during key rotation.
- Route bare `gemini-3.8-flash` and `gemini-3.8-flash-low` aliases to `gemini-3.8-flash-high` in both `antigravity-manager` (`custom_mapping`) and `aistudio2api` (`MODEL_MAPPING`) so every `3.8-flash` invocation runs at `high` reasoning effort.
- Set `max_tokens >= 1024` and `timeout >= 12` when calling High-thinking models (`gemini-4-argon` on High or `gemini-3.8-flash-high`) and `continue` to the next fallback endpoint when `message.content` is empty (`""`) — smaller `max_tokens` budgets (`<=256`) get consumed entirely by internal thinking tokens, returning an empty `content` string and causing premature fallback.
- Route batch `input_audio` (`1MB+` MP3 chunks) multimodal jobs through `gemini-4-hydrogen-low` on `:2048` with `max_tokens >= 2400` rather than `gemini-3.8-flash-high` or `:8045` — high-thinking Flash queues for minutes during upstream `503` demand and consumes most of a `1200–1400`-token budget on internal reasoning, while `:8045` times out on large inline audio payloads. Also enforce an explicit wall-clock deadline around `urllib.request.urlopen(..., timeout=...)` for batch jobs because socket read timeouts only measure inactivity between packets, letting `aistudio2api` upstream retry loops hold a connection open for 10+ minutes before failing over.
- Avoid the deprecated `build` upstream channel in `aistudio2api`; set `UPSTREAM_CHANNELS=playground` to prevent timeouts and legacy schema deprecation errors.
- Set `WAA_BACKEND=spidermonkey` in `aistudio2api` to avoid heavy Camoufox browser processes and reclaim ~400–600MB RAM per account.
- Keep `aistudio2api-watchdog.timer` (every 30s) active and pin `Xvfb` at `~/.local/share/nix-roots/aistudio2api-xvfb` — if `aistudio2api` boots before DNS is ready or loses its internal generation worker (`Error 503: AIStudio2API 生成服务已停止`), the watchdog queries `GET http://127.0.0.1:2048/api/status` and triggers `POST http://127.0.0.1:2048/api/control/start` when `state == "STOPPED"`.
- Use strict line regex `re.sub(r"default:\s*gemini-4-argon[^\n]*", ...)` rather than substring `.replace("default: gemini-4-argon", ...)` when automated scripts update Hermes `config.yaml` — prefix matching against `"default: gemini-4-argon"` matches inside already-suffixed lines (`default: gemini-4-argon-low`), continually appending `-low-low-low...` on every run and corrupting the config until requests 404.
- Route desktop launcher (`-open-ui`) and no-argument interactive calls in `/home/aesc/aistudio2api/aistudio2api` and `~/.local/share/applications/aistudio2api.desktop` to `/home/aesc/.local/bin/aistudio2api-ui` (`librewolf http://127.0.0.1:2048/`) instead of invoking `aistudio2api-core -open-ui` — when `aistudio2api.service` already holds `127.0.0.1:2048`, `aistudio2api-core -open-ui` exits immediately with `bind: address already in use` before opening the dashboard.
- Always use `high` (`gemini-4-argon-high` and `agent.reasoning_effort: high`) for both primary `aistudio2api` Argon and fallback `antigravity-manager` Argon, as well as `gemini-3.8-flash-high` across both providers — never downgrade Argon or Flash 3.8 to `-low` or `minimal`.
- Gate `gateway.*` imports inside `register(ctx)` of `~/.hermes/plugins/*/__init__.py` behind `any(k.startswith("gateway") for k in sys.modules)` and patch `agent.agent_runtime_helpers.try_recover_primary_transport` directly instead of importing `from run_agent import AIAgent` — importing the full gateway stack or re-importing `run_agent` during a cold CLI `load_plugins()` call hits the 10-second plugin load timeout and skips plugin registration in CLI sessions.
- Accept `*args, **kwargs` when wrapping `agent.turn_recovery.interruptible_backoff_sleep(agent, wait_time, *args, **kwargs)` and `agent.chat_completion_helpers._should_skip_fallback_candidate(agent, fb, fb_key, fb_provider, fb_model, *args, **kwargs)` — upstream passes extra positional and keyword arguments (`_retry`, `emit_wait`, `unavailable`), and a narrower wrapper signature raises `TypeError` during error recovery.
- Return `False` from `agent.agent_runtime_helpers.try_recover_primary_transport` once primary retries reach the cap (`retry_count >= 6`) — otherwise `settle_unrecovered_error` resets `retry_count = 0` to grant the rebuilt client a fresh retry budget and repeats another full cycle of 3-minute waits before calling `try_activate_fallback`.
- Handle both string and dict entries when inspecting `account["models"]` from `GET http://127.0.0.1:2048/api/accounts` (`m.get("id") if isinstance(m, dict) else str(m)`), and always join against `GET http://127.0.0.1:2048/api/cooldowns` by `account_id`/`account_label` — `/api/accounts` reports `state: "ready"` whenever the account session is initialized even while `gemini-4-argon` is in active HTTP 429 cooldown under `/api/cooldowns`.
- Cross-check `/home/aesc/aistudio2api/runtime/logs/aistudio2api.log` for per-account `HTTP 429` (`resume=`) events when auditing account limits on `aistudio2api` instead of relying on `GET /api/cooldowns` or `runtime-state.json` alone — service restarts, auth directory restores, and manual cooldown clears wipe local cooldown entries while upstream Google AI Studio daily limits remain in effect until `15:00 +07:00` (`08:00 UTC`), and `fill-first` routing does not probe later alphabetical accounts until earlier ones fail over.
- Avoid combining `@dataclasses.dataclass` with `from __future__ import annotations` inside Hermes Gateway plugins (`~/.hermes/plugins/*/__init__.py`) — `importlib.util.module_from_spec` executes the module before registering it in `sys.modules`, causing Python's `dataclasses._is_type` to fail on `sys.modules.get(cls.__module__).__dict__`.
- Store original mixin methods on the class once (e.g., `GatewayBusySessionMixin._orig_busy_handler_before_parallel`) and always re-bind the wrapper in `register(ctx)` instead of returning early on a boolean guard — returning early prevents `reload_gateway_plugins(get_hermes_home())` from hot-swapping updated plugin handlers into the running gateway process.
- Mark ephemeral progress bubble sends with a `contextvars.ContextVar` guard (`_IS_PROGRESS_SEND`) when wrapping `TelegramAdapter.send*` to sink active progress bubbles to the bottom of the chat — otherwise two concurrent progress bubbles treat each other's re-anchors as permanent messages and leapfrog indefinitely.
- Never place `tab_flash_lite_preview` at the top of a general chat responder cascade — it is a code tab-completion model that outputs `IGNORE` on instruction-heavy chat system prompts.
- Set `max_tokens >= 256` when calling thinking-capable Gemini or Gemma models (`gemma-4-26b-a4b-it`, `gemini-3.1-flash-lite`) and `continue` to the next fallback endpoint when `message.content` is empty (`""`) — small `max_tokens` budgets (`<=120`) get consumed by internal reasoning tokens, leaving `content` empty, and treating empty `content` the same as `"IGNORE"` silently drops the reply.
- Always `rm -f ~/.local/bin/mc_chat_responder.py` before copying over it — Home Manager links `~/.local/bin/mc_chat_responder.py` into `/nix/store`, so `cp` without `rm -f` fails on the read-only store target.
- When injecting keystrokes on Wayland/niri where `wtype` is absent, invoke `/home/aesc/.local/bin/uinput_type` with positional action tokens (`t`, `slash`, `sleep:<ms>`, `type:<text>`, `enter`, `esc`) rather than raw text or flags.
- Pull prebuilt `lbjlaq/antigravity-manager:v<X.Y.Z>` images from Docker Hub instead of running `docker compose up -d --build` in `~/agm-docker` — building the Rust backend from source takes ~9 minutes. Always include explicit `dns: [1.1.1.1, 8.8.8.8, 100.100.100.100]` and `mem_limit: 256m` in `~/agm-docker/compose.yml` so container DNS never breaks with `Error 502 client error (Connect)` if host `/etc/resolv.conf` or `systemd-resolved` changes.
- Enable `proxy.prompt_rewrite` in `/home/aesc/.antigravity_tools/gui_config.json` with glob rules stripping `"You are Hermes Agent*"` (`preset-hermes-soul`) and `"*You run on Hermes Agent*"` (`preset-hermes-runtime`), and avoid starting `~/.hermes/SOUL.md` with `"You are <AgentName>, ..."` — Google's upstream Antigravity CloudCode WAF blocks requests combining `tools` with third-party agent identity strings by returning a fake `HTTP 429 RESOURCE_EXHAUSTED` across every account even when quota is 100%.
- Include `"ttlMs": 604800000` in the `tools/list` JSON-RPC result of local stdio MCP servers (`~/.local/lib/*_mcp.py`) when enabling `lazy: true` and `idle_timeout_seconds: 120` in `~/.hermes/config.yaml` — the MCP Python SDK defaults omitted `ttlMs` to `0`, which causes `~/.hermes/cache/mcp_schema_cache.json` entries to expire immediately and forces eager subprocess spawning on every Hermes startup.
- Pass `no_viewport=True` to `browser.new_context(...)`, `CAMOU_CONFIG_1=json.dumps(fp["config"])` in `env` (falling back to any existing `/home/aesc/aistudio2api/auth/*/camoufox-fingerprint.json` when a Chrome-imported account directory lacks its own `camoufox-fingerprint.json`), and normalize cookie `sameSite` values to `Strict|Lax|None` when driving `/home/aesc/aistudio2api/runtime/camoufox/camoufox-bin` with Playwright — Camoufox's Juggler protocol rejects `viewport.isMobile`, omits `navigator.userAgent` when `CAMOU_CONFIG_1` is empty `{}` (triggering Google's `/not-supported` redirect), and rejects lowercase `sameSite` values from `storage-state.json`.
- Keep `aistudio2api.oauth.refresh_token` in `storage-state.json` strictly for Chrome `MultiBearer` tokens (`1//0g...`) and never populate it with Antigravity Tools OAuth tokens (`1//06...`) — `OAuthMultilogin` (`https://accounts.google.com/oauth/multilogin`) rejects non-Reconcilor tokens with `HTTP 403 Forbidden`; for Camoufox-authenticated accounts without a `1//0g...` token, renew 400-day cookies via `ListAccounts` + `ServiceLogin` cookie rotation instead.
- Gate Google Account Chooser clicks (`[data-identifier]`, `[data-email]`) on `"accountchooser" in page.url` during automated OAuth flows — the subsequent `/signin/oauth/v3/firstparty/nativeapp` consent screen also renders a `[data-email]` badge at the top, so clicking `[data-email]` unconditionally loops instead of advancing through the consent button.
- Intercept `http://localhost:8045/**` via `page.route` and forward the OAuth callback to `http://127.0.0.1:8045` with header `Host: localhost:8045` when `antigravity-manager` binds `127.0.0.1:8045` — browsers resolving `localhost` to IPv6 `::1` otherwise fail to reach the callback listener.
- Always accept `*args, **kwargs` (or `reason=None, reset_at=None, **kwargs`) when wrapping Hermes `try_activate_fallback` in gateway plugins — upstream `AIAgent._try_activate_fallback` forwards keyword arguments (`reason=...`, `reset_at=...`), and a rigid wrapper signature causes `TypeError` that aborts error recovery and fails the turn instead of activating the fallback provider chain.
- Suppress gateway agent instance eviction (`_run_agent_evict_on_fallback`) while `(agent._rate_limited_until or 0) > time.monotonic()` when an agent switches to a fallback model — otherwise the gateway clears the fallback agent between turns and reconstructs a new instance using the primary model from `config.yaml`, instantly re-hitting upstream 429 rate limits.
- Call `POST http://127.0.0.1:8045/api/accounts/refresh` (`-H "Authorization: Bearer <admin_password>" -H "Content-Type: application/json" -d '{}'`) whenever an account in `GET http://127.0.0.1:8045/api/accounts` shows `"quota": null` or `"name": null` (~1.8 KB stub in `~/.antigravity_tools/accounts/<id>.json`) — newly linked OAuth accounts remain uninitialized in the dashboard until a quota refresh populates their profile name, `subscription_tier`, and model quota buckets.
- Pass camelCase `"targetAccountId"` (not `"target_account_id"`) and authenticate with `proxy.admin_password` (not `proxy.api_key`) when calling `POST http://127.0.0.1:8045/api/proxy/test-model`, and never treat `GET /api/accounts/<id>/quota` returning `200 OK` as proof an account can run inference — Antigravity Manager silently ignores unknown snake_case fields (falling back to another healthy account) and quota queries succeed even while real inference returns `403 VALIDATION_REQUIRED`.
