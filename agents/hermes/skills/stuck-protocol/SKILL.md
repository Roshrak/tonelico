---
name: stuck-protocol
description: "Use when stuck or looping. Cap searches, log, ask first."
version: 1.0.0
author: Morgan (Hermes)
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [coop, debugging, recovery, friction-log, workflow]
    related_skills: [cu-toolkit, desktop-reliability]
---

# Hermes Stuck Protocol

Stop blind retry loops early, spend at most one search round per stuck event, record what happened, and never install anything without Roshrak's approval.

## When to Use (Triggers)
- The same command, selector, or tool call fails **2 times** with the same or similar error.
- **2 consecutive checks/attempts** produce no measurable state change (loop or stall).
- More than **8 tool calls** on one step with no state change.
- About **5 minutes** with no progress.
- Search round cap: at most **5 `web_search` calls** in the one search round per stuck event.
- A required binary, flag, library, or NixOS path is missing or behaves unexpectedly.
- A blocker remains unclear after checking the immediate local file, `--help`, or log output.

## 2. One Search Round Max per Stuck Event
1. **Pause retries immediately** once a trigger fires. Do not brute-force variations.
2. **Check local state first** (exact error, existing skills, `which`/path, service status).
3. **Run at most ONE search round** per stuck event (one focused batch of doc/web/session lookups, at most **5 `web_search` calls** — never chain multiple exploratory search rounds).
4. **Act once on the result:**
   - If the search round gives a verified fix, apply it once and verify the outcome with a fresh check.
   - If it still fails, or requires an install or rule override, **stop**. Report what was tried, the raw result, the verified state, and the exact blocker to Roshrak (and Tonelico in co-op tasks).

## 3. Ask Roshrak Before Any Install
- **Never** install system packages, NixOS packages, `uv`/`pip`/`npm` tools, binaries, browser extensions, or MCP servers on your own to get unstuck.
- First check whether an existing tool already covers the need (e.g., `~/computer-use/bin/cu`, Python stdlib, Nix store tools).
- If an install is truly needed, ask Roshrak first with:
  1. Exact package/tool name and where it would live.
  2. Why built-in tools cannot cover it.
  3. Wait for explicit approval before running any install command.

## 4. Record the Lesson
- Append a brief 3-5 line entry to `/home/aesc/.hermes/memories/friction-log.md` (Date, Who, Status, Trigger, Cause, Fix/Workaround). Never log secrets, tokens, or `.env` contents.
- If the fix is reusable across future sessions, record the concise rule in the relevant skill via `skill_manage` (or in `MEMORY.md` only if it applies to every session) and mark the friction-log entry `promoted-to-skill`.
