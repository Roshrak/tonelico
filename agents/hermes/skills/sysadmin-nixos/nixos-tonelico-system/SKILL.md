---
name: nixos-tonelico-system
description: "Use when working on Trong's tonelico-nix NixOS system."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [nixos, tonelico, umbriel, noctalia, peripherals, claude, systemd, services]
---

# `tonelico-nix` System Inventory & Operating Rules

Authoritative machine map for Trong's Acer Swift SFG16-72 (`tonelico-nix`, NixOS, Linux `7.3.1`, user `aesc`). Use this immediately on any system query or host modification instead of re-discovering paths.

## When to Use
- Answering any question about Trong's laptop hardware, NixOS setup, WMs (`umbriel`, `niri`, `mango`, `sway`, `hyprland`, KDE), Noctalia shell, wireless peripherals, Claude CLI/Telegram bot, AGY Control routing, or local systemd/Docker services.
- Modifying system configs in `/home/aesc/tonelico/nixos/`, Noctalia theme profiles, or local agents.

## 1. NixOS Source of Truth & Rebuild Workflow
- **Git repository**: `/home/aesc/tonelico` (`github.com/Roshrak/tonelico.git`), Nix flake under `/home/aesc/tonelico/nixos/` (`flake` target: `/etc/nixos#tonelico`).
- **Mandatory NixOS edit flow**:
  1. Edit `/home/aesc/tonelico/nixos/...` first (NEVER edit `/etc/nixos` directly without updating `/home/aesc/tonelico/nixos/`).
  2. Check drift before syncing: `diff -rq --exclude='.git' /home/aesc/tonelico/nixos /etc/nixos` — if `/etc/nixos` carries newer unrelated edits, copy only the modified files (or merge first) instead of running a blind `rsync --delete` that would revert them. Otherwise sync with `sudo rsync -av --delete --exclude='.git' /home/aesc/tonelico/nixos/ /etc/nixos/`.
  3. Preview unit restarts with `sudo nixos-rebuild dry-activate --flake /etc/nixos#tonelico` before running `sudo nixos-rebuild switch --flake /etc/nixos#tonelico` — script-only edits under `home/files/bin/` only restart `home-manager-aesc.service` and leave `hermes-gateway.service` undisturbed.
  - **Pitfall (Inspecting built Nix binaries):** Never locate a newly built binary by sorting `/nix/store` paths by mtime (`find -printf '%T@'`) — every `/nix/store` entry has epoch mtime `1970-01-01`, so mtime sorting picks an arbitrary stale generation. Resolve the exact built paths from `/etc/nixos/result/etc/systemd/system/home-manager-aesc.service` -> `<hm-gen>/home-{files,path}`.
- **Commit hygiene**: Never add `Claude Co-Authored-By` trailers to `Roshrak/tonelico` commits.

## 2. Desktop WMs, File Managers & Noctalia Shell (`5.6.0`)
- **Active Wayland WMs (5)** + **DE (1)**:
  - `umbriel` (primary; IPC `WAYLAND_DISPLAY=wayland-0`, `UMBRIEL_SOCKET=/run/user/1000/umbriel-wayland-0.sock`, `umbriel windows` / `umbriel msg <action>`).
  - `niri`, `mango`, `sway`, `hyprland` (`HYPRLAND_INSTANCE_SIGNATURE` in newest `$XDG_RUNTIME_DIR/hypr/*`).
  - KDE Plasma (kept on default `dolphin` file manager).
