---
name: llm-proxy-model-routing
description: Use when routing or changing Hermes and AGY LLM models.
metadata:
  hermes:
    tags: [llm, proxy, aistudio2api, hermes, agy, routing]
---

# LLM Proxy & Model Routing (AIStudio2API Only)

## Active Policy (since 2026-12-04)
- **Single upstream**: All Hermes, AGY CLI, AGY Control MCP, OpenCode, and helper scripts route exclusively to **`aistudio2api` (`https://aistudio.hh18.dpdns.org/v1`)**. All links to Antigravity Tools (`agy.hh18.dpdns.org`, `agy-gateway`, `:8045`) and Craft Anything are removed.
- **Default model**: `aistudio2api/gemini-4-neon-medium` (reasoning effort `medium`, per-model overrides enabled).
- **Fallback chain** (Hermes Main, Discord Co-op Morgan, AGY CLI, AGY Control MCP):
  1. `aistudio2api / gemini-4-neon-medium` (primary)
  2. `aistudio2api / gemini-4-hydrogen-high` (fallback)
- **Argon**: No restriction rule — `gemini-4-argon-high`, `gemini-4-argon-medium`, and `gemini-4-argon-low` are freely usable on `aistudio2api`.
- **Timeouts & Concurrency**: `request_timeout_seconds = 300`, `stale_timeout_seconds = 300`, `agent.local_stream_stale_timeout = 300`, `delegation.max_concurrent_children = 2`, `COOP_MAX_PARALLEL = 1`.
- **Auxiliary & Cron**:
  - All `auxiliary.*` tasks (`vision`, `compression`, `title_generation`, `approval`, `goal_judge`, `group_router`, `monitor`, etc.): `aistudio2api / gemini-4-hydrogen-low` ONLY (`fallback_chain: []`, `agent.image_input_mode: text`, `stream: true`).
  - `cron`: `aistudio2api / gemini-4-hydrogen-medium` → `aistudio2api / gemini-4-hydrogen-low` (jobs kept unpinned).
- **Cloudflare rules**: Always send `User-Agent: curl/8.0` and `stream: true` on Python `urllib` calls to `https://aistudio.hh18.dpdns.org` to avoid HTTP 403 (`1010`) and HTTP 524 (>120s non-streaming timeout).
