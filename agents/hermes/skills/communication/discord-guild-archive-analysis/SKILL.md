---
name: discord-guild-archive-analysis
description: "Use when archiving or analyzing a Discord server."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [discord, archive, corpus, speech-analysis, guild-search, leveldb]
---

# Discord Guild Archive & Corpus Analysis

## When to Use
- Dumping the full message history of a Discord server from start to present.
- Searching across all channels in a guild for event clues, lore, or topic timelines.
- Extracting statistical speech profiles (length distribution, punctuation, casing, vocabulary, grammatical shortcuts) for a community or a specific user to tune conversational personas.

## Procedure

### 1. Authenticate Against the Target Guild
1. Prefer `DISCORD_BOT_TOKEN` via `discord-bot-rest-operations` when the bot is a member of the target server.
2. When the user requests analysis of a server where only their local Discord desktop client is a member:
   - **Try plaintext extraction first** (faster, no crypto deps): scan all `~/.config/discord/Local Storage/leveldb/*.ldb` files for plaintext tokens via regex `r'["\']([A-Za-z0-9_-]{24,28}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,})["\']'`. Read files in binary mode and decode with `errors='ignore'`.
   - If no plaintext match, fall back to encrypted extraction: scan for `dQw4w9WgXcQ:([A-Za-z0-9+/=]+)`, base64-decode, split `nonce = raw[3:15]`, `ciphertext = raw[15:-16]`, `tag = raw[-16:]`, derive AES-GCM key via `hashlib.pbkdf2_hmac("sha1", secret, b"saltysalt", 1, 16)` with system keyring or Linux Chromium fallback `b"peanuts"`.
   - Verify any extracted token against `GET https://discord.com/api/v10/users/@me` in memory before proceeding.

### 2. Archive Standard, Voice-Text, and Forum Channels in Parallel
1. List all guild channels (`GET /api/v10/guilds/<guild_id>/channels`):
   - Include standard text, voice-text, and announcement channels (`type in (0, 2, 5)`). Probe accessibility with `limit=5` first and skip `403 Forbidden` channels.
   - Include Forum channels (`type == 15`), whose posts are threads rather than direct channel messages: enumerate `GET /api/v10/guilds/<guild_id>/threads/active` and paginate `GET /api/v10/channels/<channel_id>/threads/archived/public?limit=100&before=<iso_archive_timestamp>` (using `threads[-1]["thread_metadata"]["archive_timestamp"]` while `has_more` is true), then fetch messages for each thread ID via `GET /api/v10/channels/<thread_id>/messages`. Gate full archived-thread sweeps behind an explicit flag (e.g. `CFUK_BACKFILL_THREADS=1`) so frequent incremental sync timers stay fast while one-off deep backfills capture every archived thread.
2. For existing local archives (`<archive_dir>/channel_<name>_<id>.json`), compare the channel's live `last_message_id` against `max(int(m["id"]) for m in local_msgs)`. When newer messages exist, top up incrementally via `GET /api/v10/channels/<channel_id>/messages?limit=100&after=<max_id>` (Discord still returns newest-first on `after=` queries, so advance `after` to `max(int(m["id"]) for m in batch)` each page).
3. For unarchived channels, paginate from newest to oldest using `GET /api/v10/channels/<channel_id>/messages?limit=100&before=<last_id>` across 3–4 worker threads:
   - Sleep `0.25s` between page requests per worker.
   - On HTTP 429, read `retry_after` from the JSON body and sleep `retry_after + 0.5` seconds before retrying.
   - Save each channel to `<archive_dir>/channel_<name>_<id>.json`.

### 3. Query High-Volume Bridge Channels & Member Join Timelines via Guild Search and Snowflake Windows
1. Avoid linear full-history pagination on automated bridge channels (such as Minecraft `#in-game-chat` with 100k+ messages) or relying solely on capped local exports (`*-recent_*.json`).
2. Look up a guild member's exact Discord join timestamp (`joined_at`) via `GET /api/v9/users/@me/guilds/<guild_id>/member` (for the authenticated user) or `GET /api/v9/guilds/<guild_id>/members/search?query=<handle>` (note: `_discord_get`-style helpers may return `(status, data)` tuples—unpack status before indexing JSON).
3. Query the guild-wide search endpoint to locate exact timestamps, earliest appearances (`sort_by=timestamp&sort_order=asc`), or targeted channel hits across all history on Discord at once:
   ```
   GET https://discord.com/api/v9/guilds/<guild_id>/messages/search?channel_id=<cid>&content=<keyword>&sort_by=timestamp&sort_order=asc
   GET https://discord.com/api/v9/guilds/<guild_id>/messages/search?author_id=<user_id>&sort_by=timestamp&sort_order=asc
   ```