- **Display Mode Switcher (`Super+P`)**: `display-mode-menu` (defined in `modules/desktop/shared/monitor-layout.nix` using `fuzzel`, `wl-mirror`, `wlr-randr`, `hyprctl`, `niri msg`) is bound to `Super+P` across all 5 Wayland WMs (`hyprland.lua`, `mango/config.conf`, `umbriel/config.toml`, `sway/config`, `niri/config.kdl`) with 4 modes: Extended (`HDMI-A-1` left + `eDP-1` right), Duplicate/Mirror, External Only, and Laptop Only. In `umbriel/config.toml`, `window-toggle-pinned` was moved to `Mod+Ctrl+P`. KDE Plasma uses its built-in `Super+P` Display Switcher OSD.
- **File Manager & `FileChooser` Portal**: `noctalia-dev/luciole` (`dev.noctalia.luciole.desktop`) handles `SUPER+E`, `inode/directory`, and `org.freedesktop.FileManager1` across all 5 WMs (`umbriel`, `niri`, `mango`, `sway`, `hyprland`), while `nautilus`, `localsearch`, and `tinysparql` are removed and KDE Plasma keeps `dolphin`. On Hyprland, `~/.config/xdg-desktop-portal/hyprland-portals.conf` overrides `org.freedesktop.impl.portal.FileChooser` to `gtk` (`xdg-desktop-portal-gtk`, Noctalia-themed via `~/.config/gtk-3.0/theme-active.css`) to avoid Luciole 0.1.0's see-through/scrollbar-overlap portal glitches over OpenGL/SDL windows.
  - **Pitfall (Empty Luciole `Places` sidebar):** Luciole strictly validates `~/.local/state/luciole/state.toml` and rejects any unknown top-level key (only `schema_version`, `places_customized`, `bookmarks`, `windows` are allowed); a single stale field aborts `StateStore::load()` before `PinService` loads XDG user dirs or `~/.config/gtk-3.0/bookmarks`, leaving `Places` blank with only `Drives`. Remove unknown keys from `state.toml` while preserving `0600` permissions, then `touch ~/.config/gtk-3.0/bookmarks` to trigger a live `PinService` reload.
- **Noctalia Shell (`5.6.0`)**:
  - `noctalia-profile <wm>` runs with `NOCTALIA_CONFIG_HOME=/home/aesc/.config/theme-profiles/<wm>/config-home` and `NOCTALIA_STATE_HOME=/home/aesc/.local/state/theme-profiles/<wm>` (or `<wm>/noctalia` on active `.noctalia-wrapp` processes; live state file is `settings.toml`, synced with `~/.config/theme-profiles/<wm>/noctalia-state/settings.toml` via `~/.local/bin/save-theme-profile`).
  - All 5 WM profiles include the shared `/home/aesc/.config/noctalia/config.toml` (plus `99-*.toml`, e.g. `99-comic-mono.toml` setting bar font `Comic Mono`, weight `500`). Put cross-WM bar/shell overrides in `config.toml` (e.g., `[widget.launcher]` `type = "text"`, `text = "aesc"`, `color = "primary"`, `[widget.launcher.actions] left = "panel-toggle launcher"`).
  - **Bar text & styling rule**: When replacing a bar icon with a word/label that must match the rest of the bar's font and theme palette (`primary` `#3584e4`, `secondary` `#1b467c`, `tertiary` `#ffffff`), use `type = "text"` with `text`, `color`, and `[widget.<name>.actions]` — do NOT use `type = "custom_button"` (forces bold/white button styling), `glyph = "<word>"` (icon-glyph path), or `custom_image` unless an image/picture is explicitly requested. Inspect `noctalia config export full --credentials omit` + `99-*.toml` and sample rendered pixel RGB values on a `grim` capture to confirm exact color/weight parity rather than relying on `vision_analyze` alone.
  - Inspect full effective schema with `NOCTALIA_CONFIG_HOME=/home/aesc/.config/theme-profiles/<wm>/config-home NOCTALIA_STATE_HOME=/home/aesc/.local/state/theme-profiles/<wm> noctalia config export full --credentials omit`, validate edits with `noctalia config validate <path>`, and hot-reload the running bar by reading `WAYLAND_DISPLAY`, `XDG_RUNTIME_DIR`, and `NOCTALIA_STATE_HOME` directly from `/proc/$(pgrep -x .noctalia-wrapp | head -n 1)/environ` before running `noctalia msg config-reload`.
  - Bar widgets (`[bar.default].start` / `.end`): start `['launcher', 'workspaces']` (`[widget.launcher]` supports default `glyph`/`custom_image`/`custom_image_colorize` or `type = "text"` / `"custom_button"` overrides with `[widget.launcher.actions]`); end `['media', 'tray', 'notifications', 'clipboard', 'network', 'bluetooth', 'local/peripheral-battery:peripheral-battery', 'battery', 'session']`.
  - Laptop battery warning threshold: `[battery].warning_threshold = 20` across all 5 WM Noctalia profiles; `/etc/UPower/UPower.conf` has `PercentageLow=20`.
