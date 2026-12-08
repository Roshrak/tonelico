---
name: agent-session-recall
description: "Use when searching past Hermes, Claude Code, or Codex agent sessions and chat history safely on Linux."
category: autonomous-ai-agents
platforms: [linux]
metadata:
  hermes:
    tags: [session-search, history, state.db, recall, forensics, codex-sessions]
---

# Agent Session Recall & Conversation Forensics

Procedures and rules for recalling, querying, and auditing past conversation sessions across Hermes Agent and local companion agent environments on NixOS/Linux.

## When to Use
- User asks about previous sessions, past discussions, or prior configurations ("did we ever discuss X", "find old sessions about Y").
- Verifying whether a specific command, hardware ID, or workflow was executed in earlier runs.
- Resolving false positives or empty results when `session_search` FTS5 ranking is noisy or ambiguous.

---

## Retrieval Hierarchy & Execution Order

```text
1. High-Level Discovery (`session_search`)
   -> (ambiguous, noisy, or 0 results for short/technical terms)
2. Direct SQLite Inspection (`/home/aesc/.hermes/state.db?mode=ro`) with Regex Word Boundaries
   -> (local workspace gap or cross-tool work)
3. Neighboring Agent Session Audit (`~/.claude/projects`, `~/.codex/sessions`)
```

---

## 1. High-Level Discovery (`session_search`)

For broad topic recall, start with the built-in FTS5 tool:
- Use specific phrases or distinct project terms (e.g. `query="NixOS binary cache"`).
- Use `limit=5` or `10` when exploring multi-session history.
- Read matched anchor messages via `session_id` and `around_message_id`.

### Pitfall: Short Keywords & Substring Pollution
- **FTS5 / Substring noise**: Searching short strings (`adb`, `root`, `pin`, `can`) matches thousands of substrings in source code, base64 blobs, or hex hashes.
- **Directory / DOM collisions**: Searching `root` matches `os.walk(root)`, `state_root`, and `document.getElementById('root')`.
- **Rule**: When searching for short technical terms or model identifiers, do not rely solely on raw substring matches. Escalate to read-only SQLite regex filtering.

---

## 2. Direct Database Inspection (`state.db`)

Hermes stores session metadata and messages in SQLite on Linux:
- **Location**: `/home/aesc/.hermes/state.db` (or `$HERMES_HOME/state.db`).

### Safe Read-Only Inspection Recipe
Always connect using SQLite URI read-only mode (`file:<path>?mode=ro`) to prevent locking or mutating the live database:

```python
import os
import re
import sqlite3

db_path = os.path.expanduser("~/.hermes/state.db")
conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
cursor = conn.cursor()

# Use regex with word boundaries to eliminate hex hash fragments and substrings
pattern = re.compile(r"\b(defuddle|codegraph|ast-grep)\b", re.IGNORECASE)

cursor.execute(
    """
    SELECT m.id, m.session_id, s.title, m.role, m.content
    FROM messages m
    LEFT JOIN sessions s ON s.id = m.session_id
    WHERE m.content IS NOT NULL
    ORDER BY m.id DESC
    LIMIT 500
    """
)
for mid, sid, title, role, content in cursor.fetchall():
    if pattern.search(content):
        print(f"[{sid}] ({title or 'Untitled'}) {role} #{mid}")
conn.close()
```

### Key Tables & Schema
- `sessions`: `id`, `title`, `source`, `started_at`, `ended_at`, `last_activity_at`, `end_reason`, `parent_session_id`, `model`, `message_count`, `cwd`
- `messages`: `id`, `session_id`, `role`, `content`, `tool_name`, `timestamp`
- `session_model_usage`: `session_id`, `model`, `billing_provider`, `billing_base_url`, `task` (`''`, `'background_review'`, `'vision'`, `'compression'`, `'title_generation'`), `api_call_count`, `input_tokens`, `output_tokens`, `first_seen`, `last_seen`
- **Pitfall (Time-window queries):** Never filter active sessions or model usage by `sessions.started_at >= cutoff` alone — long-lived Telegram and Discord gateway sessions start days earlier and miss the cutoff. Filter `sessions` by `last_activity_at >= cutoff` and `session_model_usage` by `last_seen >= cutoff`.

### Resuming & Cross-Surface Handoff Rules
- **Verify continuation lineage before handing off an ID**: A session with `parent_session_id` children may have rotated via context compression or branched via `session_reset` / `session_switch` (`end_reason` in `sessions` distinguishes them).
- **Match the resume syntax to the target surface**:
  - **Telegram / Gateway (`/resume`)**: Origin-scoped by default. Sessions with `source='telegram'` from the same chat resume with `/resume <session_id>`; sessions created on `cli` or `local` require an admin to append `--all` (`/resume <session_id> --all`).

---

## 3. Cross-Agent Session Forensics (Linux Paths)

When a topic is missing from Hermes, inspect companion local agent transcripts directly:

- **Codex CLI**:
  - Path: `/home/aesc/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`
  - Structure: JSON lines. Inspect `payload.type == "message"` (`content[].text`) and `payload.type == "task_complete"` (`last_agent_message`).
- **Claude Code**:
  - Path: `/home/aesc/.claude/projects/<encoded-cwd>/<session-id>.jsonl` (where `/home/aesc` encodes as `-home-aesc`, `/home/aesc/agy-control-mcp` encodes as `-home-aesc-agy-control-mcp`).
  - Project memory: `/home/aesc/.claude/projects/<encoded-cwd>/memory/*.md`.
  - Structure: JSON lines with `type` (`user` / `assistant`) and `message.content[]` items (`type == "text"`, `"tool_use"`, `"tool_result"`).

### Audit Procedure
1. Check file modification timestamps under `~/.codex/sessions/` or `~/.claude/projects/` for the relevant date range.
2. Stream JSONL entries line-by-line rather than loading large logs into memory.
3. Check both user inputs and final agent summaries (`task_complete` / `last_agent_message`).

---

## Safety & Defensive Rules

1. **Read-Only Local Inspection Only**: Always open `state.db` with `?mode=ro` and `uri=True`. Never mutate `state.db` or session logs.
2. **Forbidden Collection Vectors**: Do NOT use SSH exec, clipboard-DB scraping, or proxy-log scraping to gather context.
3. **Never Export Secrets**: Never print, export, or forward secrets, API keys, tokens, passwords, or `.env` contents discovered inside historical logs.
4. **Filter Out Tool Output Noise**: Distinguish `user` / `assistant` messages from bulky `tool` logs containing third-party source or hashes.
