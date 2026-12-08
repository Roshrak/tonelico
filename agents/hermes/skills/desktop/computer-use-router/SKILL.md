---
name: computer-use-router
description: "Use when routing web, search, or Wayland desktop UI tasks."
version: 1.0.0
author: Morgan (Hermes) — adapted for tonelico-nix
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [computer-use, browser-use, librewolf, marionette, wayland, nixos, router, cu-ladder]
    category: desktop
    related_skills: [cu-toolkit, desktop-reliability, web-spa-automation-pitfalls, search-escalation-ladder]
---

# Computer-Use Hybrid Router (NixOS `tonelico-nix` · 5 Wayland WMs · LibreWolf)

Use whenever orchestrating any Web, Research, or Desktop GUI automation task on `tonelico-nix`. Select the narrowest reliable non-visual tier first and escalate only on explicit failure evidence.

```
CLI / DIRECT URL → D-BUS / COMPOSITOR IPC → BROWSER DOM (`cu browser`, Chromium CDP) → SCREENSHOT + UINPUT → ASK ROSHRAK
```

## 1. 5-Tier Routing Matrix (`tonelico-nix`)

| Tier | Target Domain | Surface Characteristic | Primary Engine | Exact Command / Tool |
| :--- | :--- | :--- | :--- | :--- |
| **0** | Non-GUI / Public Web | Local files, systemd, public APIs, static docs | CLI / Fetch | `terminal`, `read_file`/`patch`, `curl`, `web_search`, `web_extract`, `gh`, `blocked-page-recovery` |
| **1** | OS Services / Media / Windows | Media playback, clipboard, window list/focus/close across all 5 Wayland WMs (`umbriel`, `niri`, `mango`, `sway`, `hyprland`) | **CLI / D-Bus / Compositor IPC** | `playerctl`, `wl-copy`/`wl-paste`, `~/computer-use/bin/cu desktop <compositor\|state\|windows\|focus\|close\|launch>`, `~/computer-use/bin/cu playbook <window\|media>` |
| **2A** | Interactive / JS Web (Single-Lane Warm) | Multi-step DOM flows, forms, downloads, single-tab YouTube Music, JS-rendered pages | **LibreWolf Marionette v3 (`cu-browser`)** | `~/computer-use/bin/cu browser <start\|goto\|eval\|text\|click\|fill\|tabs\|batch\|screenshot>` (`127.0.0.1:28286`, isolated `~/computer-use/profile`), `~/computer-use/bin/cu playbook <open-search\|fill-form\|download\|tabs\|media>` |
| **2B** | Stealth / Anti-Bot Scraping (Isolated) | Public bot-walled/Cloudflare pages without touching interactive tabs | **`scrapling` / Archive Recovery** | `blocked-page-recovery` (Wayback / archive.today / API pivot) → `scrapling` skill |
| **3** | Native GUI / Canvas / Non-DOM Fallback | Native apps, games (Minecraft), canvas widgets, custom toolkits without DOM/CLI | **`cu-desktop` + IPC/logs + local OCR + `/dev/uinput`** | `cu desktop windows/state`, app logs (`latest.log`), `~/computer-use/bin/cu desktop screenshot <path> [--window ...] --ocr`, `paddleocr`, `cu desktop <type\|key\|click>`, `~/.local/bin/uinput_type` (`vision_analyze` = absolute last resort only, routed strictly to `aistudio2api` / `:8007`, NEVER `agy.hh18.dpdns.org`) |
| **4** | Gated / Blocked / Wall | Destructive clicks, login/2FA/payment walls, repeated no-ops, or all L1–L4 exhausted | **`cu-gate` / `cu-ladder` / Ask Roshrak** | `cu gate check` (exit `42`), `cu ladder report` (all L1–L4 required before calling impossible), `cu ladder ask-override` (non-hard rules only) |

## 2. "Do Not Waste Calls" — Negative Capability Table (`tonelico-nix`)

Check this table before invoking any backend so turns are never burned on uninstalled or incompatible tools:

