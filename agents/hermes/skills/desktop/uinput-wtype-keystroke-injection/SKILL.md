---
name: uinput-wtype-keystroke-injection
description: "Inject Wayland keystrokes safely via cu desktop & /dev/uinput."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [uinput, uinput_type, keyboard, wayland, computer-use, cu-desktop]
---

# Safe Wayland & `/dev/uinput` Keystroke Injection (`tonelico-nix`)

## When to Use
- Layer 4 fallback ONLY (after CLI/D-Bus and `cu browser` Marionette DOM are not applicable): typing text or sending shortcuts into native Wayland/XWayland GUI apps or games.
- Note: `wtype` is NOT installed on `tonelico-nix`; all input uses `~/.local/bin/uinput_type` and `/dev/uinput` via `~/computer-use/bin/cu desktop`. Always lead raw `uinput_type` invocations with `sleep:400`–`sleep:1000` before the first keystroke — `uinput_type` sleeps only `50ms` after `UI_DEV_CREATE` while Wayland compositors/libinput take ~`60–100ms` to attach the virtual keyboard, so earlier tokens get dropped and shift subsequent text into raw app hotkeys.

## Canonical Commands (`~/computer-use/bin/cu desktop`)
- `~/computer-use/bin/cu desktop focus --app-id <id>`: Focuses target and verifies `focused: true`.
- `~/computer-use/bin/cu desktop type "<text>" [--enter]` (or `--stdin` for sensitive values to keep text out of `/proc/<pid>/cmdline`).
- `~/computer-use/bin/cu desktop key <combo>` (e.g. `ctrl+l`, `enter`, `esc`).
- Minecraft raw input: `~/.local/bin/uinput_type` via `mcp__minecraft_ops_mcp__mc_send_chat_or_command`.

## Safety & Anti-Replay Rules
1. **Focus ownership first:** Always verify `focused: true` via `cu desktop focus` / `cu desktop state` before injecting keys.
2. **Blocked dangerous key combos:** Never synthesize `alt+f4`, `super+l`, `super+d`, `alt+tab`, `super+shift+q`, `super+shift+e`, `ctrl+alt+delete`, or `ctrl+alt+backspace` (or modifier supersets / `meta`/`cmd`/`win` aliases) without explicit one-shot `cu gate` approval.
3. **Secret safety:** Never pass passwords, OTPs, or tokens on CLI argv — use `browser_vault` for web auth and `--stdin` for any non-secret private text.
4. **Cross-process serialization:** Use `cu desktop` (serialized via `desktop.lock`) rather than overlapping raw `uinput_type` processes.

## Verification
- Kernel injection returning exit `0` is **`delivered_unverified`**, not proof of UI delivery. Always verify the resulting window/app/log state (`cu desktop screenshot --window focused --ocr`, `cu desktop state`, or app log) before reporting success or retrying.
