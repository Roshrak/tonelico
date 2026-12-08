---
name: discord-bot-rest-operations
description: "Query guilds, channels, and messages via Discord API v10."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [discord, bot, api, channels, messages]
---

# Discord Bot REST API v10 Operations

## When to Use
- Listing Discord servers (guilds), channels, reading channel message history, searching messages by author/keyword, or sending bot messages using `DISCORD_BOT_TOKEN`.

## Tools & MCP Integration
- `mcp_discord_ops_mcp_discord_bot_get_me`: Verifies bot identity (`/users/@me`).
- `mcp_discord_ops_mcp_discord_bot_list_guilds`: Lists joined Discord servers.
- `mcp_discord_ops_mcp_discord_bot_list_channels`: Lists channels in a guild.
- `mcp_discord_ops_mcp_discord_bot_read_messages`: Reads recent channel messages.
- `mcp_discord_ops_mcp_discord_bot_search_messages`: Filters channel messages by keyword or author.
- `mcp_discord_ops_mcp_discord_bot_send_message`: Posts a message, reply, or embed to a channel.

## Procedure
1. Verify bot credentials with `discord_bot_get_me`.
2. Discover `guild_id` and `channel_id` via `discord_bot_list_guilds` and `discord_bot_list_channels`.
3. Read or send messages and verify the returned message ID.

## Sending Large Archives or Multi-File Bundles (Easy Forwarding)
When delivering multi-file exports or archives that exceed Discord's per-attachment limit (~10 MiB on unboosted servers) to the user:
1. **Use DM + max 10 attachments per message** — never flood a channel with dozens of 1-file messages, because the user has to forward each message individually.
2. **Bin-pack into self-contained `<= 9.3 MiB` `.zip` volumes** (greedy size packing keeps each part valid standalone and cleanly mergeable with `unzip '*.zip'`).
3. **Open the user's DM channel**:
   `POST https://discord.com/api/v10/users/@me/channels` with `Authorization: Bot <DISCORD_BOT_TOKEN>` and JSON `{"recipient_id": "<user_id>"}` -> returns `dm_channel_id`.
4. **Upload up to 10 `.zip` parts per single message**:
   `POST https://discord.com/api/v10/channels/<dm_channel_id>/messages` as `multipart/form-data` with `payload_json` (content summary) and `files[0]` .. `files[9]` (Discord enforces the ~10 MiB cap per attachment, allowing ~80–90+ MiB across 10 attachments in a single message).
5. Verify every batch returns HTTP 200 and check the returned message snowflake ID and attachment count.

## Verification
- API returns a valid Discord message/channel object with snowflake ID (and expected attachment count/sizes for multi-file uploads).