- **Autostart**: Zalo desktop autostart disabled (`~/.config/autostart/zalo.desktop` removed; manual launch only via `~/.local/bin/zalo`).
- **Browsers (`modules/home/packages/browsers.nix`)**: LibreWolf (`programs.librewolf`) and Chromium (`pkgs.chromium` override with `--ozone-platform=wayland` and `--password-store=gnome-libsecret` — pinned so Chromium always uses `gnome-keyring-daemon` instead of auto-switching to KWallet 6 on KDE and wiping `v11` cookies saved under Wayland WMs).
- **Secret Portal & KWallet Disabled**: All sessions (all 5 Wayland WMs and KDE Plasma) route `org.freedesktop.impl.portal.Secret` to `gnome-keyring` in `modules/desktop/shared/portals.nix` (`pkgs.kdePackages.kwallet` excluded from `extraPortals`). In `modules/desktop/sessions/plasma.nix`, disable KWallet with `security.pam.services.kde.kwallet.enable = lib.mkForce false;` and `systemd.user.services.plasma-kwallet-pam.enable = lib.mkForce false;` (`lib.mkForce` is required because upstream `plasma6.nix` sets `kwallet.enable = true`), and keep `~/.config/kwalletrc` at `[Wallet]\nEnabled=false\nFirst Use=false`. Never re-enable KWallet — the user dislikes its prompts and it breaks cross-DE Chromium cookie decryption.
- **Wayland input & screenshots**: `TIOCSTI` disabled; use `/dev/uinput` (`EV_KEY`/`EV_ABS` for chords & clicks) or `~/.local/bin/uinput_type` (`type:`, `sleep:`, `enter` only). Screenshots via `WAYLAND_DISPLAY=... grim -o <output> <path>` (`-o` and `-g` are mutually exclusive; on multi-monitor Hyprland `eDP-1` is at `1920,0` when `HDMI-A-1` is at `0,60`, so `grim -g "0,0 ..."` misses `eDP-1`).

## 3. Wireless Peripherals & Battery Monitoring
- **Mouse (`ATK X1 SE Nearlink`, USB/HID `373b:1107`)**:
  - **Bluetooth** (`D5:E1:10:4E:A4:8B`): tracked natively via `BlueZ` -> `UPower`.
  - **2.4GHz / Wired**: custom out-of-tree kernel module `atk_info` (`surfaceflinger/atk-info` + `/home/aesc/tonelico/nixos/hosts/tonelico/atk-info-x1se.patch` adding `373b:1107`) declared in `hosts/tonelico/default.nix` and loaded via `systemd.services.atk-info` (`poll_interval_ms=30000`), exposing `/sys/class/power_supply/atk-battery-*` -> `UPower`.
- **Keyboard (`WOBKEY WAVE 75` / `RDMCTMZT` 2.4GHz dongle `36b0:3002`)**:
  - Receiver exposes vendor HID pages `0xFF60`/`0xFF00` with no host battery telemetry over 2.4GHz; check LED with `Fn + Space`, or pair over BLE for live `UPower` `%`.
- **CLI & Bar Plugin**:
  - `~/.local/bin/wireless-battery` (`--json` supported) aggregates `UPower` peripherals + USB 2.4GHz receivers.
  - Noctalia plugin `/home/aesc/tonelico/nixos/home/files/noctalia/plugins/peripheral-battery/` (`xdg.dataFile."noctalia/plugins/peripheral-battery"` -> `~/.local/share/noctalia/plugins/peripheral-battery/`) displays active peripherals on the bar (`20%` low alert, `10%` critical alert).

## 4. Claude Code (`2.1.316`), Telegram Bridge & Repo Guardrails
- **Dedicated Telegram Bot**: `Tonelico Claude` (`@tonelico_claude_x1_bot`), served by `/home/aesc/tonelico/nixos/home/files/bin/claude-telegram-bridge` + `systemd.user.services.claude-telegram-bridge` (declared in `modules/home/{scripts.nix,services/agents.nix}`).
  - Config/secrets (`0600`): `~/.claude/telegram-bridge/.env` (`CLAUDE_TG_BOT_TOKEN`, `CLAUDE_TG_ALLOWED_USER_ID=@TELEGRAM_USER_ID@`), session state in `~/.claude/telegram-bridge/state.json`, uploads in `inbox/`.
