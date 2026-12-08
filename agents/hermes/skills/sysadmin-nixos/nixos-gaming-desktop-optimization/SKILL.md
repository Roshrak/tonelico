---
name: nixos-gaming-desktop-optimization
description: "Use when optimizing NixOS gaming and app launch speed."
version: 1.0.0
platforms: [linux]
metadata:
  hermes:
    tags: [nixos, gaming, optimization, performance, ntsync, wine, minecraft, niri]
    category: sysadmin-nixos
---

# NixOS Gaming & Desktop Performance Optimization

## When to Use
- Optimizing desktop app startup latency, compositor responsiveness, or CPU/disk/memory throughput on NixOS.
- Tuning Wine/Proton/DXVK games (such as Honkai: Star Rail via `honkers-railway-launcher`) or Java/Mesa games (such as Minecraft `Fabulously Optimized` via `PrismLauncher`) on Intel Meteor Lake / Arc integrated graphics.
- Auditing whether performance optimizations survived a `nixos-rebuild` or repository sync.

## Procedure

### 1. CPU Governor, HWP Boost & NVMe Queue Tuning (Live + Declarative)
1. Inspect live CPU governor, EPP, HWP boost, and NVMe queue settings:
```bash
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c
cat /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost
cat /sys/block/nvme0n1/queue/read_ahead_kb /sys/block/nvme0n1/queue/rq_affinity /sys/block/nvme0n1/queue/add_random
cat /proc/sys/vm/max_map_count
```
2. Apply live performance lock across all cores and NVMe block queue:
```bash
for gov in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo performance | sudo tee "$gov" >/dev/null; done
echo 1 | sudo tee /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost >/dev/null
powerprofilesctl set performance || true
echo 2048 | sudo tee /sys/block/nvme0n1/queue/read_ahead_kb >/dev/null
echo 2 | sudo tee /sys/block/nvme0n1/queue/rq_affinity >/dev/null
echo 0 | sudo tee /sys/block/nvme0n1/queue/add_random >/dev/null
echo 0 | sudo tee /sys/block/nvme0n1/queue/nomerges >/dev/null
sudo sysctl -w vm.max_map_count=2147483642 >/dev/null
```
3. Persist in `/etc/nixos/modules/features/gaming.nix` (`systemd.tmpfiles.rules`, `boot.kernel.sysctl."vm.max_map_count" = 2147483642;`, and `programs.gamemode.settings.general.defaultgov = "performance";`) AND copy the updated file to `/home/aesc/tonelico/nixos/modules/features/gaming.nix`.

### 2. Wine / DXVK / Honkai: Star Rail (`honkers-railway-launcher`) Optimization
1. Load the Linux `ntsync` kernel module for fast kernel-level NT synchronization:
```bash
sudo modprobe --dirname /run/booted-system/kernel-modules ntsync || sudo modprobe --dirname /run/current-system/kernel-modules ntsync
sudo chmod 0666 /dev/ntsync
```
2. Persist `"ntsync"` in `boot.kernelModules` (`hosts/tonelico/hardware-configuration.nix`) and `KERNEL=="ntsync", MODE="0666"` in `services.udev.extraRules` (`hosts/tonelico/input-devices.nix`), mirroring both files into `/home/aesc/tonelico/nixos/hosts/tonelico/`.
3. In `/home/aesc/.local/share/honkers-railway-launcher/config.json`:
   - Set `launcher.video_background = false`, `launcher.sophon.threads = 8`, `launcher.repairer.threads = 8`, `launcher.repairer.fast = true`.
   - Set `game.wine.sync = "NTSync"` and `game.enhancements.gamemode = true`.
   - Set `game.environment`:
     - `WINEDEBUG = "-all"` and `DXVK_LOG_LEVEL = "none"` (prevents synchronous stderr disk log spam that bloats `debug.log` by tens of megabytes and causes frame stutter).
     - `ANV_GPL = "true"`, `MESA_SHADER_CACHE_MAX_SIZE = "8G"`, `MESA_VK_WSI_PRESENT_MODE = "mailbox"`, `DXVK_STATE_CACHE = "1"`, `STAGING_SHARED_MEMORY = "1"`, `WINE_LARGE_ADDRESS_AWARE = "1"`.

### 3. Minecraft (`PrismLauncher` - `Fabulously Optimized`) Optimization & Wayland Compatibility
1. In each instance's `instance.cfg` (for example `/home/aesc/.local/share/PrismLauncher/instances/Fabulously Optimized/instance.cfg`):
   - Ensure `WrapperCommand` and `Env` are placed strictly under the `[General]` section (never under `[UI]`, which PrismLauncher ignores).
   - Set `Env={"SDL_VIDEO_DRIVER":"wayland","SDL_VIDEODRIVER":"wayland"}` (prevents SDL3 from falling back to XWayland on compositors like Niri or MangoWC that lack the `fifo-v1` protocol, avoiding `BackendCreationException: OpenGL is not supported`).
   - Set `MinMemAlloc=6144` and `MaxMemAlloc=6144` (or `4096` on secondary instances) with Generational ZGC flags (`-XX:+UnlockExperimentalVMOptions -XX:+UseZGC -XX:+UseCompactObjectHeaders -XX:+AlwaysPreTouch -XX:+DisableExplicitGC -XX:+ParallelRefProcEnabled -XX:+PerfDisableSharedMem -XX:+UseTransparentHugePages -XX:+AlwaysActAsServerClassMachine -XX:ConcGCThreads=2 -XX:ParallelGCThreads=4 -XX:ZAllocationSpikeTolerance=5.0`; omit `-XX:+UseStringDeduplication` when sizing concurrent/parallel ZGC threads explicitly).
   - Point `WrapperCommand=/home/aesc/.local/bin/minecraft-env-wrapper` directly at a single executable script (never a quoted multi-argument `env ...` command line, which PrismLauncher does not split through a shell). Inside that script, export `SDL_VIDEO_DRIVER=wayland`, `SDL_VIDEODRIVER=wayland`, `mesa_glthread=true`, `__GL_THREADED_OPTIMIZATIONS=1`, `MESA_NO_ERROR=1`, `MESA_SHADER_CACHE_MAX_SIZE=8G`, `vblank_mode=0`, and `ANV_GPL=true`, then `exec "$@"` directly when `EnableFeralGamemode=true` is already enabled in `instance.cfg` (avoid wrapping `gamemoderun` twice).
