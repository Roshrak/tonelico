---
name: minecraft-in-game-uinput-macros
description: "Send chat messages and slash commands into Minecraft."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [minecraft, uinput, commands, chat, tpaccept]
---

# Minecraft In-Game uinput Command & Chat Sender

## When to Use
- Sending a chat message or slash command (`/spawn`, `/tpaccept`, `/home`, `/msg`, `/tpa`) into the running Minecraft client.

## Tools & MCP Integration
- `mcp_minecraft_ops_mcp_mc_send_chat_or_command`: Sends chat/commands via `/home/aesc/.local/bin/uinput_type`.
- `mcp_desktop_computer_use_mcp_cu_focus_window`: Ensures the Minecraft window is focused before global `uinput` keystrokes fire.
- `mcp_minecraft_ops_mcp_mc_read_latest_log`: Verifies the message or command effect in `latest.log`.

## Procedure
1. Focus the Minecraft window via compositor IPC (`swaymsg '[con_id=<id>] focus'`, `hyprctl`, `niri`, or `cu_focus_window`) and verify `is_focused: true`.
2. Before injecting keys when screen state is uncertain, capture only the Minecraft output (`grim -o <output> <path>`) and run local `mcp__paddleocr__ocr` to confirm the player is in live HUD rather than a modal (`Game Menu`, `Social Interactions`).
   - **Pitfall (Never blind-prepend `esc`):** Pressing `esc` while already in live HUD opens the `Game Menu`, which swallows subsequent chat/command keystrokes. Only send `esc` after OCR confirms a modal screen is open.
3. Call `mc_send_chat_or_command`, or invoke `/home/aesc/.local/bin/uinput_type` directly with a leading settle delay and explicit chat-open sequence:
   - `uinput_type sleep:800 type:t sleep:300 type:/spawn sleep:250 enter sleep:200`
   - **Pitfall (`uinput_type` virtual-device hotplug race):** `uinput_type` sleeps only `50ms` after `UI_DEV_CREATE`, whereas Sway/libinput takes ~`60–100ms` to attach the virtual keyboard to the seat. Omitting a leading `sleep:400`–`sleep:1000` drops the first keystroke (`slash`/`t`/`esc`), causing `type:spawn` to fire raw gameplay binds (`p` opens `Social Interactions`, `s` walks backward).
   - **Pitfall (Opening chat cleanly):** Opening chat with `type:t` + `sleep:300` + `type:/<cmd>` is more reliable than `slash` when verifying command entry, and avoids silent command drops if `slash` is eaten during bind attach.
4. Wait ~`5–6s` for server teleport warmups (`Teleportation will commence in 3 seconds`), then read `mc_read_latest_log(lines=20)` and check minimap coordinates via `grim -o <output>` + `mcp__paddleocr__ocr`.

## Verification
- `latest.log` shows the transmitted chat line or server command response (`Teleportation commencing...` / `Teleporting...`), and OCR on the Minecraft output confirms the expected HUD/coordinates with no stuck modal.