4. Once an anchor message ID is found (or from a target UTC timestamp converted to a Discord snowflake ID), pull the full surrounding window around that moment via `GET /api/v10/channels/<channel_id>/messages?before=<msg_id>&limit=50` and `?after=<msg_id>&limit=30` to inspect preceding logins, welcomes, and first interactions that keyword search alone omits:
   ```python
   DISCORD_EPOCH = 1420070400000
   snowflake = ((int(dt.timestamp() * 1000) - DISCORD_EPOCH) << 22)
   # GET /api/v10/channels/<channel_id>/messages?limit=100&before=<end_snowflake>
   ```

### 4. Filter, Search, and Extract Conversation Windows
1. **Filter noise channels first**: when scanning for a specific user's messages, skip automated/bot-heavy channels (hall-of-shame, hall-of-fame, thank-you, whats-new with bot posts) in your glob loop — these channels generate 60-80% of total message volume but almost never contain user-authored content.
2. **Keyword + author filtering**: combine `author.username` match with keyword lists to find topical messages. Use lowercase `.lower()` comparisons since Discord usernames and content are case-mixed.
3. **Conversation window extraction**: once a key message is located, dump ±15-20 surrounding messages from the same channel JSON to reconstruct full conversational context. This reveals responses, corrections, and follow-up clues that the isolated keyword match misses.
4. **Thread message extraction**: Discord threads are paginated identically to channels — use the thread ID as the channel ID in `GET /api/v10/channels/<thread_id>/messages`. List active/archived threads via `GET /api/v10/guilds/<guild_id>/threads/active` and `GET /api/v10/channels/<channel_id>/threads/archived/public`.

### 5. Download, Refresh, and Analyze Images, Video, Audio & Documents into Searchable Memory
1. Extract attachment and embed URLs from `message.attachments[].url` and `message.embeds[]` (`image`, `thumbnail`, `video`), matching audio (`ogg`, `mp3`, `wav`, `m4a`, `flac`, `opus`) and document (`pdf`, `txt`, `md`, `json`, `csv`, `docx`) extensions alongside images and videos.
2. Download from Discord CDN (`cdn.discordapp.com`) using `urllib.request.urlopen`. Because `?ex=&is=&hm=` signatures expire and user tokens often cannot re-fetch old messages directly via `GET /channels/{cid}/messages/{mid}`, filter to `cdn.discordapp.com` / `media.discordapp.net` attachment URLs and refresh them in bounded batches (`<=50` per request) via `POST https://discord.com/api/v9/attachments/refresh-urls` with JSON `{"attachment_urls": [...]}` before retrying downloads (mixing non-Discord embed URLs causes HTTP 400 batch rejection).
3. Analyze every media kind into searchable `media_notes` and sync back to FTS5:
   - Benchmark one multimodal audio/video chunk before launching large batches: route `input_audio` and video extraction through a fast low-thinking tier (`gemini-4-hydrogen-low` on `:2048` primary, `gemini-3.8-flash-high` fallback) with `max_tokens >= 2400` so internal thinking neither stalls behind upstream 503 queues nor starves transcript output.
   - Images: resize oversized inputs and analyze via fast vision models (`gemini-4-hydrogen-low` / `gemini-3.8-flash-high`) or `vision_analyze`.
   - Videos: extract evenly spaced keyframes AND split/transcode the audio track with `ffmpeg` (`16kHz` mono MP3 chunks) so dialogue/music are transcribed alongside visual scenes.
   - Audio & Documents: split long podcasts/voice notes into bounded MP3 chunks via `ffmpeg` and pass via `input_audio` content blocks (verifying endpoint `input_audio` support first), and extract readable text from local PDF/text/JSON documents.
   - Prioritize low-count rich media (`audio`/`document` -> `video` -> `image`) outside high-noise bot channels, throttle concurrent workers / run timer backfills in small batches (`--media-limit ~35`) so they do not starve live chat bots sharing the proxy, commit rows frequently, and run an explicit `sync_media_notes_to_fts()` pass so all transcriptions/OCR become searchable.
