---
name: hyprland-wayland-computer-use
description: "Control NixOS Hyprland/Wayland desktop, windows, and GUI."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [computer-use, hyprland, wayland, nixos, desktop, gui, screenshot, uinput, grim, cu-toolkit]
    category: desktop
    related_skills: [cu-toolkit, computer-use-router, desktop-reliability, uinput-wtype-keystroke-injection]
---

# Hyprland & Wayland Computer Use on NixOS (tonelico-nix)

## When to Use
Use whenever controlling or inspecting the NixOS Hyprland/Wayland desktop, native GUI windows, screenshots, clipboard, or synthetic input.

Complete guide for controlling the desktop, native GUI apps, windows, screenshots, and media on this NixOS + Hyprland (`wayland-1`) laptop.

## 1. Choose the Right Tool Layer

Follow `computer-use-router` (`cu-ladder`) strictly:
1. **Web pages & DOM interaction** -> Use `~/computer-use/bin/cu browser` (default `--engine chromium`: headless Chromium over CDP on `127.0.0.1:28292` with its own profile `~/computer-use/chromium-profile`; never `:9222`). `--engine librewolf` (Marionette `127.0.0.1:28286`) is only a fallback. Never touch Roshrak's own LibreWolf profile.
2. **Compositor-agnostic Wayland desktop ops (all 5 WMs: `umbriel`, `niri`, `mango`, `sway`, `hyprland`)** -> Use `~/computer-use/bin/cu desktop` (`state`, `windows`, `focus`, `close`, `screenshot --ocr`, `type`, `key`, `click`, `launch`). Note: `~/.local/bin/cua-driver` is currently broken on `tonelico-nix` (`libxkbcommon.so.0` stale store path — see `~/computer-use/NEEDS.md`); do not burn turns calling `computer_use` until rebuilt.
3. **Hyprland-specific IPC & Clipboard** -> Use `hyprctl`, `grim`, `~/.local/bin/uinput_type` / `/dev/uinput` (`wtype` is not installed), and `wl-copy`/`wl-paste`.

## 2. Environment Setup for Hyprland / Wayland Commands

When running `hyprctl`, `grim`, or `wl-copy` from a terminal or background service, resolve `WAYLAND_DISPLAY` and `HYPRLAND_INSTANCE_SIGNATURE` dynamically instead of hardcoding `wayland-1`:

```bash
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export HYPRLAND_INSTANCE_SIGNATURE=$(ls -t "$XDG_RUNTIME_DIR/hypr/" 2>/dev/null | head -n 1)
NOCTALIA_PID=$(pgrep -x .noctalia-wrapp | head -n 1)
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-$([ -n "$NOCTALIA_PID" ] && tr '\0' '\n' < "/proc/$NOCTALIA_PID/environ" | sed -n 's/^WAYLAND_DISPLAY=//p')}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-$(ls "$XDG_RUNTIME_DIR"/wayland-[0-9] 2>/dev/null | head -n 1 | xargs -r basename)}"
```

## 3. Compositor-Agnostic Desktop Control (`~/computer-use/bin/cu desktop`)

- Prefer `~/computer-use/bin/cu desktop` so scripts work across Hyprland (`wayland-1`) and the other 4 WMs (`umbriel`, `niri`, `mango`, `sway`):
  ```bash
  ~/computer-use/bin/cu desktop state
  ~/computer-use/bin/cu desktop focus --app-id librewolf
  ~/computer-use/bin/cu desktop screenshot /home/aesc/.hermes/cache/scratch/win.png --window focused --ocr
  ```
- **Delivery verification rule:** `/dev/uinput` and `uinput_type` return exit `0` on kernel injection (`delivered_unverified`). Always confirm focus and re-read UI state before claiming success or retrying.

## 4. Native Hyprland Window & Workspace Control (`hyprctl`)

- **List all open windows (JSON):**
  ```bash
  hyprctl clients -j | jq -r '.[] | "\(.address) [\(.workspace.name)] \(.class): \(.title)"'
  ```
- **Get active window:**
  ```bash
  hyprctl activewindow -j
  ```
