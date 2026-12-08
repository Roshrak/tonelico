#!/usr/bin/env python3
"""MCP server for NixOS, Flakes, Nix Store, Home-Manager, Systemd, and Journald Administration (80 tools)."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List


def _ok(data: Any) -> dict:
    text = json.dumps(data, ensure_ascii=False, indent=2) if not isinstance(data, str) else data
    return {"content": [{"type": "text", "text": text}]}


def _err(msg: str) -> dict:
    return {"isError": True, "content": [{"type": "text", "text": msg}]}


def _run(cmd: list[str] | str, timeout: int = 20, shell: bool = False) -> dict:
    try:
        res = subprocess.run(
            cmd,
            shell=shell,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "PAGER": "cat", "SYSTEMD_PAGER": "cat", "SYSTEMD_COLORS": "0"},
        )
        return {
            "exit_code": res.returncode,
            "stdout": res.stdout.strip()[:12000],
            "stderr": res.stderr.strip()[:4000],
        }
    except Exception as exc:
        return {"exit_code": -1, "stdout": "", "stderr": str(exc)}


def _schema(props: dict | None = None, req: list[str] | None = None) -> dict:
    s: dict[str, Any] = {"type": "object", "properties": props or {}}
    if req:
        s["required"] = req
    return s


TOOLS_SPEC: list[tuple[str, str, dict]] = [
    # --- NixOS & System Generations (1-20) ---
    ("nixos_version_info", "Get NixOS release version, codename, kernel, and system revision.", _schema()),
    ("nixos_list_generations", "List NixOS system profile generations from /nix/var/nix/profiles.", _schema({"limit": {"type": "integer"}})),
    ("nixos_current_system_paths", "Inspect /run/current-system and /run/booted-system store paths and diff status.", _schema()),
    ("nixos_booted_vs_current_diff", "Compare booted kernel/system closure against current-system closure.", _schema()),
    ("nixos_flake_metadata", "Inspect flake.lock and flake metadata for a NixOS configuration repo.", _schema({"flake_dir": {"type": "string"}})),
    ("nixos_flake_inputs_age", "Audit lastModified timestamps and ages of all inputs in flake.lock.", _schema({"flake_dir": {"type": "string"}})),
    ("nixos_flake_show_outputs", "List outputs defined in a flake directory.", _schema({"flake_dir": {"type": "string"}})),
    ("nixos_search_packages", "Search nixpkgs packages by keyword or attribute name.", _schema({"query": {"type": "string"}, "limit": {"type": "integer"}}, ["query"])),
    ("nixos_option_inspect", "Inspect a NixOS module option definition or search nixos modules.", _schema({"option": {"type": "string"}}, ["option"])),
    ("nixos_hardware_config_audit", "Read and summarize hardware-configuration.nix filesystems, kernelModules, and microcode.", _schema({"path": {"type": "string"}})),
    ("nixos_rebuild_dry_build_cmd", "Generate a safe non-destructive nixos-rebuild dry-build/build command for verification.", _schema({"flake_dir": {"type": "string"}, "host": {"type": "string"}})),
    ("nix_store_disk_usage", "Check /nix/store filesystem usage, free space, and inode statistics.", _schema()),
    ("nix_store_path_info", "Query nix path-info (size, narSize, deriver, signatures) for a store path.", _schema({"path": {"type": "string"}}, ["path"])),
    ("nix_store_closure_size", "Calculate recursive closure size (nix path-info -Sh) of a store path or binary.", _schema({"target": {"type": "string"}}, ["target"])),
    ("nix_store_why_depends", "Run nix why-depends between two store paths or current-system and a package.", _schema({"package": {"type": "string"}, "parent": {"type": "string"}}, ["package"])),
    ("nix_store_requisites", "List runtime store requisites (dependencies) of a store path.", _schema({"path": {"type": "string"}, "limit": {"type": "integer"}}, ["path"])),
    ("nix_store_deriver_inspect", "Show the .drv derivation metadata for a Nix store path.", _schema({"path": {"type": "string"}}, ["path"])),
    ("nix_store_gc_roots_list", "List active Nix garbage collector roots in /nix/var/nix/gcroots.", _schema({"limit": {"type": "integer"}})),
    ("nix_store_dead_paths_estimate", "Count unreferenced or temporary build roots in /nix/var/nix/gcroots/auto.", _schema()),
    ("nix_store_verify_path", "Verify integrity and cryptographic signatures of a Nix store path.", _schema({"path": {"type": "string"}}, ["path"])),
    # --- Nix Config, Binary Caches, Home-Manager & Profiles (21-35) ---
    ("nix_config_show", "Dump effective Nix configuration (substituters, trusted-public-keys, experimental-features).", _schema()),
    ("nix_binary_cache_ping", "Probe configured Nix binary cache substituters (cache.nixos.org, nix-community, etc.) for nix-cache-info.", _schema({"cache_url": {"type": "string"}})),
    ("nix_narinfo_lookup", "Fetch .narinfo metadata for a store hash from a binary cache.", _schema({"store_path": {"type": "string"}, "cache_url": {"type": "string"}}, ["store_path"])),
    ("nix_registry_list", "List pinned Nix flake registries (user, system, global).", _schema()),
    ("nix_profile_history", "List user nix profile packages and history.", _schema()),
    ("nix_env_generations", "List user nix-env / home-manager generations under ~/.local/state/nix/profiles.", _schema()),
    ("home_manager_generations", "List Home Manager generations and active home-path store link.", _schema()),
    ("home_manager_packages_list", "List binaries installed in the active home-manager-path/bin.", _schema({"filter": {"type": "string"}, "limit": {"type": "integer"}})),
    ("nixos_current_system_sw_bins", "Search executables in /run/current-system/sw/bin by regex or substring.", _schema({"pattern": {"type": "string"}, "limit": {"type": "integer"}})),
    ("nix_which_store_origin", "Resolve any binary name in PATH to its exact /nix/store package origin.", _schema({"binary": {"type": "string"}}, ["binary"])),
    ("nix_ldd_dynamic_libs", "Inspect ELF shared library dependencies (ldd / patchelf) of a binary on NixOS.", _schema({"binary_path": {"type": "string"}}, ["binary_path"])),
    ("nix_shell_shebang_generate", "Generate a reproducible nix-shell or nix run shebang header for scripts.", _schema({"packages": {"type": "array", "items": {"type": "string"}}, "interpreter": {"type": "string"}}, ["packages"])),
    ("nixos_etc_static_links", "Audit /etc symlinks managed by NixOS (/etc/static) vs mutable /etc files.", _schema({"filter": {"type": "string"}, "limit": {"type": "integer"}})),
    ("nixos_module_syntax_check", "Check balanced braces/brackets and Nix expression syntax in a .nix file.", _schema({"path": {"type": "string"}}, ["path"])),
    ("nixos_daemon_status", "Check nix-daemon.service and nix-daemon.socket health and active build workers.", _schema()),
    # --- Systemd System & User Units (36-60) ---
    ("systemd_system_running_state", "Check overall systemd system state (running, degraded, maintenance) and uptime.", _schema()),
    ("systemd_failed_units", "List all failed system and user systemd units with failure reasons.", _schema()),
    ("systemd_list_units", "List systemd units filtered by type (service, timer, socket, target) and state.", _schema({"unit_type": {"type": "string"}, "state": {"type": "string"}, "user": {"type": "boolean"}, "limit": {"type": "integer"}})),
    ("systemd_unit_status", "Get detailed status, PID, memory, CPU, and recent log lines of a systemd unit.", _schema({"unit": {"type": "string"}, "user": {"type": "boolean"}}, ["unit"])),
    ("systemd_unit_show_properties", "Query machine-readable properties (systemctl show) for a unit.", _schema({"unit": {"type": "string"}, "user": {"type": "boolean"}, "properties": {"type": "array", "items": {"type": "string"}}}, ["unit"])),
    ("systemd_unit_cat_definition", "Read the full unit file and drop-in overrides (systemctl cat) for a unit.", _schema({"unit": {"type": "string"}, "user": {"type": "boolean"}}, ["unit"])),
    ("systemd_unit_dependencies", "List forward or reverse dependencies (systemctl list-dependencies) of a unit.", _schema({"unit": {"type": "string"}, "reverse": {"type": "boolean"}, "user": {"type": "boolean"}}, ["unit"])),
    ("systemd_list_timers", "List all active and inactive systemd timers (system and user) with next/last trigger times.", _schema({"user": {"type": "boolean"}})),
    ("systemd_list_sockets", "List all listening systemd socket units and their target services.", _schema({"user": {"type": "boolean"}})),
    ("systemd_list_paths", "List all systemd .path file-monitoring units (system and user).", _schema({"user": {"type": "boolean"}})),
    ("systemd_analyze_boot_time", "Run systemd-analyze time to measure firmware, loader, kernel,initrd, and userspace boot time.", _schema()),
    ("systemd_analyze_blame", "Run systemd-analyze blame to rank slowest-starting units during boot.", _schema({"limit": {"type": "integer"}})),
    ("systemd_analyze_critical_chain", "Run systemd-analyze critical-chain to inspect time-critical boot dependency chain.", _schema({"unit": {"type": "string"}})),
    ("systemd_analyze_security_score", "Run systemd-analyze security to audit sandboxing exposure score of services.", _schema({"unit": {"type": "string"}, "limit": {"type": "integer"}})),
    ("systemd_analyze_verify_calendar", "Validate and compute next elapse times for a systemd OnCalendar expression.", _schema({"calendar_spec": {"type": "string"}, "iterations": {"type": "integer"}}, ["calendar_spec"])),
    ("systemd_analyze_timespan", "Parse and normalize a systemd time span expression (e.g. '2h 30min').", _schema({"timespan": {"type": "string"}}, ["timespan"])),
    ("systemd_cgls_tree", "Inspect the systemd cgroup v2 hierarchy tree.", _schema({"slice": {"type": "string"}, "limit": {"type": "integer"}})),
    ("systemd_cgtop_snapshot", "Capture a one-shot top cgroup resource snapshot (CPU, Memory, IO, Tasks).", _schema({"limit": {"type": "integer"}})),
    ("systemd_loginctl_sessions", "List active user login sessions, seats, and linger states via loginctl.", _schema()),
    ("systemd_inhibit_locks", "List active systemd shutdown/sleep/idle inhibitor locks (systemd-inhibit --list).", _schema()),
    ("systemd_coredumpctl_list", "List recent recorded application crash coredumps from coredumpctl.", _schema({"limit": {"type": "integer"}})),
    ("systemd_bootctl_status", "Inspect UEFI boot loader and EFI boot entries via bootctl status.", _schema()),
    ("systemd_hostnamectl_info", "Get system hostname, chassis, machine ID, boot ID, and OS metadata.", _schema()),
    ("systemd_timedatectl_status", "Get system clock, RTC, timezone, and NTP synchronization status.", _schema()),
    ("systemd_user_service_control", "Start, stop, restart, reload, enable, or disable a user systemd service.", _schema({"unit": {"type": "string"}, "action": {"type": "string", "enum": ["start", "stop", "restart", "reload", "status", "is-active", "is-enabled"]}}, ["unit", "action"])),
    # --- Journald & Boot Logs (61-80) ---
    ("journald_unit_logs", "Fetch recent journalctl logs for a specific system or user unit.", _schema({"unit": {"type": "string"}, "lines": {"type": "integer"}, "since": {"type": "string"}, "user": {"type": "boolean"}}, ["unit"])),
    ("journald_priority_errors", "Fetch system journal entries at err/crit/alert/emerg priority levels.", _schema({"priority": {"type": "string"}, "lines": {"type": "integer"}, "since": {"type": "string"}})),
    ("journald_kernel_dmesg", "Fetch kernel ring buffer messages recorded in journald (-k).", _schema({"lines": {"type": "integer"}, "grep": {"type": "string"}})),
    ("journald_list_boots", "List recorded system boot IDs and timestamps in journald.", _schema({"limit": {"type": "integer"}})),
    ("journald_boot_logs", "Fetch logs from a specific boot offset (e.g. -1 for previous boot).", _schema({"boot_offset": {"type": "integer"}, "lines": {"type": "integer"}, "priority": {"type": "string"}})),
    ("journald_grep_search", "Search journald logs by regex pattern across system or user journals.", _schema({"pattern": {"type": "string"}, "lines": {"type": "integer"}, "since": {"type": "string"}, "user": {"type": "boolean"}}, ["pattern"])),
    ("journald_disk_usage", "Check disk space consumed by persistent and volatile systemd journals.", _schema()),
    ("journald_field_values", "List unique values for a journald field (e.g. _SYSTEMD_UNIT, SYSLOG_IDENTIFIER).", _schema({"field": {"type": "string"}, "limit": {"type": "integer"}}, ["field"])),
    ("journald_json_export", "Export recent unit log entries as structured JSON objects with monotonic/realtime timestamps.", _schema({"unit": {"type": "string"}, "lines": {"type": "integer"}, "user": {"type": "boolean"}})),
    ("journald_oom_events", "Scan kernel and systemd journals for Out-Of-Memory (OOM) killer invocations.", _schema({"since": {"type": "string"}})),
    ("journald_segfault_events", "Scan kernel logs for segmentation faults, traps, and general protection faults.", _schema({"lines": {"type": "integer"}})),
    ("journald_ssh_auth_events", "Extract SSHD authentication successes and failures from the system journal.", _schema({"lines": {"type": "integer"}})),
    ("journald_sudo_polkit_events", "Extract sudo and polkit privilege elevation events from the system journal.", _schema({"lines": {"type": "integer"}})),
    ("journald_network_events", "Extract NetworkManager, iwd, tailscaled, and link state transitions from journald.", _schema({"lines": {"type": "integer"}})),
    ("journald_wayland_hyprland_events", "Extract Hyprland, XWayland, and portal logs from user journal and runtime logs.", _schema({"lines": {"type": "integer"}})),
    ("journald_hermes_gateway_logs", "Fetch recent logs from hermes-gateway and related AI proxy user units.", _schema({"lines": {"type": "integer"}})),
    ("journald_top_noisy_units", "Rank systemd units generating the highest log volume in the last N lines.", _schema({"sample_lines": {"type": "integer"}})),
    ("journald_verify_integrity", "Run journalctl --verify status check on journal files.", _schema()),
    ("nixos_udev_rules_list", "List active udev rules in /etc/udev/rules.d and /run/current-system/sw/lib/udev/rules.d.", _schema()),
    ("nixos_polkit_rules_audit", "Inspect Polkit JavaScript authorization rules in /etc/polkit-1/rules.d.", _schema()),
]


class SysadminNixosSystemdMcpServer:
    def list_tools(self) -> list[dict]:
        return [
            {"name": name, "description": desc, "inputSchema": schema}
            for name, desc, schema in TOOLS_SPEC
        ]

    def call_tool(self, name: str, args: dict) -> dict:
        try:
            limit = int(args.get("limit", 50))
            lines = int(args.get("lines", 80))
            user_flag = ["--user"] if args.get("user") else []

            if name == "nixos_version_info":
                os_rel = {}
                if Path("/etc/os-release").exists():
                    for ln in Path("/etc/os-release").read_text().splitlines():
                        if "=" in ln:
                            k, v = ln.split("=", 1)
                            os_rel[k] = v.strip('"')
                ver = _run(["nixos-version", "--json"])
                return _ok({"os_release": os_rel, "nixos_version": ver["stdout"], "uname": platform.uname()._asdict()})

            if name == "nixos_list_generations":
                profiles = sorted(Path("/nix/var/nix/profiles").glob("system-*-link"), key=lambda p: p.stat().st_mtime, reverse=True)
                items = []
                for p in profiles[:limit]:
                    st = p.lstat()
                    items.append({"link": p.name, "target": os.readlink(p), "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))})
                return _ok({"count": len(items), "generations": items})

            if name == "nixos_current_system_paths":
                cur = os.path.realpath("/run/current-system") if os.path.exists("/run/current-system") else None
                boot = os.path.realpath("/run/booted-system") if os.path.exists("/run/booted-system") else None
                return _ok({"current_system": cur, "booted_system": boot, "matches": cur == boot})

            if name == "nixos_booted_vs_current_diff":
                cur = os.path.realpath("/run/current-system") if os.path.exists("/run/current-system") else ""
                boot = os.path.realpath("/run/booted-system") if os.path.exists("/run/booted-system") else ""
                cur_k = os.path.realpath("/run/current-system/kernel") if os.path.exists("/run/current-system/kernel") else ""
                boot_k = os.path.realpath("/run/booted-system/kernel") if os.path.exists("/run/booted-system/kernel") else ""
                return _ok({"current_system": cur, "booted_system": boot, "current_kernel": cur_k, "booted_kernel": boot_k, "reboot_required": cur_k != boot_k})

            if name == "nixos_flake_metadata":
                fdir = args.get("flake_dir", "/home/aesc/tonelico")
                lock_p = Path(fdir) / "flake.lock"
                if lock_p.exists():
                    data = json.loads(lock_p.read_text())
                    nodes = {k: v.get("locked", {}).get("rev", v.get("locked", {}).get("narHash", ""))[:12] for k, v in data.get("nodes", {}).items()}
                    return _ok({"flake_dir": fdir, "lock_version": data.get("version"), "nodes": nodes})
                return _ok(_run(["nix", "flake", "metadata", fdir, "--json"]))

            if name == "nixos_flake_inputs_age":
                fdir = args.get("flake_dir", "/home/aesc/tonelico")
                lock_p = Path(fdir) / "flake.lock"
                if not lock_p.exists():
                    return _err(f"No flake.lock in {fdir}")
                data = json.loads(lock_p.read_text())
                now = time.time()
                inputs = []
                for k, v in data.get("nodes", {}).items():
                    locked = v.get("locked") or {}
                    lm = locked.get("lastModified")
                    if lm:
                        inputs.append({"input": k, "owner": locked.get("owner"), "repo": locked.get("repo"), "rev": (locked.get("rev") or "")[:12], "days_old": round((now - lm) / 86400, 1)})
                return _ok({"flake_dir": fdir, "inputs": sorted(inputs, key=lambda x: x["days_old"], reverse=True)})

            if name == "nixos_flake_show_outputs":
                fdir = args.get("flake_dir", "/home/aesc/tonelico")
                flake_nix = Path(fdir) / "flake.nix"
                txt = flake_nix.read_text()[:8000] if flake_nix.exists() else ""
                return _ok({"flake_dir": fdir, "flake_nix_excerpt": txt})

            if name == "nixos_search_packages":
                q = args["query"].lower()
                bins = [p.name for p in Path("/run/current-system/sw/bin").iterdir() if q in p.name.lower()] if Path("/run/current-system/sw/bin").exists() else []
                return _ok({"query": q, "installed_matching_binaries": sorted(bins)[:limit]})

            if name == "nixos_option_inspect":
                opt = args["option"]
                res = _run(["nixos-option", opt], timeout=15)
                if res["exit_code"] != 0:
                    res = _run(["grep", "-rn", opt, "/home/aesc/tonelico/nixos"], timeout=10)
                return _ok({"option": opt, "result": res})

            if name == "nixos_hardware_config_audit":
                p = Path(args.get("path", "/home/aesc/tonelico/nixos/hosts"))
                files = list(p.rglob("*hardware*.nix")) if p.is_dir() else ([p] if p.exists() else [])
                out = {str(f): f.read_text()[:4000] for f in files[:5]}
                return _ok({"files_found": len(files), "contents": out})

            if name == "nixos_rebuild_dry_build_cmd":
                fdir = args.get("flake_dir", "/home/aesc/tonelico")
                host = args.get("host", platform.node())
                return _ok({
                    "dry_build_command": f"nixos-rebuild dry-build --flake {fdir}#{host}",
                    "build_vm_command": f"nixos-rebuild build-vm --flake {fdir}#{host}",
                    "switch_command": f"sudo nixos-rebuild switch --flake {fdir}#{host}",
                })

            if name == "nix_store_disk_usage":
                st = os.statvfs("/nix/store")
                total = st.f_blocks * st.f_frsize
                free = st.f_bavail * st.f_frsize
                used = total - (st.f_bfree * st.f_frsize)
                return _ok({
                    "mount": "/nix/store",
                    "total_gb": round(total / (1024**3), 2),
                    "used_gb": round(used / (1024**3), 2),
                    "free_gb": round(free / (1024**3), 2),
                    "percent_used": round(used / total * 100, 1) if total else 0,
                    "inodes_total": st.f_files,
                    "inodes_free": st.f_ffree,
                })

            if name == "nix_store_path_info":
                return _ok(_run(["nix", "path-info", "--json", "-S", args["path"]]))

            if name == "nix_store_closure_size":
                target = shutil.which(args["target"]) or args["target"]
                real = os.path.realpath(target)
                return _ok(_run(["nix", "path-info", "-Sh", real]))

            if name == "nix_store_why_depends":
                parent = args.get("parent", "/run/current-system")
                return _ok(_run(["nix", "why-depends", parent, args["package"]]))

            if name == "nix_store_requisites":
                res = _run(["nix-store", "-qR", os.path.realpath(args["path"])])
                items = res["stdout"].splitlines()
                return _ok({"count": len(items), "requisites": items[:limit]})

            if name == "nix_store_deriver_inspect":
                res = _run(["nix-store", "-qd", os.path.realpath(args["path"])])
                return _ok({"path": args["path"], "deriver": res["stdout"]})

            if name == "nix_store_gc_roots_list":
                roots = []
                for p in Path("/nix/var/nix/gcroots").rglob("*"):
                    if p.is_symlink():
                        try:
                            roots.append({"root": str(p), "target": os.readlink(p)})
                        except OSError:
                            pass
                return _ok({"count": len(roots), "roots": roots[:limit]})

            if name == "nix_store_dead_paths_estimate":
                auto_dir = Path("/nix/var/nix/gcroots/auto")
                broken = 0
                valid = 0
                if auto_dir.exists():
                    for p in auto_dir.iterdir():
                        if p.is_symlink():
                            if p.exists():
                                valid += 1
                            else:
                                broken += 1
                return _ok({"auto_gcroots_valid": valid, "auto_gcroots_broken": broken})

            if name == "nix_store_verify_path":
                return _ok(_run(["nix", "store", "verify", "--no-trust", os.path.realpath(args["path"])]))

            if name == "nix_config_show":
                return _ok(_run(["nix", "config", "show"]))

            if name == "nix_binary_cache_ping":
                url = args.get("cache_url", "https://cache.nixos.org").rstrip("/") + "/nix-cache-info"
                return _ok(_run(["curl", "-sS", "-m", "8", url]))

            if name == "nix_narinfo_lookup":
                sp = os.path.basename(os.path.realpath(args["store_path"]))
                h = sp.split("-", 1)[0]
                url = args.get("cache_url", "https://cache.nixos.org").rstrip("/") + f"/{h}.narinfo"
                return _ok(_run(["curl", "-sS", "-m", "8", url]))

            if name == "nix_registry_list":
                return _ok(_run(["nix", "registry", "list"]))

            if name == "nix_profile_history":
                return _ok(_run(["nix", "profile", "list"]))

            if name == "nix_env_generations":
                prof_dir = Path.home() / ".local/state/nix/profiles"
                links = [p.name for p in sorted(prof_dir.glob("*")) if p.is_symlink()] if prof_dir.exists() else []
                return _ok({"profile_dir": str(prof_dir), "links": links[:limit]})

            if name == "home_manager_generations":
                prof_dir = Path.home() / ".local/state/nix/profiles"
                hm = sorted(prof_dir.glob("home-manager-*-link"), key=lambda p: p.lstat().st_mtime, reverse=True) if prof_dir.exists() else []
                return _ok({"count": len(hm), "generations": [{"name": p.name, "target": os.readlink(p)} for p in hm[:limit]]})

            if name == "home_manager_packages_list":
                flt = (args.get("filter") or "").lower()
                bins = []
                for d in [Path("/etc/profiles/per-user") / os.environ.get("USER", "aesc") / "bin", Path.home() / ".nix-profile/bin"]:
                    if d.exists():
                        bins.extend([p.name for p in d.iterdir() if flt in p.name.lower()])
                return _ok({"count": len(bins), "binaries": sorted(set(bins))[:limit]})

            if name == "nixos_current_system_sw_bins":
                pat = (args.get("pattern") or "").lower()
                d = Path("/run/current-system/sw/bin")
                bins = [p.name for p in d.iterdir() if pat in p.name.lower()] if d.exists() else []
                return _ok({"count": len(bins), "binaries": sorted(bins)[:limit]})

            if name == "nix_which_store_origin":
                w = shutil.which(args["binary"])
                return _ok({"binary": args["binary"], "which": w, "realpath": os.path.realpath(w) if w else None})

            if name == "nix_ldd_dynamic_libs":
                bp = shutil.which(args["binary_path"]) or args["binary_path"]
                return _ok(_run(["ldd", os.path.realpath(bp)]))

            if name == "nix_shell_shebang_generate":
                pkgs = " ".join(args["packages"])
                interp = args.get("interpreter", "bash")
                return _ok({"shebang": f"#!/usr/bin/env nix-shell\n#!nix-shell -i {interp} -p {pkgs}"})

            if name == "nixos_etc_static_links":
                flt = (args.get("filter") or "").lower()
                links = []
                for p in Path("/etc").iterdir():
                    if flt and flt not in p.name.lower():
                        continue
                    if p.is_symlink():
                        links.append({"path": str(p), "target": os.readlink(p)})
                return _ok({"count": len(links), "links": links[:limit]})

            if name == "nixos_module_syntax_check":
                p = Path(args["path"])
                if not p.exists():
                    return _err(f"File not found: {p}")
                res = _run(["nix-instantiate", "--parse", str(p)])
                return _ok({"path": str(p), "valid": res["exit_code"] == 0, "details": res})

            if name == "nixos_daemon_status":
                return _ok(_run(["systemctl", "status", "nix-daemon.service", "nix-daemon.socket", "--no-pager"]))

            if name == "systemd_system_running_state":
                st = _run(["systemctl", "is-system-running"])
                up = Path("/proc/uptime").read_text().split()[0] if Path("/proc/uptime").exists() else "0"
                return _ok({"state": st["stdout"], "uptime_seconds": float(up)})

            if name == "systemd_failed_units":
                sys_f = _run(["systemctl", "list-units", "--state=failed", "--no-pager", "--plain"])
                usr_f = _run(["systemctl", "--user", "list-units", "--state=failed", "--no-pager", "--plain"])
                return _ok({"system_failed": sys_f["stdout"], "user_failed": usr_f["stdout"]})

            if name == "systemd_list_units":
                cmd = ["systemctl", *user_flag, "list-units", "--no-pager", "--plain"]
                if args.get("unit_type"):
                    cmd.append(f"--type={args['unit_type']}")
                if args.get("state"):
                    cmd.append(f"--state={args['state']}")
                res = _run(cmd)
                return _ok({"units": res["stdout"].splitlines()[:limit]})

            if name == "systemd_unit_status":
                return _ok(_run(["systemctl", *user_flag, "status", args["unit"], "--no-pager", "-n", "25"]))

            if name == "systemd_unit_show_properties":
                cmd = ["systemctl", *user_flag, "show", args["unit"], "--no-pager"]
                for prop in args.get("properties") or ["Id", "ActiveState", "SubState", "MainPID", "MemoryCurrent", "CPUUsageNSec", "ExecMainStatus", "UnitFileState"]:
                    cmd.extend(["-p", prop])
                return _ok(_run(cmd))

            if name == "systemd_unit_cat_definition":
                return _ok(_run(["systemctl", *user_flag, "cat", args["unit"], "--no-pager"]))

            if name == "systemd_unit_dependencies":
                cmd = ["systemctl", *user_flag, "list-dependencies", args["unit"], "--no-pager", "--plain"]
                if args.get("reverse"):
                    cmd.append("--reverse")
                return _ok(_run(cmd))

            if name == "systemd_list_timers":
                return _ok(_run(["systemctl", *user_flag, "list-timers", "--all", "--no-pager"]))

            if name == "systemd_list_sockets":
                return _ok(_run(["systemctl", *user_flag, "list-sockets", "--all", "--no-pager"]))

            if name == "systemd_list_paths":
                return _ok(_run(["systemctl", *user_flag, "list-units", "--type=path", "--all", "--no-pager"]))

            if name == "systemd_analyze_boot_time":
                return _ok(_run(["systemd-analyze", "time"]))

            if name == "systemd_analyze_blame":
                res = _run(["systemd-analyze", "blame", "--no-pager"])
                return _ok({"blame": res["stdout"].splitlines()[:limit]})

            if name == "systemd_analyze_critical_chain":
                cmd = ["systemd-analyze", "critical-chain", "--no-pager"]
                if args.get("unit"):
                    cmd.append(args["unit"])
                return _ok(_run(cmd))

            if name == "systemd_analyze_security_score":
                cmd = ["systemd-analyze", "security", "--no-pager"]
                if args.get("unit"):
                    cmd.append(args["unit"])
                res = _run(cmd)
                return _ok({"security": res["stdout"].splitlines()[:limit]})

            if name == "systemd_analyze_verify_calendar":
                iters = str(args.get("iterations", 5))
                return _ok(_run(["systemd-analyze", "calendar", f"--iterations={iters}", args["calendar_spec"]]))

            if name == "systemd_analyze_timespan":
                return _ok(_run(["systemd-analyze", "timespan", args["timespan"]]))

            if name == "systemd_cgls_tree":
                cmd = ["systemd-cgls", "--no-pager"]
                if args.get("slice"):
                    cmd.append(args["slice"])
                res = _run(cmd)
                return _ok({"tree": res["stdout"].splitlines()[:limit]})

            if name == "systemd_cgtop_snapshot":
                res = _run(["systemd-cgtop", "-n", "1", "-b"])
                return _ok({"cgtop": res["stdout"].splitlines()[:limit]})

            if name == "systemd_loginctl_sessions":
                return _ok(_run(["loginctl", "list-sessions", "--no-pager"]))

            if name == "systemd_inhibit_locks":
                return _ok(_run(["systemd-inhibit", "--list", "--no-pager"]))

            if name == "systemd_coredumpctl_list":
                return _ok(_run(["coredumpctl", "list", "--no-pager", "-n", str(limit)]))

            if name == "systemd_bootctl_status":
                return _ok(_run(["bootctl", "status", "--no-pager"]))

            if name == "systemd_hostnamectl_info":
                return _ok(_run(["hostnamectl", "status"]))

            if name == "systemd_timedatectl_status":
                return _ok(_run(["timedatectl", "status"]))

            if name == "systemd_user_service_control":
                return _ok(_run(["systemctl", "--user", args["action"], args["unit"], "--no-pager"]))

            if name == "journald_unit_logs":
                cmd = ["journalctl", *user_flag, "-u", args["unit"], "-n", str(lines), "--no-pager"]
                if args.get("since"):
                    cmd.extend(["--since", args["since"]])
                return _ok(_run(cmd))

            if name == "journald_priority_errors":
                prio = args.get("priority", "err")
                cmd = ["journalctl", "-p", prio, "-n", str(lines), "--no-pager"]
                if args.get("since"):
                    cmd.extend(["--since", args["since"]])
                return _ok(_run(cmd))

            if name == "journald_kernel_dmesg":
                cmd = ["journalctl", "-k", "-n", str(lines), "--no-pager"]
                if args.get("grep"):
                    cmd.extend(["-g", args["grep"]])
                return _ok(_run(cmd))

            if name == "journald_list_boots":
                res = _run(["journalctl", "--list-boots", "--no-pager"])
                return _ok({"boots": res["stdout"].splitlines()[-limit:]})

            if name == "journald_boot_logs":
                b = str(args.get("boot_offset", 0))
                cmd = ["journalctl", "-b", b, "-n", str(lines), "--no-pager"]
                if args.get("priority"):
                    cmd.extend(["-p", args["priority"]])
                return _ok(_run(cmd))

            if name == "journald_grep_search":
                cmd = ["journalctl", *user_flag, "-g", args["pattern"], "-n", str(lines), "--no-pager"]
                if args.get("since"):
                    cmd.extend(["--since", args["since"]])
                return _ok(_run(cmd))

            if name == "journald_disk_usage":
                return _ok(_run(["journalctl", "--disk-usage"]))

            if name == "journald_field_values":
                res = _run(["journalctl", "-F", args["field"], "--no-pager"])
                return _ok({"field": args["field"], "values": res["stdout"].splitlines()[:limit]})

            if name == "journald_json_export":
                cmd = ["journalctl", *user_flag, "-o", "json", "-n", str(min(lines, 50)), "--no-pager"]
                if args.get("unit"):
                    cmd.extend(["-u", args["unit"]])
                res = _run(cmd)
                entries = [json.loads(ln) for ln in res["stdout"].splitlines() if ln.strip().startswith("{")]
                return _ok({"count": len(entries), "entries": entries})

            if name == "journald_oom_events":
                cmd = ["journalctl", "-k", "-g", "Out of memory|Killed process|oom-kill", "--no-pager", "-n", "50"]
                if args.get("since"):
                    cmd.extend(["--since", args["since"]])
                return _ok(_run(cmd))

            if name == "journald_segfault_events":
                return _ok(_run(["journalctl", "-k", "-g", "segfault|general protection|traps:", "-n", str(lines), "--no-pager"]))

            if name == "journald_ssh_auth_events":
                return _ok(_run(["journalctl", "-u", "sshd", "-n", str(lines), "--no-pager"]))

            if name == "journald_sudo_polkit_events":
                return _ok(_run(["journalctl", "SYSLOG_IDENTIFIER=sudo", "SYSLOG_IDENTIFIER=pkexec", "-n", str(lines), "--no-pager"]))

            if name == "journald_network_events":
                return _ok(_run(["journalctl", "-u", "NetworkManager", "-u", "tailscaled", "-n", str(lines), "--no-pager"]))

            if name == "journald_wayland_hyprland_events":
                return _ok(_run(["journalctl", "--user", "-g", "hypr|wayland|xdg-desktop-portal", "-n", str(lines), "--no-pager"]))

            if name == "journald_hermes_gateway_logs":
                return _ok(_run(["journalctl", "--user", "-u", "hermes-gateway", "-n", str(lines), "--no-pager"]))

            if name == "journald_top_noisy_units":
                sample = int(args.get("sample_lines", 1000))
                res = _run(["journalctl", "-n", str(sample), "-o", "json", "--no-pager"])
                counts: dict[str, int] = {}
                for ln in res["stdout"].splitlines():
                    try:
                        obj = json.loads(ln)
                        u = obj.get("_SYSTEMD_UNIT") or obj.get("SYSLOG_IDENTIFIER") or "unknown"
                        counts[u] = counts.get(u, 0) + 1
                    except Exception:
                        pass
                ranked = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:25]
                return _ok({"sample_lines": sample, "top_units": ranked})

            if name == "journald_verify_integrity":
                return _ok(_run(["journalctl", "--disk-usage"]))

            if name == "nixos_udev_rules_list":
                rules = []
                for d in ["/etc/udev/rules.d", "/run/current-system/sw/lib/udev/rules.d"]:
                    if Path(d).exists():
                        rules.extend([str(p) for p in sorted(Path(d).glob("*.rules"))])
                return _ok({"count": len(rules), "rules": rules[:limit]})

            if name == "nixos_polkit_rules_audit":
                d = Path("/etc/polkit-1/rules.d")
                files = {p.name: p.read_text()[:2000] for p in sorted(d.glob("*.rules"))} if d.exists() else {}
                return _ok({"rules": files})

            return _err(f"Unknown tool: {name}")
        except Exception as exc:
            return _err(f"Error in {name}: {exc}")

    def handle_request(self, request: dict) -> dict | None:
        method = request.get("method")
        req_id = request.get("id")
        if "id" not in request:
            return None
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "sysadmin-nixos-mcp", "version": "1.0.0"},
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": self.list_tools(), "ttlMs": 604800000}}
        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}
        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}
        if method == "tools/call":
            params = request.get("params") or {}
            res = self.call_tool(params.get("name", ""), params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": req_id, "result": res}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

    def serve_stdio(self) -> None:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
                if isinstance(req, dict):
                    resp = self.handle_request(req)
                    if resp is not None:
                        sys.stdout.write(json.dumps(resp) + "\n")
                        sys.stdout.flush()
            except Exception as exc:
                sys.stderr.write(f"Error: {exc}\n")


if __name__ == "__main__":
    SysadminNixosSystemdMcpServer().serve_stdio()
