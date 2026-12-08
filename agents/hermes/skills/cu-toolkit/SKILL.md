---
name: cu-toolkit
description: "Use when automating LibreWolf or Wayland desktop via cu."
version: 1.0.0
author: Morgan (Hermes)
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [computer-use, browser-use, librewolf, marionette, wayland, sway, playbook, ladder]
    category: desktop
    related_skills: [computer-use-router, desktop-reliability, web-spa-automation-pitfalls, search-escalation-ladder, computer-use, browser-use]
---

# `~/computer-use` Toolkit (`cu`)

## When to Use
Use whenever automating LibreWolf, web pages, media playback, Wayland desktop windows, screenshots, or input on this NixOS laptop.

Local Wayland + LibreWolf automation toolkit at `/home/aesc/computer-use`.
Always run this toolkit instead of `browser_exec` (Chromium CDP `:9222`), `computer_use` (`cua-driver` missing `libxkbcommon.so.0`), or `wtype`/`ydotool` (not installed).

## Browser & Environment Facts

- **Browser:** LibreWolf (`/etc/profiles/per-user/aesc/bin/librewolf`), `app_id`: `librewolf`.
- **Chromium is gone:** `/run/current-system/sw/bin/chromium` does not exist. Never target `app_id="chromium"` or CDP `:9222`.
- **Active Wayland stack:** Compositor-agnostic IPC across all 5 WMs (`umbriel` primary `wayland-0`, `niri`, `mango`, `sway`, `hyprland` `wayland-1`), `grim`, `slurp`, `wl-copy`/`wl-paste`, `playerctl`, `systemd-run --user`, and `/dev/uinput` (`~/.local/bin/uinput_type` + `lib/uinput_hid.py`).
- **Never launch `librewolf --headless`:** LibreWolf 160 Nix `mozilla.cfg` triggers a modal `AutoConfig Alert` before Marionette initializes, hanging headless indefinitely. Always use `cu browser start` (headed on background workspace `9`, dismisses own PID alert only, restores focus).
- **Invocation:** Run `/home/aesc/computer-use/bin/cu <subcommand> [args...]`. If `bin/cu*` scripts are not yet executable (`chmod +x` not set), invoke the subcommand directly via `python3`:
  ```bash
  python3 /home/aesc/computer-use/bin/cu-desktop windows
  ```

## Subcommands (`~/computer-use/bin/cu`)

1. **`browser`** (`cu-browser`) — Warm reusable LibreWolf Marionette v3 controller (`127.0.0.1:28286`, isolated profile `~/computer-use/profile`, 15s action/pageload cap, `browser.lock`).
   - `start [--headless]`, `status`, `stop`
   - `goto <url>`, `eval <js>`, `text [selector]`, `click <selector> [--approved <id>] [--force-non-destructive]`, `fill <selector> <value> [--no-clear]`
   - `tabs`, `new-tab [url]`, `switch-tab <target>`, `close-tab [target]`, `screenshot <out_path>`, `batch --json '...' | --file <path|->`
2. **`desktop`** (`cu-desktop`) — Compositor-agnostic Wayland desktop wrapper (`umbriel`/`niri`/`mango`/`sway`/`hyprland`, serialized via `desktop.lock`, with blocked dangerous key-combo and protected Wayland shell guards).
   - `compositor`, `state`, `windows [--app-id ...] [--title ...] [--pid ...]`, `focus ...`, `close ... [--all]`
   - `screenshot <out_path> [--window focused|librewolf|<title>] [--ocr]` (uses `grim` + optional `tesseract` OCR)
   - `type <text> [--enter]`, `key <combo>` (e.g. `ctrl+l`, `enter`, `esc`), `click <x> <y> [--button left|right|middle] [--label ... --approved <id>]`, `launch [--expect-app-id ...] -- <cmd...>`
3. **`playbook`** (`cu-playbook`) — Fast prebuilt multi-step recipes:
   - `open-search <query_or_url> [--engine ddg|google|ytm] [--extract-text]`
   - `media <play|switch|pause|play-pause|next|prev|stop> [target] [--kill-all-librewolf]` (always stops active media and closes old media tabs/players first)
   - `fill-form [--url <url>] --fields '<json>' [--submit <sel>] [--result-selector <sel>] [--expect-text <str>] [--approved <id>]`
   - `download <url> [--selector <sel>] [--out-dir <dir>] [--filename <name>]` (tries Layer 1 `curl` first, then Layer 3 Marionette DOM click)
   - `tabs <list|open|switch|close|close-matching> [target]`
   - `window <list|focus|close> [--app-id librewolf] [--title ...] [--all]`
4. **`ladder`** (`cu-ladder`) — Escalation runner, impossible-gate report validator, and one-shot override prompt formatter:
   - `run --goal <goal> [--l1 <cmd>] [--l2 <cmd>] [--l3 <cmd>] [--l4 <cmd>] [--blocker ...] [--ask ...] [--json]`
   - `report --goal <goal> --attempts <json|-> --blocker <text> --ask <text> [--json]`
   - `ask-override --rule <rule> --goal <goal> --action <one_line_action> [--json]`
5. **`runjob`** (`cu-runjob`) — Detached `systemd-run --user` job wrapper with heartbeat, 2-stall escalation (`--max-stalls 2`), and stop:
   - `start --name <name> [--heartbeat-sec 5] [--max-stalls 2] [--state-cmd <cmd>] [--next-layer-cmd <cmd>] -- <cmd...>`
   - `status <job_id>`, `list`, `stop <job_id>`