- **Hardcoded GitHub Repo Isolation (Claude-Only)**:
  - Applies **ONLY to Claude** (Claude Code / Tonelico and subagents/workers delegated by Claude) — standalone `agy` (Antigravity), Hermes (Morgan), Codex, and OpenCode are **NOT** bound by this restriction and can edit, commit, and push `/home/aesc/tonelico` and `Roshrak/*` repos directly.
  - On Claude: `~/.claude/settings.json` (`permissions.deny` using `//home/aesc/tonelico/**`, `gh *`, `git push*`, `github.com/Roshrak*`) + unconditional `PreToolUse` hook `~/.claude/hooks/protect-github-repos.py` block Claude Code (`bypassPermissions` included) and Claude-delegated `agy-control`/`serena` writes from touching `/home/aesc/tonelico` or any `Roshrak/*` repo/remote.
- **Claude Optimizations**:
  - NixOS packages (`modules/home/packages/development.nix`): `rtk`, `ast-grep` (invoke as `ast-grep`, never `sg`), `uv`, `ruff`, `nixd`, `pyright`, `typescript-language-server`, `lua-language-server`.
  - MCPs (`~/.claude.json`): `agy-control` (`--client claude`, state `~/.local/state/agy-control-mcp-claude`), `context7`, `serena`, `craft-anything`, `playwright` (uses `/run/current-system/sw/bin/chromium --headless`).
  - Plugins: `superpowers`, `code-simplifier`, `claude-md-management`, `hookify`, `session-report`, `pyright-lsp`, `typescript-lsp`, `lua-lsp`.

## 5. LLM Proxy Pools, Patched Hermes & AGY Control (`model-routing-v11`)
- **Active Inference Endpoints**:
  - **Centralized Antigravity Gateway (`agy-gateway`)**: `https://agy.hh18.dpdns.org` (primary Antigravity Tools endpoint for Hermes `agy-gateway`, Claude Code `ANTHROPIC_BASE_URL`, `agy` CLI `GOOGLE_GEMINI_BASE_URL`, OpenCode, and Craft Anything). Local `antigravity-manager` (`127.0.0.1:8045`, Docker `/home/aesc/agm-docker/compose.yml`) is stopped and disabled (`restart=no`, `auto_refresh=false`, `proxy.enabled=false`).
  - **Centralized `aistudio2api` Gateway**: `https://aistudio.hh18.dpdns.org` (`/v1` OpenAI, root Anthropic/Gemini; key `AISTUDIO2API_API_KEY` in `~/.hermes/.env` and `~/.config/environment.d/20-agy-gateway.conf`). Local `aistudio2api.service` (`127.0.0.1:2048`), `aistudio2api-watchdog.timer`, and `llm-proxies-autoupdate.timer` are stopped and disabled to avoid cookie rotation conflicts with HH18.
  - Auto-update timer: `llm-proxies-autoupdate.timer` (`~/.local/bin/update-llm-proxies.sh`, disabled while both local proxies are off).
- **Hermes CLI / Telegram / Discord Routing** (no Hydrogen/Neon workload split; global `agent.reasoning_effort: high` with per-model `agent.reasoning_overrides`; Antigravity Neon uses `xhigh`, AIStudio Neon uses `high`; `600s` stale/request timeouts so long thinking is not cut at `120s`; `gemini-4-argon-high` explicit-only; `3.8-flash` removed everywhere):
  1. `agy-gateway` (`https://agy.hh18.dpdns.org/v1`) `gemini-4-neon-xhigh`
  2. `aistudio2api` (`https://aistudio.hh18.dpdns.org/v1`) `gemini-4-neon-high`
  3. `agy-gateway` `gemini-4-hydrogen-xhigh`
  4. `aistudio2api` `gemini-4-hydrogen-high`