- **Focus a window by class or title:**
  ```bash
  hyprctl dispatch focuswindow "class:^(librewolf)$"
  ```
- **Close a window cleanly (prefer `cu desktop close` so protected shell apps and personal LibreWolf windows stay safe):**
  ```bash
  hyprctl dispatch closewindow "class:^(kitty)$"
  ```
- **Launch a command visibly on the desktop monitor in Kitty:**
  ```bash
  nohup kitty --hold -e <command> >/dev/null 2>&1 &
  ```
- **Hyprland 0.55+ Lua config (`hyprland.lua`) live overrides:**
  - `hyprctl keyword <opt> <val>` fails on Lua configs (`keyword can't work with non-legacy parsers. Use eval.`); apply config changes live with `hyprctl eval 'hl.config({ ... })'` (e.g. `render = { direct_scanout = 0 }`) and verify via `hyprctl getoption <opt>`.
  - `hyprctl dispatch exec "[workspace ...] ..."` fails Lua parsing on `[...]`; use `hyprctl eval 'hl.exec_cmd("<cmd>", { workspace = "9 silent" })'`.
  - `hyprctl reload` re-reads the startup canonical `/nix/store` target (ignoring mid-session Home Manager symlink swaps) and wipes prior `hyprctl eval` overrides — re-apply live `eval` settings afterward.
  - To recover workspaces pushed onto the wrong monitor after DRM hotplug, push `hl.workspace_rule` via `hyprctl eval`, run `hyprctl dispatch moveworkspacetomonitor <ws> <output>`, and verify via `hyprctl workspacerules` and `hyprctl monitors`.

## 5. Screenshots & Visual Inspection (`grim` + `vision_analyze`)

- **Full-screen Wayland screenshot:**
  ```bash
  OUT="/home/aesc/.hermes/cache/scratch/screen_$(date +%s).png"
  WAYLAND_DISPLAY=wayland-1 grim "$OUT"
  ```
- **Single-output screenshot:**
  ```bash
  WAYLAND_DISPLAY=wayland-1 grim -o eDP-1 "$OUT"
  ```
  *(Note: `grim -o` and `-g` are mutually exclusive, and when `HDMI-A-1` is attached at `0,60`, `eDP-1` sits at `1920,0` — so `grim -g "0,0 ..."` fails with `supplied geometry did not intersect with any outputs`. Use `-o <output>` for a monitor or query `hyprctl monitors` before `-g`.)*
- **Active window crop screenshot:**
  ```bash
  GEOM=$(hyprctl activewindow -j | jq -r '"\(.at[0]),\(.at[1]) \(.size[0])x\(.size[1])"')
  WAYLAND_DISPLAY=wayland-1 grim -g "$GEOM" "$OUT"
  ```
- Inspect with `vision_analyze(image_url=OUT, question="...")` or send to Telegram via `/home/aesc/.local/bin/telegram_send.py --photo "$OUT"`.
- **Pixel-exact UI styling checks:** For thin status-bar text or theme-color verification, stack 4x nearest-neighbor crops and sample exact RGB pixel values with Pillow (`hermes-agent-env` Python) alongside `vision_analyze` — vision models can misclassify monospace/comic fonts as italic or approximate small anti-aliased colors.

## 6. Wayland Keystroke Injection (`cu desktop` / `uinput_type`) & Clipboard (`wl-clipboard`)

- `wtype` is not installed on `tonelico-nix`. Use `~/computer-use/bin/cu desktop type` / `key` (backed by `~/.local/bin/uinput_type` and `/dev/uinput`):
  ```bash
  ~/computer-use/bin/cu desktop type "text to type" --enter
  ~/computer-use/bin/cu desktop key ctrl+l
  ```
- Never send dangerous key combos (`alt+f4`, `super+l`, `super+shift+q`, `ctrl+alt+delete`) without explicit `cu gate` approval.
- Read/write Wayland clipboard:
  ```bash
  WAYLAND_DISPLAY=wayland-1 wl-copy "copied text"
  WAYLAND_DISPLAY=wayland-1 wl-paste
  ```