6. **`gate`** (`cu-gate`) — Ask-before-destructive-click gate (`~/computer-use/state/approvals/`, exit code `42` when pending):
   - `check --action <act> --target <tgt> [--url ...] [--context ...] [--approved <id>] [--force]`
   - `list [--status pending|approved|denied|consumed]`, `show <id>`, `approve <id> --by roshrak`, `deny <id> --by roshrak`, `consume <id>`

## Fast Layers First (Escalation Order)

Always start at the fastest non-visual layer and escalate only when a lower layer fails or stalls:

1. **Layer 1 — Direct URL / CLI:** `curl`, direct API/HTTP fetch, or direct CLI launch (`cu playbook download` tries `curl` first).
2. **Layer 2 — CLI / D-Bus / Compositor IPC:** `playerctl`, `umbriel msg` / `niri msg` / `mmsg` / `swaymsg` / `hyprctl`, `wl-copy`/`wl-paste`, `cu desktop` / `cu playbook window`.
3. **Layer 3 — DOM (LibreWolf Marionette):** `cu browser` / `cu playbook` (`open-search`, `media`, `fill-form`, `tabs`, `download --selector`). Reuses one warm LibreWolf window/profile; never spawn pixel/vision loops for web pages.
4. **Layer 4 — Local OCR + Input (Fallback Only; NO `vision_analyze` spam):** `cu desktop screenshot ... --window ... --ocr` (local `tesseract`/`paddleocr`), `cu desktop key`, `cu desktop type`, `cu desktop click`. NEVER take full-screen `grim` screenshots of monitors (`eDP-1`/`HDMI-A-1`) + `vision_analyze` to check if a window is open or read text — use `cu desktop windows`/`state`, app logs, or local `--ocr` first. Reserve `vision_analyze` strictly for visual/pixel-only layout checks (single serialized call, downscaled JPEG, strictly routed to `aistudio2api` / `:8007`, NEVER `agy.hh18.dpdns.org`).
5. **Layer 5 — Ask Roshrak:** Only after Layers 1–4 are exhausted or when a non-hard rule blocks the remaining step.

For long or flaky tasks, run via `cu runjob start --max-stalls 2 --next-layer-cmd "<next_layer>" -- <cmd>` so two consecutive heartbeats with no state change automatically escalate to the next layer.

## Delivery & Anti-Replay Verification Rules

- **Kernel input is `delivered_unverified`:** `cu desktop type/key/click` and `uinput_type` returning exit `0` only prove kernel event injection, never UI delivery. Confirm with a fresh read (`cu desktop state`, `cu browser text`, `screenshot --ocr`, or app logs) before reporting success.
- **Never blind-retry on uncertain/mismatched delivery:** If `cu browser fill` reports `post_action_verification_mismatch` or an action times out, inspect live state first (app-reshaped value, newly opened modal/dialog, or occluded control) before retrying.
- **Secret-safe input:** Prefer `--stdin` on `cu browser fill` / `cu desktop type` for sensitive text so values never appear in `/proc/<pid>/cmdline`; use `browser_vault` / `browser_vault_enter_code` for credentials and 2FA.
- **Complex SPAs / Iframes / Modals:** Load `web-spa-automation-pitfalls` for React 5-event click sequences, native value setters, iframe switching/offsets, stacked `div[role="dialog"]` checks, and `xterm.js` focus.

## Never Call Impossible Early (`cu-ladder report`)

- Do **not** tell Roshrak a computer-use or browser-use task is impossible until every layer (1–4) has been tried and `cu-ladder report` validates the report (exit `0`, `may_call_impossible: true`):
  ```bash
  python3 /home/aesc/computer-use/bin/cu-ladder report \
    --goal "<goal>" \
    --attempts /path/to/attempts.json \
    --blocker "<rule or missing tool>" \
    --ask "<one-shot override or install request>"
  ```
- If any of `l1`–`l4` is missing, `cu-ladder report` exits `2` (`ERROR: untried layers ... — do not call impossible yet`).

## One-Shot Override Flow (`cu-ladder ask-override`)

- When a **non-GitHub rule** (e.g. `reuse-before-create`, `ask-before-destructive-click`, LibreWolf setting, hook false positive) is the **only** remaining blocker:
  1. Verify all faster untried layers were already attempted.
  2. Format the exact one-line prompt via `cu-ladder ask-override`:
     ```bash
     python3 /home/aesc/computer-use/bin/cu-ladder ask-override \
       --rule "<rule number or name>" \
       --goal "<goal>" \
       --action "<exact single action>"
     ```
  3. Post that single question to Roshrak and **wait**. Silence = no. Do not retry or work around while waiting.
  4. Roshrak's `yes` approves **that one action only** (never standing permission). After executing, verify state with a fresh observation and report intended action, raw result, and verified outcome separately.
- **Hard walls — NEVER overridden (even with approval):**
  - The Claude-only GitHub / `Roshrak/*` / `~/tonelico` repo restriction inside Claude (Tonelico) — `cu-ladder ask-override` refuses these with exit `3` (standalone AGY, Hermes, Codex, and OpenCode are not subject to Claude's repo block).
  - Secret scans, pre-commit/pre-push hooks, or canary stops (`--no-verify` or bypassing is forbidden), and never printing secrets, tokens, or `.env` contents.