- **Hermes Cron Routing & NixOS Runtime Patching**:
  - Cron jobs stay unpinned in `~/.hermes/cron/jobs.json` and use cron-only fallback: `agy-gateway/gemini-4-hydrogen-medium` -> `aistudio2api/gemini-4-hydrogen-medium`.
  - `~/tonelico/nixos/modules/home/packages/ai.nix` rebuilds the `hermes-agent` wheel + sealed uv2nix venv with `patches/apply_cron_fallback_patch.py` (`cron/scheduler.py`) and `patches/apply_failover_hop_limit_patch.py` (`agent/turn_iteration_prep.py`, letting multi-hop fallback chains exceed `agent.api_max_retries: 1`), tested in `installCheckPhase` via `patches/test_cron_fallback_patch.py` under `python3 -I`.
  - `~/tonelico/nixos/modules/home/services/agents.nix` pins `ExecStart=` -> `~/.local/bin/hermes gateway run` in `systemd/user/hermes-gateway.service.d/10-home-manager.conf` so `hermes-gateway.service` loads the rebuilt patched Hermes package instead of a stale hardcoded Nix store python path.
  - No-activation build check: `nix build --no-link --print-out-paths 'path:/home/aesc/tonelico/nixos#nixosConfigurations.tonelico.config.home-manager.users.aesc.home.file.".local/bin/hermes".source'`.
- **Standalone `agy` CLI**: `~/.local/bin/agy` (mirrored in `~/tonelico/nixos/home/files/bin/agy`) defaults `AGY_RESPONSE_TIMEOUT` to `600` and routes via `GOOGLE_GEMINI_BASE_URL=https://agy.hh18.dpdns.org`.
- **AGY Control (`~/agy-control-mcp`) — `model-routing-v11` (Antigravity pool only, never `aistudio--` IDs, 600s silent-response timeouts)**:
  - Per-client routing across every tier (`fast`, `reasoning`, `expert`): Claude -> `gemini-4-neon-xhigh` then `gemini-4-hydrogen-xhigh`; Hermes -> newest Claude Opus High (`claude-opus-5-5-high`) then `claude-opus-4-6-thinking`; other clients (Codex, OpenCode, default) -> `claude-opus-5-5-high` then `claude-opus-4-6-thinking`. Stops and reports when a client's allowed models are unavailable.
  - `runner.ts` sets `AGY_CONTROL_NO_CASCADE=1` and `AGY_RESPONSE_TIMEOUT`/`AGY_CONTROL_IDLE_TIMEOUT` default `600`; `studyRunner.ts` also passes `AGY_RESPONSE_TIMEOUT` (default `600`) to spawned `agy` processes.
- **Discord Co-op (`~/discord-coop`)**: Morgan defaults to `neon` everywhere (`GUEST_MODEL`, `OWNER_MODEL`, `DEFAULT_MORGAN_MODEL`).

## 6. Other Active Local Services & Apps
- **Hermes**: `hermes-gateway.service`, `hermes-memory-guard.{path,timer}` (vault `~/.local/share/hermes-memory-vault/`), cleanup cron `~/.hermes/scripts/clean-system.py`, `agy-bridge.service`.
- **Craft Anything**: `v0.6.1` at `/home/aesc/.local/opt/craft-anything/` + `/home/aesc/.local/bin/craft-anything`, wired in Hermes + Claude MCPs.
- **CFUK & Minecraft**: Archive DB `~/CFUK/archive/cfuk_memory/cfuk_memory.db` (`cfuk-memory-sync.timer` -> direct writable `~/.local/bin/cfuk_memory_sync.py`, routing media vision analysis `agy-gateway gemini-4-neon-xhigh` -> `aistudio2api :2048 gemini-4-neon-high`, with `agy-gateway gemini-4-hydrogen-xhigh` -> `aistudio2api gemini-4-hydrogen-high` as automatic backup, `max_tokens: 4096`), auto-responder `~/.local/bin/{mc_chat_responder.py,cfuk_hermes_brain.py,mc_responder_ctl}` (`systemd` `mc-chat-responder.service`).
- **Document OCR**: Strictly on-demand (`~/.local/bin/scan_work_files.py` -> `~/scanned result/`).