4. Unify Discord, Minecraft logs, and external web/community archives (classic forums/CMS via `r.jina.ai`, `/feed/.../rss`, `/print.php?...`, live `www.reddit.com/...` via `web_extract` when `old.reddit.com/.../.json` returns HTML bot-blocks, Wayback CDX snapshots) inside SQLite FTS5 (`WAL`, `timeout=60.0`, `PRAGMA busy_timeout=60000`):
   - Close any open SQLite read connection immediately after fetching pending media rows into memory and persist each analyzed item via a short-lived connection with lock-retry backoff — holding an open read/write transaction across multi-minute multimodal API calls causes `sqlite3.OperationalError: database is locked` whenever a timer fires or NixOS rebuild reactivates sync units.
   - Stop overlapping background sync timers before manual bulk archive/analysis runs, and decouple long `r.jina.ai` forum crawls (`delay >= 3.1s`, `429` exponential backoff) into standalone per-topic `.json` files so scraping runs concurrently with media analysis without DB contention before a single `--ingest-db` pass.
   - Key long Wayback CDX crawls in a resumable dict (`merged_by_key`) checkpointed periodically so interrupted crawls resume without re-fetching cached snapshots.
   - Filter Minecraft `.log`/`.log.gz` sessions by `Connecting to <server>` and parse `[HH:MM:SS]` + log date using the host's local `tzinfo` (`datetime.now().astimezone().tzinfo`) before converting `.astimezone(timezone.utc)` (Minecraft logs record wall-clock local time, not UTC). When migrating pre-existing SQLite databases, inspect `PRAGMA table_info(...)` and apply idempotent `ALTER TABLE ... ADD COLUMN` migrations before emitting `'delete'` + `INSERT` commands on external-content FTS5 tables (`content='cfuk_messages'`).

### 6. Extract Empirical Speech Profiles & Unify Identities
1. Unify Discord accounts with in-game bridge webhooks before aggregating speaker stats:
   - Bridge webhooks set `message.webhook_id` and `author.bot = true`, placing the player's in-game name in `author.username` (often escaping underscores as `\_`). Strip `\_` to `_` and link known in-game names to their primary Discord `author.id` while tracking Discord vs. in-game counts separately.
   - Filter automated bridge status lines (`^(:arrow_left:|:arrow_right:|:person_standing:|:person_walking:|:medal:|:chart_with_upwards_trend:|:skull:|:dragon_face:|:trophy:)`) out of human speech metrics so login/logout/AFK/advancement notices do not skew word frequencies or length distributions.
   - Do not treat `author.id == "456226577798135808"` (`Deleted User`) as a single speaker — Discord assigns that constant dummy snowflake to every deleted account across the guild. Segment messages under `456226577798135808` by date range, channel, and surrounding reply context when attributing historical quotes.
2. Separate messages by channel context (e.g., general Discord chat vs. in-game bridge messages, where mobile auto-capitalization differs from desktop keyboard input).
3. Compute quantitative metrics before modifying any persona prompt:
   - Word and character length distributions (median, mean, and bucket percentages: `1-2`, `3-5`, `6-10`, `11-20`, `21+` words).
   - Casing ratios (strictly all-lowercase vs. sentence-case vs. all-caps).
   - Terminal punctuation rates (no ending period vs. `.`, `?`, `!`), ellipsis rates (`...`), and emoticon/emoji frequency.
   - Exact single-word/short-burst frequency rankings, recurring bigrams, sentence starters, contractions/shortcuts, copula-drop patterns, and negative markers (slang terms the user never uses).

### 7. Pack Complete Player Dossiers (`~/cfuk_dossiers/<subject>/`)
1. **Merge SQLite + raw JSONs before exporting**: query `cfuk_memory.db`, then scan `channel_*.json`, `all_threads_and_forums_archive.json`, and `missing_threads_dump.json` deduped by `source_msg_id` so unindexed threads and system/poll/empty-text messages (`type == 7`, polls, embeds) are never dropped.
2. **Capture indirect interactions beyond name strings**: match Discord user ID pings (`<@UID>` / `<@!UID>`) and direct replies (`message_reference.message_id` / `referenced_message.author`) alongside name matching, and split in-game bridge webhook rows (`author.bot` / `<IGN>`) into `chat_only` vs `events_only` (join/leave/AFK/advancements/deaths) alongside combined `.jsonl` + oldest-first `.md`.
3. **Collect all auxiliary archive sources**: copy matching on-disk media (own attachments, media attached to mentioning messages, YouTube `.mp4`/`.mp3`/`.json` under `web_archive/youtube/`, and `santa_scan`/`santa_clues` files) with a master `media_index.csv`/`.json` covering both saved files and link-only URLs (`cdn.discordapp.com` query signatures stripped), plus `web_archive/wiki/pages.json`, `everyone_categorized_chats/`, `cfuk_warps_database.json`, `cfuk_events_and_conversations_catalog.json`, `flash38_all_images_analysis.json`, and lore/digest markdown excerpts.
4. **Isolate client-side logs, scan for secrets, and batch Discord delivery**: when asked for everything, place laptop client logs (`ingame_log`, `ingame_live`, `is_dm=1`) into a dedicated `client_logs_and_dms/` subfolder so the user can drop it cleanly before sharing externally, and regex-scan all exported text/JSON files for tokens or API keys before reporting completion. If asked to send the dossier over Discord, pack self-contained `<= 9.3 MiB` `.zip` volumes batched up to 10 attachments per DM message (`POST /api/v10/users/@me/channels` + `POST /api/v10/channels/<dm_id>/messages`, see `discord-bot-rest-operations`).