2. In `minecraft/config/modernfix-mixins.properties`:
   - Keep ModernFix defaults on beta or bleeding-edge Fabric packs unless each override is individually launch-tested; enabling `mixin.perf.dynamic_resources=true`, `mixin.perf.dynamic_entity_renderers=true`, or `mixin.perf.deduplicate_location=true` on unstable/beta packs can break `Polytone`, `Continuity`, or `Iris` and make the client unlaunchable.
3. In `minecraft/options.txt`, `minecraft/config/c2me.toml`, `minecraft/config/sodium-options.json`, `minecraft/config/bettergrass.json`, `minecraft/config/particle_core_config.toml`, and `minecraft/config/entityculling.json`:
   - Set `renderDistance:16` and `simulationDistance:10` (CFUK server maximum; only lower to `12`/`8` for extra iGPU headroom if requested), `biomeBlendRadius:0`, `mipmapLevels:1`, `menuBackgroundBlurriness:0`, `weatherRadius:3`, `maxAnisotropyBit:1`, `renderClouds:"false"`, `vignette:false`, `"betterSnowMode": "OFF"`, `"tracingDistance": 48`, and `particleRenderDistanceMultiplier = 0.75`. Keep `maxAnisotropyBit` within Minecraft `26.3`'s valid `[1:4]` range—setting `0` triggers an out-of-range option warning on launch.
   - On hybrid U-series CPUs (2 P-cores + E/LPE cores), cap `c2me.toml` `globalExecutorParallelism = "6"` and `sodium-options.json` `"chunk_builder_threads": 4` so background meshing/chunk workers do not starve the render thread.
   - In Hyprland (`modules/desktop/sessions/hyprland/hyprland.lua`), enable `render = { direct_scanout = 2 }` so fullscreen game windows scan out directly without compositor copy overhead.
4. **Launch Verification Gate (mandatory after any JVM, wrapper, or mod-config change):**
   - Discover the active compositor socket from `systemctl --user show-environment` (`WAYLAND_DISPLAY`, `DISPLAY`, `XDG_CURRENT_DESKTOP`) instead of hardcoding `wayland-1`.
   - Run an actual launch test (`prismlauncher --launch "<instance>"` — and if testing world-ticking/overlay mods, copy an existing save to a temporary `--world <temp>` and delete it afterward), wait for `Created window using SDL video driver: wayland` and `Overlay is removed!` in `logs/latest.log` with zero new `crash-reports/`, then stop the test process cleanly.

### 4. Desktop & Compositor App Launch Latency
1. Ensure `/home/aesc/.config/gtk-4.0/noctalia-extensions.css` exists (`touch`) so GTK4 apps do not log CSS import errors on startup.
2. In `/etc/nixos/home/files/config/niri/config.kdl` (and `/home/aesc/tonelico/nixos/home/files/config/niri/config.kdl`), include `animations { slowdown 0.35 }` and validate with `niri validate`.

## Pitfalls
- In PrismLauncher's `instance.cfg`, `WrapperCommand` and `Env` must reside strictly under `[General]`. If appended to the end of the file under `[UI]`, PrismLauncher parses them as UI properties and silently ignores them, skipping the environment wrapper entirely.
- Modern Fabric modpacks utilizing SDL3 (e.g. with Ixeris) query compositor support for `fifo-v1`. On compositors lacking this protocol (such as Niri), SDL3 silently downgrades to XWayland, where RenderPearl/LWJGL fails with `BackendCreationException: OpenGL is not supported`. Always pass `SDL_VIDEO_DRIVER=wayland` in instance `Env` to enforce native Wayland.
- On NixOS, SDL3 native file pickers (`SDL_ShowOpenFileDialog` via `xdg-desktop-portal`, e.g. Mapart Helper's "Import an image" button) fail silently when `libdbus-1.so.3` is missing from PrismLauncher's wrapped `LD_LIBRARY_PATH`. Add `pkgs.dbus.lib` to PrismLauncher's `additionalLibs` (`prismlauncher.override { additionalLibs = [ ... pkgs.dbus.lib ]; }`) in `modules/home/packages/gaming.nix` to fix portal dialogs permanently, or drag-and-drop files onto the mod screen when supported.
- Do not rely on `powerprofilesctl set performance` alone on `intel_pstate` — it only sets `energy_performance_preference` while leaving `scaling_governor` on `powersave`; write `performance` to all `/sys/devices/system/cpu/cpu*/cpufreq/scaling_governor` paths and `1` to `hwp_dynamic_boost`.
- Check `/sys/class/drm/card1/gt_RP*` before changing `gt_min_freq_mhz` — Intel Meteor Lake i915 only accepts hardware RP frequency bins (`800` / `1850` MHz) and rejects intermediate values like `1000`.
- Always mirror `/etc/nixos/` edits into `/home/aesc/tonelico/nixos/` — system rebuild/sync scripts overwrite `/etc/nixos/` from `~/tonelico` if changes exist only in `/etc/nixos/`.
- Modify `/etc/nixos/` via `terminal` (Python or `sudo`) because the `patch` tool refuses writes to `/etc/`.