| Do NOT Call | Why (Verified on `tonelico-nix`) | Use Instead |
| :--- | :--- | :--- |
| `browser_exec` expecting local Chromium CDP `:9222` | Chromium is removed from the system; LibreWolf is Gecko, not Chromium | `~/computer-use/bin/cu browser` (LibreWolf Marionette `127.0.0.1:28286`) |
| `librewolf --headless` | LibreWolf 160 Nix `mozilla.cfg` triggers modal `AutoConfig Alert` before Marionette initializes, hanging headless forever | `~/computer-use/bin/cu browser start` (headed on background workspace `9`, dismisses own PID's alert only, restores focus) |
| `computer_use` (`cua-driver`) | `~/.local/bin/cua-driver` links a stale `/nix/store/...-libxkbcommon` path and exits immediately until rebuilt | `~/computer-use/bin/cu desktop` (`compositor.py` + `grim` + `tesseract`/`paddleocr` + `/dev/uinput`) |
| `wtype`, `ydotool`, `dotool`, `geckodriver`, `yt-dlp` | Not installed on `tonelico-nix` (see `~/computer-use/NEEDS.md`) | `cu desktop type/key/click` (`~/.local/bin/uinput_type` + `lib/uinput_hid.py`), `grim`, `lib/marionette.py`, `cu playbook media` + `playerctl` |
| `pkill librewolf` or closing non-automation LibreWolf windows | Destroys Roshrak's personal tabs and session | Target ONLY automation profile PID (`cu browser stop`, `cu playbook media stop`); `--kill-all-librewolf` requires `cu-gate` one-shot approval |

## 3. Hard Operational Rules

1. **Non-Visual First — Ban Gratuitous Screenshots & `vision_analyze` Loops**:
   - **Window / process presence:** ALWAYS use `cu desktop windows`, `cu desktop state`, or `ps aux` — NEVER take `grim` screenshots of `eDP-1`/`HDMI-A-1` or call `vision_analyze` just to check whether an app/window is open.
   - **Web pages:** ALWAYS use `cu browser text`, `cu browser eval`, DOM selectors, or `curl` — NEVER take browser screenshots + `vision_analyze` to read page content.
   - **Games / native apps (Minecraft, PrismLauncher, etc.):** ALWAYS check logs (`latest.log`, crash reports), window titles (`cu desktop windows`), or local OCR (`cu desktop screenshot ... --ocr` / `paddleocr`) first.
   - **When pixels truly matter (absolute last resort):** Capture a single window/region (`--window`), downscale to `<=1280px` JPEG (`<500 KB`), NEVER call `vision_analyze` in parallel, and keep `vision_analyze` strictly on `aistudio2api` (`https://aistudio.hh18.dpdns.org/v1`) or local `gemini-web2api` (`http://127.0.0.1:8007/v1`) — NEVER `agy.hh18.dpdns.org` (`:8045`).
2. **Delivery & Anti-Replay Discipline**:
   - Kernel input (`uinput_type`, `/dev/uinput`, `cu desktop type/key/click`) returning exit `0` is **`delivered_unverified`**, never proof of UI effect. Always run a fresh read (`cu desktop state`, `cu browser text`, `screenshot --ocr`, or app log) before claiming success.
   - On uncertain delivery or post-action mismatch, inspect current state first — never blind-retry a mutation.
3. **Stall-Aware Long Runs**:
   - Wrap flaky or multi-step jobs with `cu runjob start --max-stalls 2 --state-cmd "<probe>" --next-layer-cmd "<next_layer>" -- <cmd>` so two unchanged heartbeats escalate automatically instead of looping.
4. **Never Call Impossible Early (`OVERRIDE.md` & Rule 16)**:
   - Exhaust all 4 technical layers (`L1` direct URL/CLI → `L2` CLI/D-Bus/IPC → `L3` Marionette DOM → `L4` screenshot + `/dev/uinput`) and validate via `cu ladder report` before reporting a task impossible.
   - If a non-hard rule is the only blocker, format one exact question via `cu ladder ask-override` and wait (silence = no). Hard walls (the Claude-only `~/tonelico`/`Roshrak/*` repo rule inside Claude, secret scans, never printing secrets) are never overridable.