### 8. Mandatory Cleanup
1. Delete any temporary scripts in `$TMPDIR` / `~/.hermes/cache/scratch/` that read LevelDB or hold tokens immediately after the dump completes.
2. Never write raw Discord tokens into saved JSON files, logs, or summaries.

## Pitfalls
- Invert coordinate sign conventions when riddle hints mention mirrored poles or opposite axes — Minecraft coordinate axes place True North at negative Z (`-Z`) and South at positive Z (`+Z`). When admin riddles or player hints mention 'mirrored south pole' or 'opposite of north pole', do not search solely along negative Z tundra biomes; inspect the positive Z axis where decoy or seasonal villages are often mirrored.
- Cross-reference client screenshot timestamps against client execution logs — players taking screenshots in F1 mode strip debug coordinates, HUD, and chat from the image itself. Correlate the screenshot filename (`YYYY-MM-DD_HH.MM.SS.png`) with `logs/YYYY-MM-DD-N.log.gz` to retrieve the exact warp command (`Warping to <name>`) or movement sequence executed in the minutes immediately preceding the screenshot.
- Distinguish intermediate clue delivery chambers from final target objectives — puzzle designers frequently place lore notes, letters, and present heads in private player bases or bunkers (e.g. behind beds or hidden rooms), while the actual physical corpse, tomb, or reward rests in an entirely separate public or wilderness location. Do not conflate the clue delivery container with the final destination.
- Correlate chat logs with client death events and local map files — player death messages (`experienced kinetic energy`, `fell from a high place`) and casual remarks like `I died at the bottom of ...` in bridge channels give away exact vertical shafts, crypt depths, and coordinates when players explore unfinished or hazardous event structures.
- When reconstructing puzzle hunts or server lore, distinguish admin/staff messages from player speculation — players frequently test theories in public chat that are completely wrong (e.g. "santa is at falcon tower" turned out to be a joke). Filter by `author.username` matching the quest designer and treat player theories as unverified hypotheses, not clues.
- Broonie-style quest architecture on this server follows a consistent pattern: an in-game build, lore books with rhyming riddles, interactive mechanics (custom NBT items, command blocks, locked chests), and always at least one decoy. The obvious structure is never the actual objective.
- Write multi-line Python scripts to a file instead of passing nested f-strings inside `python3 -c "..."` — bash double-quote expansion strips inner quotes and triggers `SyntaxError: unexpected character after line continuation character`.
- Check for read-only `/nix/store` symlinks before overwriting deployed scripts in `~/.local/bin/` or `~/.local/lib/` — unlink (`rm -f`) the symlink first, update the repository source of truth, and copy the updated file into place.
- Inspect SQLite archive schemas with `PRAGMA table_info(<table>)` before writing joins (`source_msg_id` vs `msg_id`), and check local cached `local_path` / `media_json` entries before requesting stored `cdn.discordapp.com` URLs whose `?ex=` tokens expire (`HTTP 404`).
- Check the top-level JSON type (`isinstance(data, dict)` vs `list`) before indexing thread/forum export dumps — thread archives keyed by `thread_id` raise `KeyError: 0` when indexed as message arrays.
- Offset SQLite FTS5 `bm25()`'s negative-score bias toward 1–3-word chatter — short exclamations receive disproportionately negative `bm25()` scores and bury long lore/wiki/forum posts, so add a short-row penalty (`+15.0` when `LENGTH(content) < 35` and `media_notes == ''`) and an informativeness bonus (`-5.0` on long messages, `-3.0` on wiki/news/forum/media rows).
- Tier multi-term FTS5 queries without starving later pairs, and align dynamic SQL parameter lists — try full-`AND`, then round-robin capped adjacent 2-word `AND` pairs (`pair_cap = ceil(limit / num_pairs)`), then `OR` fallback (since breaking on the first `AND` pair hides other concept pairs in multi-topic questions), and append dynamic `ORDER BY` token-scoring parameters *after* `WHERE` parameters and *before* `LIMIT ?`.
- Order `thread_context` lookups by `ts_unix` rather than auto-increment `id` — Discord channel exports archive newest-first, so adjacent row `id`s run reverse-chronologically.
