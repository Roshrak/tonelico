---
name: niri-wayland-window-ops
description: "Control Umbriel/Niri/Mango/Sway/Hyprland windows & focus."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [umbriel, niri, mango, sway, hyprland, wayland, window-management, cu-desktop]
---

# 5-WM Wayland Window Orchestrator (`umbriel`, `niri`, `mango`, `sway`, `hyprland`)

## When to Use
- Inspecting open desktop windows, focusing an application, closing a window, or launching detached GUI apps across all 5 `tonelico-nix` Wayland compositors (`umbriel` primary `wayland-0`, `niri`, `mango`, `sway`, `hyprland` `wayland-1`).

## Canonical CLI (`~/computer-use/bin/cu desktop`)
- `~/computer-use/bin/cu desktop compositor`: Detects active compositor (`umbriel`, `niri`, `mango`, `sway`, `hyprland`).
- `~/computer-use/bin/cu desktop state`: Returns compositor, focused window, and full window list (`id`, `app_id`, `title`, `pid`, `focused`, `rect`).
- `~/computer-use/bin/cu desktop windows [--app-id ...] [--title ...] [--pid ...]`: Filtered window query.
- `~/computer-use/bin/cu desktop focus [--app-id ...] [--title ...] [--id ...]`: Focuses target and verifies `focused: true`.
- `~/computer-use/bin/cu desktop close [--app-id ...] [--title ...] [--id ...] [--all]`: Closes target and verifies removal (guards protected Wayland shell chrome and never bulk-kills Roshrak's personal LibreWolf without `cu gate`).
- `~/computer-use/bin/cu desktop launch --expect-app-id <id> -- <cmd...>`: Launches detached and verifies window appearance.

## Procedure
1. **Observe first:** Run `~/computer-use/bin/cu desktop state` (Reuse Before Create; No-Op Detection if already satisfied).
2. **Act:** Run `cu desktop focus`, `cu desktop close`, or `cu desktop launch`.
3. **Umbriel close note:** `umbriel msg close` acts on the currently focused window; verify focus before closing by ID on `umbriel`.
4. **Verify:** Confirm `verified: true` in the returned JSON or re-run `cu desktop state` before reporting success.

## Verification
- Never claim a window was opened, focused, or closed without verifying the updated compositor window list.
