---
name: minecraft-client-launcher-ops
description: "Launch PrismLauncher Minecraft and verify focus and /spawn."
version: 1.0.0
author: Trong (aesc), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [minecraft, prismlauncher, niri, launch, spawn]
---

# Minecraft PrismLauncher & Single-Window Join Protocol

## When to Use
- Launching Minecraft (`Fabulously Optimized` instance in PrismLauncher), checking if Minecraft is running, focusing the Minecraft window across Sway/Hyprland/Niri, or executing the verified `/spawn` join flow.

## Tools & MCP Integration
- `mcp_minecraft_ops_mcp_mc_instance_status`: Checks PrismLauncher instances, running Java PID, and `latest.log`.
- `mcp_minecraft_ops_mcp_mc_launch_and_spawn`: Runs `~/vivian/launch_mc_and_spawn.py` with session lock and window focus verification.
- `mcp_minecraft_ops_mcp_mc_list_mods_and_packs`: Lists installed `.jar` mods, resourcepacks, and shaderpacks.

## Procedure
1. Check `mc_instance_status` first to see if Minecraft is already running (Reuse Before Create).
2. Verify the target server address from `servers.dat` or `~/vivian/launch_mc_and_spawn.py` before launching — for CFUK use `alt.crazy-fools.co.uk:25565` (the script default) or `crazy-fools.co.uk`; never guess `cfuk.org`, which fails Quick Play with `Unknown host`.
3. Launch via `mc_launch_and_spawn` or directly with `~/vivian/launch_mc_and_spawn.py --instance "Fabulously Optimized" --profile <account> --server alt.crazy-fools.co.uk:25565 --timeout 180` (the CLI flag is `--profile`, not `--account`, and supports Sway, Hyprland, and Niri).
4. Confirm join and `/spawn` via `mc_read_latest_log` (`joined Crazy-Fools.co.uk`, `Teleportation commencing...`, `Teleporting...`).
5. When verifying on-screen state or diagnosing a stalled join/teleport, capture only the Minecraft monitor (`grim -o <output> <path>`) and run local `mcp__paddleocr__ocr` to read Xaero's minimap coordinates and detect blocking modal screens (`Failed to Quick Play`, `Game Menu`, `Social Interactions`) without waiting on remote vision calls.
   - **Pitfall (Sway IPC piping):** Always verify `SWAYSOCK` (from `systemctl --user show-environment`) and check `swaymsg` exit status before piping output to JSON parsers — an unset or stale socket returns empty stdout and causes opaque `JSONDecodeError` failures.
   - **Pitfall (`uinput_type` virtual-keyboard attach delay):** Sway/libinput takes ~60ms after `UI_DEV_CREATE` to attach the virtual keyboard; always prefix `uinput_type` invocations with `sleep:300` (or longer) before `slash`/`t`/`esc` so the opening key is not dropped and subsequent letters (e.g. `p` in `spawn` opening Social Interactions) do not leak into gameplay.

## Verification
- Unique Minecraft window owns focus in an unlocked session, `latest.log` confirms server join and teleport, and minimap coordinates on the target monitor confirm arrival at spawn.
