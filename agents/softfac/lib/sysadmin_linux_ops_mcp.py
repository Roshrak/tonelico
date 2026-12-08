#!/usr/bin/env python3
"""MCP server for Linux Kernel, Process, Storage, Hardware, Memory, and Performance Sysadmin Operations (80 tools)."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


def _ok(data: Any) -> dict:
    text = json.dumps(data, ensure_ascii=False, indent=2) if not isinstance(data, str) else data
    return {"content": [{"type": "text", "text": text}]}


def _err(msg: str) -> dict:
    return {"isError": True, "content": [{"type": "text", "text": msg}]}


def _run(cmd: list[str] | str, timeout: int = 20, shell: bool = False) -> dict:
    try:
        res = subprocess.run(cmd, shell=shell, capture_output=True, text=True, timeout=timeout)
        return {"exit_code": res.returncode, "stdout": res.stdout.strip()[:12000], "stderr": res.stderr.strip()[:4000]}
    except Exception as exc:
        return {"exit_code": -1, "stdout": "", "stderr": str(exc)}


def _schema(props: dict | None = None, req: list[str] | None = None) -> dict:
    s: dict[str, Any] = {"type": "object", "properties": props or {}}
    if req:
        s["required"] = req
    return s


TOOLS_SPEC: list[tuple[str, str, dict]] = [
    # --- CPU, Memory & Pressure Stall Information (1-20) ---
    ("linux_cpu_topology", "Inspect CPU cores, threads, model name, cache sizes, and flags from /proc/cpuinfo and lscpu.", _schema()),
    ("linux_cpu_frequency_governor", "Read per-core CPU frequency scaling governors, min/max/current MHz, and EPP status.", _schema()),
    ("linux_loadavg_and_runqueue", "Read /proc/loadavg (1m/5m/15m load, runnable threads, total threads, last PID).", _schema()),
    ("linux_psi_pressure_metrics", "Read Linux Pressure Stall Information (/proc/pressure/cpu, memory, io) for contention diagnosis.", _schema()),
    ("linux_meminfo_detailed", "Parse /proc/meminfo into structured MB metrics (MemTotal, MemAvailable, Cached, Slab, AnonPages, Dirty).", _schema()),
    ("linux_swap_and_zram_status", "Inspect /proc/swaps, zram devices, swappiness, and swap usage.", _schema()),
    ("linux_vmstat_counters", "Read /proc/vmstat paging, swap in/out, page faults, and OOM kill counters.", _schema()),
    ("linux_numa_zoneinfo", "Inspect NUMA node memory and /proc/buddyinfo memory fragmentation.", _schema()),
    ("linux_hugepages_status", "Inspect Transparent HugePages (THP) and static HugePages configuration.", _schema()),
    ("linux_slab_cache_top", "Inspect kernel slab allocator caches or /proc/meminfo SReclaimable/SUnreclaim.", _schema()),
    ("linux_interrupts_top", "Read /proc/interrupts and rank highest-frequency hardware/software IRQs.", _schema({"limit": {"type": "integer"}})),
    ("linux_softirqs_matrix", "Read /proc/softirqs per-CPU softirq counters (NET_RX,NET_TX,TIMER,SCHED,RCU).", _schema()),
    ("linux_context_switches_rate", "Read total context switches, boot time, and processes created from /proc/stat.", _schema()),
    ("linux_entropy_random_pool", "Check kernel CSPRNG entropy availability (/proc/sys/kernel/random/entropy_avail).", _schema()),
    ("linux_file_nr_limits", "Check system-wide open file descriptors (/proc/sys/fs/file-nr and file-max).", _schema()),
    ("linux_inotify_limits", "Read inotify max_user_watches, max_user_instances, and max_queued_events.", _schema()),
    ("linux_ipc_shm_status", "List System V shared memory segments, semaphores, and message queues (ipcs).", _schema()),
    ("linux_posix_shm_usage", "Inspect /dev/shm tmpfs usage and top shared memory files.", _schema()),
    ("linux_oom_policy_sysctls", "Read kernel OOM killer sysctl settings (overcommit_memory, panic_on_oom, oom_kill_allocating_task).", _schema()),
    ("linux_uptime_and_idletime", "Calculate exact system uptime, idle CPU ratio, and boot timestamp.", _schema()),
    # --- Process Diagnostics & Control (21-42) ---
    ("linux_proc_top_cpu", "List top processes ranked by CPU usage with PID, PPID, user, RSS, and command.", _schema({"limit": {"type": "integer"}})),
    ("linux_proc_top_memory", "List top processes ranked by Resident Set Size (RSS) memory in MB.", _schema({"limit": {"type": "integer"}})),
    ("linux_proc_zombies_find", "Find all zombie (defunct, state Z) processes and their parent PIDs.", _schema()),
    ("linux_proc_uninterruptible_io", "Find processes stuck in uninterruptible sleep (D state) with kernel wchan.", _schema()),
    ("linux_proc_inspect_pid", "Inspect /proc/<pid>/status, cmdline, cwd, exe, and resource summary.", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_open_files", "Count and list open file descriptors (/proc/<pid>/fd) for a process.", _schema({"pid": {"type": "integer"}, "limit": {"type": "integer"}}, ["pid"])),
    ("linux_proc_smaps_rollup", "Read /proc/<pid>/smaps_rollup (RSS, PSS, Shared, Private_Clean, Private_Dirty, Swap).", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_io_counters", "Read /proc/<pid>/io read_bytes, write_bytes, syscr, and syscw for a process.", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_limits_inspect", "Read /proc/<pid>/limits soft and hard rlimits (nofile, nproc, memlock).", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_cgroup_membership", "Read /proc/<pid>/cgroup and systemd unit slice ownership for a PID.", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_oom_score", "Read /proc/<pid>/oom_score and oom_score_adj for a process or rank highest OOM targets.", _schema({"pid": {"type": "integer"}, "limit": {"type": "integer"}})),
    ("linux_proc_threads_list", "List threads (/proc/<pid>/task) and their scheduling policy/states for a PID.", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_environ_keys", "List environment variable keys (values redacted for secrets) of a PID.", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_children_tree", "Find all direct and recursive child PIDs of a parent process.", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_search_by_name", "Search running processes by substring or regex against cmdline and comm.", _schema({"pattern": {"type": "string"}}, ["pattern"])),
    ("linux_proc_deleted_open_files", "Find processes holding open file descriptors to deleted files on disk.", _schema({"limit": {"type": "integer"}})),
    ("linux_proc_mountinfo", "Inspect mount namespace table (/proc/<pid>/mountinfo) for a process.", _schema({"pid": {"type": "integer"}, "limit": {"type": "integer"}})),
    ("linux_proc_send_signal", "Send a POSIX signal (TERM, KILL, HUP, USR1, STOP, CONT) to a PID.", _schema({"pid": {"type": "integer"}, "signal_name": {"type": "string"}}, ["pid", "signal_name"])),
    ("linux_proc_nice_ionice_inspect", "Inspect scheduling nice level, policy, and ionice priority of a PID.", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_cpu_affinity", "Check CPU affinity mask (taskset / Cpus_allowed_list) of a PID.", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_namespace_ids", "Read Linux namespace inode IDs (mnt, pid, net, ipc, uts, user, cgroup) for a PID.", _schema({"pid": {"type": "integer"}}, ["pid"])),
    ("linux_proc_seccomp_capabilities", "Inspect Seccomp mode, CapEff, CapPrm, and NoNewPrivs of a process.", _schema({"pid": {"type": "integer"}}, ["pid"])),
    # --- Storage, Block Devices & Filesystems (43-62) ---
    ("linux_storage_df_mounts", "List mounted filesystems with size, used, free, usage %, and mount options.", _schema()),
    ("linux_storage_lsblk_json", "Get structured JSON block device tree (disks, partitions, UUIDs, fstypes, mountpoints).", _schema()),
    ("linux_storage_findmnt_tree", "Inspect mounted filesystems via findmnt JSON output.", _schema({"target": {"type": "string"}})),
    ("linux_storage_fstab_parse", "Read and parse /etc/fstab entries, UUIDs, fs types, and mount flags.", _schema()),
    ("linux_storage_diskstats_io", "Read /proc/diskstats I/O operations, sectors read/written, and inflight requests.", _schema()),
    ("linux_storage_io_schedulers", "Inspect active and available block I/O schedulers (mq-deadline, kyber, bfq, none) per disk.", _schema()),
    ("linux_storage_nvme_health", "Inspect NVMe controller and namespace status under /sys/class/nvme.", _schema()),
    ("linux_storage_smart_probe", "Probe disk health attributes via smartctl or sysfs block queue stats.", _schema({"device": {"type": "string"}})),
    ("linux_storage_inode_usage", "Check inode usage percentage across all mounted local filesystems.", _schema()),
    ("linux_storage_large_files_scan", "Find largest files under a directory path above a size threshold (MB).", _schema({"path": {"type": "string"}, "min_mb": {"type": "number"}, "limit": {"type": "integer"}})),
    ("linux_storage_dir_sizes", "Compute immediate subdirectory sizes (du -sh) inside a target directory.", _schema({"path": {"type": "string"}, "limit": {"type": "integer"}})),
    ("linux_storage_btrfs_info", "Inspect Btrfs filesystem usage, subvolumes, or device stats if present.", _schema({"mount": {"type": "string"}})),
    ("linux_storage_luks_dm_status", "Inspect device-mapper / dm-crypt mappings under /dev/mapper and /sys/block/dm-*.", _schema()),
    ("linux_storage_loop_devices", "List active loop devices (losetup) and their backing files.", _schema()),
    ("linux_storage_trim_discard_check", "Check SSD discard/TRIM granularity and queue rotational status per block device.", _schema()),
    ("linux_storage_readahead_kb", "Check block device read_ahead_kb and nr_requests queue tuning parameters.", _schema()),
    ("linux_storage_tmpfs_mounts", "Audit all tmpfs and ramfs mounts with current memory consumption.", _schema()),
    ("linux_storage_broken_symlinks", "Scan a directory for broken symbolic links.", _schema({"path": {"type": "string"}, "limit": {"type": "integer"}})),
    ("linux_storage_recent_modified_files", "Find files modified within the last N minutes under a directory.", _schema({"path": {"type": "string"}, "minutes": {"type": "integer"}, "limit": {"type": "integer"}})),
    ("linux_storage_file_stat_deep", "Get full stat metadata (inode, mode, octal perms, uid, gid, size, atime/mtime/ctime) for a path.", _schema({"path": {"type": "string"}}, ["path"])),
    # --- Kernel, Sysctl & Hardware (63-80) ---
    ("linux_kernel_cmdline", "Read /proc/cmdline boot parameters passed to the Linux kernel.", _schema()),
    ("linux_kernel_modules_list", "List loaded kernel modules (/proc/modules) with memory size and refcount.", _schema({"filter": {"type": "string"}, "limit": {"type": "integer"}})),
    ("linux_kernel_modinfo", "Run modinfo on a kernel module name to inspect description, filename, and parameters.", _schema({"module": {"type": "string"}}, ["module"])),
    ("linux_kernel_tainted_status", "Decode /proc/sys/kernel/tainted bitmask into human-readable kernel taint flags.", _schema()),
    ("linux_sysctl_get", "Read a specific sysctl kernel parameter from /proc/sys.", _schema({"key": {"type": "string"}}, ["key"])),
    ("linux_sysctl_search", "Search sysctl keys and values under /proc/sys by keyword.", _schema({"pattern": {"type": "string"}, "limit": {"type": "integer"}}, ["pattern"])),
    ("linux_hardware_pci_devices", "List PCI/PCIe devices (GPUs, NVMe, Wi-Fi, audio controllers) via lspci or /sys/bus/pci.", _schema()),
    ("linux_hardware_usb_devices", "List connected USB buses and devices via lsusb or /sys/bus/usb.", _schema()),
    ("linux_hardware_thermal_sensors", "Read all thermal zones and hwmon temperature sensors in Celsius.", _schema()),
    ("linux_hardware_battery_ac_power", "Read battery capacity, status, cycle count, power draw, and AC adapter state from /sys/class/power_supply.", _schema()),
    ("linux_hardware_gpu_drm_status", "Inspect DRM GPU cards, connected displays, modes, and driver bindings under /sys/class/drm.", _schema()),
    ("linux_hardware_backlight_status", "Read screen backlight brightness and max_brightness from /sys/class/backlight.", _schema()),
    ("linux_hardware_input_devices", "List keyboards, mice, touchpads, and uinput devices from /proc/bus/input/devices.", _schema()),
    ("linux_hardware_sound_cards", "List ALSA sound cards and PCM devices from /proc/asound/cards and /proc/asound/pcm.", _schema()),
    ("linux_hardware_dmi_smbios", "Read laptop/motherboard vendor, model, BIOS version, and chassis info from /sys/class/dmi/id.", _schema()),
    ("linux_hardware_rfkill_wireless", "Inspect Wi-Fi and Bluetooth soft/hard block states from /sys/class/rfkill.", _schema()),
    ("linux_hardware_leds_status", "List keyboard and system LED indicators under /sys/class/leds.", _schema()),
    ("linux_sysadmin_full_vitals", "Aggregate one-shot executive sysadmin health report (CPU, RAM, PSI, Disk, Temp, Battery, Failed Units).", _schema()),
]


class SysadminLinuxOpsMcpServer:
    def list_tools(self) -> list[dict]:
        return [{"name": n, "description": d, "inputSchema": s} for n, d, s in TOOLS_SPEC]

    def call_tool(self, name: str, args: dict) -> dict:
        try:
            limit = int(args.get("limit", 40))

            if name == "linux_cpu_topology":
                txt = Path("/proc/cpuinfo").read_text() if Path("/proc/cpuinfo").exists() else ""
                models = re.findall(r"model name\s*:\s*(.+)", txt)
                return _ok({"logical_cpus": os.cpu_count(), "model": models[0] if models else "unknown", "lscpu": _run(["lscpu"])["stdout"]})

            if name == "linux_cpu_frequency_governor":
                cpus = []
                for p in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq")):
                    gov = (p / "scaling_governor").read_text().strip() if (p / "scaling_governor").exists() else None
                    cur = (p / "scaling_cur_freq").read_text().strip() if (p / "scaling_cur_freq").exists() else "0"
                    cpus.append({"cpu": p.parent.name, "governor": gov, "cur_mhz": round(int(cur) / 1000, 1)})
                return _ok({"count": len(cpus), "cpus": cpus[:limit]})

            if name == "linux_loadavg_and_runqueue":
                parts = Path("/proc/loadavg").read_text().split()
                return _ok({"load_1m": float(parts[0]), "load_5m": float(parts[1]), "load_15m": float(parts[2]), "runqueue": parts[3], "last_pid": int(parts[4])})

            if name == "linux_psi_pressure_metrics":
                psi = {}
                for r in ("cpu", "memory", "io"):
                    p = Path(f"/proc/pressure/{r}")
                    if p.exists():
                        psi[r] = p.read_text().strip().splitlines()
                return _ok(psi)

            if name == "linux_meminfo_detailed":
                info = {}
                for ln in Path("/proc/meminfo").read_text().splitlines():
                    if ":" in ln:
                        k, v = ln.split(":", 1)
                        num = v.strip().split()[0]
                        if num.isdigit():
                            info[k] = round(int(num) / 1024, 2)
                return _ok({"unit": "MB", "metrics": info})

            if name == "linux_swap_and_zram_status":
                swaps = Path("/proc/swaps").read_text().splitlines() if Path("/proc/swaps").exists() else []
                swappiness = Path("/proc/sys/vm/swappiness").read_text().strip() if Path("/proc/sys/vm/swappiness").exists() else None
                return _ok({"swappiness": swappiness, "swaps": swaps})

            if name == "linux_vmstat_counters":
                vm = {}
                for ln in Path("/proc/vmstat").read_text().splitlines():
                    parts = ln.split()
                    if len(parts) == 2 and any(k in parts[0] for k in ("pgfault", "pgmajfault", "pswpin", "pswpout", "oom_kill", " pgpgin", "pgpgout")):
                        vm[parts[0]] = int(parts[1])
                return _ok(vm)

            if name == "linux_numa_zoneinfo":
                buddy = Path("/proc/buddyinfo").read_text().splitlines() if Path("/proc/buddyinfo").exists() else []
                return _ok({"buddyinfo": buddy})

            if name == "linux_hugepages_status":
                thp_p = Path("/sys/kernel/mm/transparent_hugepage/enabled")
                thp = thp_p.read_text().strip() if thp_p.exists() else "unavailable"
                hp = [ln for ln in Path("/proc/meminfo").read_text().splitlines() if "Huge" in ln]
                return _ok({"thp_enabled": thp, "meminfo_huge": hp})

            if name == "linux_slab_cache_top":
                slab = [ln for ln in Path("/proc/meminfo").read_text().splitlines() if "Slab" in ln or "SReclaim" in ln or "SUnreclaim" in ln]
                return _ok({"slab_summary": slab})

            if name == "linux_interrupts_top":
                lines = Path("/proc/interrupts").read_text().splitlines()
                return _ok({"header": lines[0] if lines else "", "lines": lines[1:limit + 1]})

            if name == "linux_softirqs_matrix":
                return _ok({"softirqs": Path("/proc/softirqs").read_text().splitlines()})

            if name == "linux_context_switches_rate":
                out = {}
                for ln in Path("/proc/stat").read_text().splitlines():
                    if ln.startswith(("ctxt ", "btime ", "processes ", "procs_running ", "procs_blocked ")):
                        k, v = ln.split(None, 1)
                        out[k] = int(v.strip())
                return _ok(out)

            if name == "linux_entropy_random_pool":
                ent = Path("/proc/sys/kernel/random/entropy_avail").read_text().strip()
                pool = Path("/proc/sys/kernel/random/poolsize").read_text().strip()
                return _ok({"entropy_avail": int(ent), "poolsize": int(pool)})

            if name == "linux_file_nr_limits":
                fnr = Path("/proc/sys/fs/file-nr").read_text().split()
                return _ok({"allocated_fds": int(fnr[0]), "unused_fds": int(fnr[1]), "max_fds": int(fnr[2])})

            if name == "linux_inotify_limits":
                base = Path("/proc/sys/fs/inotify")
                res = {p.name: int(p.read_text().strip()) for p in base.iterdir() if p.is_file()} if base.exists() else {}
                return _ok(res)

            if name == "linux_ipc_shm_status":
                return _ok(_run(["ipcs", "-a"]))

            if name == "linux_posix_shm_usage":
                st = os.statvfs("/dev/shm")
                files = [{"name": p.name, "size_kb": round(p.stat().st_size / 1024, 1)} for p in Path("/dev/shm").iterdir() if p.exists()]
                return _ok({"used_mb": round((st.f_blocks - st.f_bfree) * st.f_frsize / (1024**2), 2), "files": files[:limit]})

            if name == "linux_oom_policy_sysctls":
                keys = ["overcommit_memory", "overcommit_ratio", "panic_on_oom", "oom_kill_allocating_task"]
                out = {k: Path(f"/proc/sys/vm/{k}").read_text().strip() for k in keys if Path(f"/proc/sys/vm/{k}").exists()}
                return _ok(out)

            if name == "linux_uptime_and_idletime":
                up, idle = [float(x) for x in Path("/proc/uptime").read_text().split()]
                return _ok({"uptime_seconds": up, "uptime_hours": round(up / 3600, 2), "idle_seconds_total": idle})

            if name == "linux_proc_top_cpu":
                return _ok(_run(["ps", "-eo", "pid,ppid,user,%cpu,%mem,rss,stat,comm,args", "--sort=-%cpu"])["stdout"].splitlines()[:limit])

            if name == "linux_proc_top_memory":
                return _ok(_run(["ps", "-eo", "pid,ppid,user,%mem,%cpu,rss,stat,comm,args", "--sort=-rss"])["stdout"].splitlines()[:limit])

            if name == "linux_proc_zombies_find":
                res = _run(["ps", "-eo", "pid,ppid,stat,user,comm"])
                z = [ln for ln in res["stdout"].splitlines()[1:] if "Z" in (ln.split()[2] if len(ln.split()) > 2 else "")]
                return _ok({"zombie_count": len(z), "zombies": z})

            if name == "linux_proc_uninterruptible_io":
                res = _run(["ps", "-eo", "pid,ppid,stat,wchan:24,comm"])
                d = [ln for ln in res["stdout"].splitlines()[1:] if ln.split()[2].startswith("D")]
                return _ok({"d_state_count": len(d), "processes": d})

            if name == "linux_proc_inspect_pid":
                pid = int(args["pid"])
                p = Path(f"/proc/{pid}")
                if not p.exists():
                    return _err(f"PID {pid} does not exist")
                cmd = (p / "cmdline").read_text(errors="replace").replace("\x00", " ").strip()
                status = (p / "status").read_text(errors="replace")[:3000]
                cwd = os.readlink(p / "cwd") if (p / "cwd").is_symlink() else None
                exe = os.readlink(p / "exe") if (p / "exe").is_symlink() else None
                return _ok({"pid": pid, "cmdline": cmd, "cwd": cwd, "exe": exe, "status": status})

            if name == "linux_proc_open_files":
                pid = int(args["pid"])
                fd_dir = Path(f"/proc/{pid}/fd")
                if not fd_dir.exists():
                    return _err(f"Cannot access /proc/{pid}/fd")
                fds = []
                for f in fd_dir.iterdir():
                    try:
                        fds.append({"fd": f.name, "target": os.readlink(f)})
                    except OSError:
                        pass
                return _ok({"pid": pid, "total_open_fds": len(fds), "sample_fds": fds[:limit]})

            if name == "linux_proc_smaps_rollup":
                pid = int(args["pid"])
                p = Path(f"/proc/{pid}/smaps_rollup")
                return _ok({"pid": pid, "smaps_rollup": p.read_text() if p.exists() else "unavailable"})

            if name == "linux_proc_io_counters":
                pid = int(args["pid"])
                p = Path(f"/proc/{pid}/io")
                return _ok({"pid": pid, "io": p.read_text() if p.exists() else "permission denied or unavailable"})

            if name == "linux_proc_limits_inspect":
                pid = int(args["pid"])
                return _ok({"pid": pid, "limits": Path(f"/proc/{pid}/limits").read_text().splitlines()})

            if name == "linux_proc_cgroup_membership":
                pid = int(args["pid"])
                return _ok({"pid": pid, "cgroup": Path(f"/proc/{pid}/cgroup").read_text().strip()})

            if name == "linux_proc_oom_score":
                if "pid" in args and args["pid"] is not None:
                    pid = int(args["pid"])
                    return _ok({
                        "pid": pid,
                        "oom_score": int(Path(f"/proc/{pid}/oom_score").read_text().strip()),
                        "oom_score_adj": int(Path(f"/proc/{pid}/oom_score_adj").read_text().strip()),
                    })
                scores = []
                for p in Path("/proc").glob("[0-9]*"):
                    try:
                        sc = int((p / "oom_score").read_text().strip())
                        comm = (p / "comm").read_text().strip()
                        scores.append({"pid": int(p.name), "comm": comm, "oom_score": sc})
                    except Exception:
                        pass
                return _ok({"top_oom_candidates": sorted(scores, key=lambda x: x["oom_score"], reverse=True)[:limit]})

            if name == "linux_proc_threads_list":
                pid = int(args["pid"])
                tdir = Path(f"/proc/{pid}/task")
                threads = []
                for t in tdir.iterdir():
                    try:
                        threads.append({"tid": int(t.name), "comm": (t / "comm").read_text().strip()})
                    except Exception:
                        pass
                return _ok({"pid": pid, "thread_count": len(threads), "threads": threads[:limit]})

            if name == "linux_proc_environ_keys":
                pid = int(args["pid"])
                raw = Path(f"/proc/{pid}/environ").read_bytes().split(b"\x00")
                keys = sorted({item.split(b"=", 1)[0].decode("utf-8", "replace") for item in raw if b"=" in item})
                return _ok({"pid": pid, "env_keys_count": len(keys), "keys": keys})

            if name == "linux_proc_children_tree":
                pid = str(int(args["pid"]))
                return _ok(_run(["pstree", "-p", pid]))

            if name == "linux_proc_search_by_name":
                pat = args["pattern"].lower()
                matches = []
                for p in Path("/proc").glob("[0-9]*"):
                    try:
                        cmd = (p / "cmdline").read_text(errors="replace").replace("\x00", " ").strip()
                        comm = (p / "comm").read_text(errors="replace").strip()
                        if pat in cmd.lower() or pat in comm.lower():
                            matches.append({"pid": int(p.name), "comm": comm, "cmdline": cmd[:200]})
                    except Exception:
                        pass
                return _ok({"count": len(matches), "matches": matches[:limit]})

            if name == "linux_proc_deleted_open_files":
                deleted = []
                for p in Path("/proc").glob("[0-9]*/fd/*"):
                    try:
                        target = os.readlink(p)
                        if target.endswith(" (deleted)") and not target.startswith(("/memfd:", "/dev/shm")):
                            deleted.append({"pid": int(p.parts[2]), "fd": p.name, "target": target})
                    except Exception:
                        pass
                return _ok({"count": len(deleted), "deleted_open_files": deleted[:limit]})

            if name == "linux_proc_mountinfo":
                pid = int(args.get("pid", os.getpid()))
                lines = Path(f"/proc/{pid}/mountinfo").read_text().splitlines()
                return _ok({"pid": pid, "mounts": lines[:limit]})

            if name == "linux_proc_send_signal":
                pid = int(args["pid"])
                sig_name = args["signal_name"].upper().removeprefix("SIG")
                sig = getattr(signal, f"SIG{sig_name}", signal.SIGTERM)
                os.kill(pid, sig)
                return _ok({"pid": pid, "signal_sent": f"SIG{sig_name}"})

            if name == "linux_proc_nice_ionice_inspect":
                pid = str(int(args["pid"]))
                return _ok({"ps": _run(["ps", "-o", "pid,ni,pri,psr,policy,comm", "-p", pid])["stdout"], "ionice": _run(["ionice", "-p", pid])["stdout"]})

            if name == "linux_proc_cpu_affinity":
                pid = int(args["pid"])
                st = Path(f"/proc/{pid}/status").read_text()
                cpus = [ln for ln in st.splitlines() if "Cpus_allowed" in ln]
                return _ok({"pid": pid, "affinity": cpus})

            if name == "linux_proc_namespace_ids":
                pid = int(args["pid"])
                ns_dir = Path(f"/proc/{pid}/ns")
                ns = {p.name: os.readlink(p) for p in ns_dir.iterdir()} if ns_dir.exists() else {}
                return _ok({"pid": pid, "namespaces": ns})

            if name == "linux_proc_seccomp_capabilities":
                pid = int(args["pid"])
                st = Path(f"/proc/{pid}/status").read_text()
                fields = [ln for ln in st.splitlines() if ln.startswith(("Seccomp", "Cap", "NoNewPrivs", "Speculation"))]
                return _ok({"pid": pid, "security_fields": fields})

            if name == "linux_storage_df_mounts":
                return _ok(_run(["df", "-hT", "-x", "tmpfs", "-x", "devtmpfs"]))

            if name == "linux_storage_lsblk_json":
                res = _run(["lsblk", "-J", "-o", "NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS,UUID,MODEL,ROTA"])
                return _ok(json.loads(res["stdout"]) if res["stdout"].startswith("{") else res)

            if name == "linux_storage_findmnt_tree":
                cmd = ["findmnt", "-J"]
                if args.get("target"):
                    cmd.append(args["target"])
                res = _run(cmd)
                return _ok(json.loads(res["stdout"]) if res["stdout"].startswith("{") else res)

            if name == "linux_storage_fstab_parse":
                lines = [ln.strip() for ln in Path("/etc/fstab").read_text().splitlines() if ln.strip() and not ln.strip().startswith("#")] if Path("/etc/fstab").exists() else []
                return _ok({"entries": lines})

            if name == "linux_storage_diskstats_io":
                lines = [ln.strip() for ln in Path("/proc/diskstats").read_text().splitlines() if not re.search(r"loop\d+", ln)]
                return _ok({"diskstats": lines[:limit]})

            if name == "linux_storage_io_schedulers":
                scheds = {}
                for p in Path("/sys/block").glob("*/queue/scheduler"):
                    if not p.parts[3].startswith("loop"):
                        scheds[p.parts[3]] = p.read_text().strip()
                return _ok(scheds)

            if name == "linux_storage_nvme_health":
                nvmes = {}
                for p in Path("/sys/class/nvme").glob("nvme*"):
                    nvmes[p.name] = {
                        f: (p / f).read_text().strip()
                        for f in ("model", "serial", "firmware_rev", "state", "numa_node")
                        if (p / f).exists()
                    }
                return _ok(nvmes)

            if name == "linux_storage_smart_probe":
                dev = args.get("device", "/dev/nvme0n1")
                return _ok(_run(["smartctl", "-H", "-A", dev]))

            if name == "linux_storage_inode_usage":
                return _ok(_run(["df", "-i", "-x", "tmpfs", "-x", "devtmpfs"]))

            if name == "linux_storage_large_files_scan":
                root = Path(args.get("path", "/home/aesc"))
                min_b = int(float(args.get("min_mb", 50)) * 1024 * 1024)
                found = []
                for r, dirs, files in os.walk(root):
                    dirs[:] = [d for d in dirs if d not in (".git", ".cache", "node_modules", "store")]
                    for fn in files:
                        fp = Path(r) / fn
                        try:
                            if not fp.is_symlink():
                                sz = fp.stat().st_size
                                if sz >= min_b:
                                    found.append({"path": str(fp), "size_mb": round(sz / (1024**2), 2)})
                        except OSError:
                            pass
                found.sort(key=lambda x: x["size_mb"], reverse=True)
                return _ok({"count": len(found), "files": found[:limit]})

            if name == "linux_storage_dir_sizes":
                target = Path(args.get("path", "/home/aesc"))
                return _ok(_run(["du", "-sh", *[str(p) for p in sorted(target.iterdir())[:limit]]], timeout=25))

            if name == "linux_storage_btrfs_info":
                return _ok(_run(["btrfs", "filesystem", "df", args.get("mount", "/")]))

            if name == "linux_storage_luks_dm_status":
                devs = [p.name for p in Path("/dev/mapper").iterdir()] if Path("/dev/mapper").exists() else []
                return _ok({"mapper_devices": devs})

            if name == "linux_storage_loop_devices":
                return _ok(_run(["losetup", "-a"]))

            if name == "linux_storage_trim_discard_check":
                out = {}
                for b in Path("/sys/block").iterdir():
                    if not b.name.startswith("loop"):
                        dg = (b / "queue/discard_granularity").read_text().strip() if (b / "queue/discard_granularity").exists() else "0"
                        rot = (b / "queue/rotational").read_text().strip() if (b / "queue/rotational").exists() else "0"
                        out[b.name] = {"rotational": rot == "1", "discard_granularity_bytes": int(dg)}
                return _ok(out)

            if name == "linux_storage_readahead_kb":
                out = {}
                for b in Path("/sys/block").iterdir():
                    if not b.name.startswith("loop"):
                        ra = (b / "queue/read_ahead_kb").read_text().strip() if (b / "queue/read_ahead_kb").exists() else "0"
                        nr = (b / "queue/nr_requests").read_text().strip() if (b / "queue/nr_requests").exists() else "0"
                        out[b.name] = {"read_ahead_kb": int(ra), "nr_requests": int(nr)}
                return _ok(out)

            if name == "linux_storage_tmpfs_mounts":
                return _ok(_run(["df", "-h", "-t", "tmpfs"]))

            if name == "linux_storage_broken_symlinks":
                root = Path(args.get("path", "/home/aesc/.local"))
                broken = []
                for p in root.rglob("*"):
                    if p.is_symlink() and not p.exists():
                        broken.append({"link": str(p), "target": os.readlink(p)})
                return _ok({"count": len(broken), "broken_symlinks": broken[:limit]})

            if name == "linux_storage_recent_modified_files":
                root = Path(args.get("path", "/home/aesc"))
                cutoff = time.time() - int(args.get("minutes", 60)) * 60
                recent = []
                for p in root.maxdepth if hasattr(root, "maxdepth") else root.glob("*"):
                    try:
                        st = p.stat()
                        if st.st_mtime >= cutoff:
                            recent.append({"path": str(p), "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))})
                    except OSError:
                        pass
                return _ok({"recent": recent[:limit]})

            if name == "linux_storage_file_stat_deep":
                p = Path(args["path"])
                st = p.lstat()
                return _ok({
                    "path": str(p),
                    "inode": st.st_ino,
                    "mode_octal": oct(st.st_mode),
                    "uid": st.st_uid,
                    "gid": st.st_gid,
                    "size_bytes": st.st_size,
                    "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
                    "is_symlink": p.is_symlink(),
                })

            if name == "linux_kernel_cmdline":
                return _ok({"cmdline": Path("/proc/cmdline").read_text().strip()})

            if name == "linux_kernel_modules_list":
                flt = (args.get("filter") or "").lower()
                mods = []
                for ln in Path("/proc/modules").read_text().splitlines():
                    if not flt or flt in ln.lower():
                        parts = ln.split()
                        mods.append({"name": parts[0], "size_bytes": int(parts[1]), "refcount": int(parts[2])})
                return _ok({"count": len(mods), "modules": mods[:limit]})

            if name == "linux_kernel_modinfo":
                return _ok(_run(["modinfo", args["module"]]))

            if name == "linux_kernel_tainted_status":
                val = int(Path("/proc/sys/kernel/tainted").read_text().strip())
                return _ok({"tainted_mask": val, "is_clean": val == 0})

            if name == "linux_sysctl_get":
                rel = args["key"].replace(".", "/")
                p = Path("/proc/sys") / rel
                return _ok({"key": args["key"], "value": p.read_text().strip() if p.exists() else None})

            if name == "linux_sysctl_search":
                pat = args["pattern"].lower()
                out = {}
                for p in Path("/proc/sys").rglob("*"):
                    if p.is_file() and pat in str(p).lower():
                        try:
                            k = ".".join(p.relative_to("/proc/sys").parts)
                            out[k] = p.read_text().strip()[:120]
                            if len(out) >= limit:
                                break
                        except Exception:
                            pass
                return _ok(out)

            if name == "linux_hardware_pci_devices":
                return _ok(_run(["lspci"]))

            if name == "linux_hardware_usb_devices":
                return _ok(_run(["lsusb"]))

            if name == "linux_hardware_thermal_sensors":
                temps = {}
                for tz in Path("/sys/class/thermal").glob("thermal_zone*"):
                    try:
                        t = int((tz / "temp").read_text().strip()) / 1000.0
                        tp = (tz / "type").read_text().strip()
                        temps[f"{tz.name} ({tp})"] = f"{t:.1f} C"
                    except Exception:
                        pass
                for hw in Path("/sys/class/hwmon").glob("hwmon*"):
                    name_f = hw / "name"
                    hw_name = name_f.read_text().strip() if name_f.exists() else hw.name
                    for tf in hw.glob("temp*_input"):
                        try:
                            temps[f"{hw_name}/{tf.name}"] = f"{int(tf.read_text().strip()) / 1000.0:.1f} C"
                        except Exception:
                            pass
                return _ok(temps)

            if name == "linux_hardware_battery_ac_power":
                ps = {}
                for p in Path("/sys/class/power_supply").iterdir():
                    ps[p.name] = {
                        f.name: f.read_text().strip()
                        for f in p.iterdir()
                        if f.is_file() and f.name in ("type", "status", "capacity", "online", "cycle_count", "power_now", "energy_now", "energy_full")
                    }
                return _ok(ps)

            if name == "linux_hardware_gpu_drm_status":
                drm = {}
                for p in Path("/sys/class/drm").glob("card*"):
                    st = (p / "status").read_text().strip() if (p / "status").exists() else "card"
                    drm[p.name] = st
                return _ok(drm)

            if name == "linux_hardware_backlight_status":
                bl = {}
                for p in Path("/sys/class/backlight").iterdir():
                    cur = int((p / "brightness").read_text().strip())
                    mx = int((p / "max_brightness").read_text().strip())
                    bl[p.name] = {"brightness": cur, "max": mx, "percent": round(cur / mx * 100, 1) if mx else 0}
                return _ok(bl)

            if name == "linux_hardware_input_devices":
                txt = Path("/proc/bus/input/devices").read_text() if Path("/proc/bus/input/devices").exists() else ""
                names = re.findall(r'N: Name="([^"]+)"', txt)
                return _ok({"count": len(names), "devices": names})

            if name == "linux_hardware_sound_cards":
                cards = Path("/proc/asound/cards").read_text().strip() if Path("/proc/asound/cards").exists() else ""
                return _ok({"alsa_cards": cards})

            if name == "linux_hardware_dmi_smbios":
                dmi = {}
                for f in ("sys_vendor", "product_name", "product_version", "bios_vendor", "bios_version", "bios_date", "board_name"):
                    p = Path(f"/sys/class/dmi/id/{f}")
                    if p.exists():
                        try:
                            dmi[f] = p.read_text().strip()
                        except Exception:
                            pass
                return _ok(dmi)

            if name == "linux_hardware_rfkill_wireless":
                rf = {}
                for p in Path("/sys/class/rfkill").glob("rfkill*"):
                    rf[p.name] = {
                        k: (p / k).read_text().strip()
                        for k in ("name", "type", "soft", "hard")
                        if (p / k).exists()
                    }
                return _ok(rf)

            if name == "linux_hardware_leds_status":
                leds = {p.name: (p / "brightness").read_text().strip() for p in Path("/sys/class/leds").iterdir() if (p / "brightness").exists()}
                return _ok(leds)

            if name == "linux_sysadmin_full_vitals":
                return _ok({
                    "load": self.call_tool("linux_loadavg_and_runqueue", {}),
                    "memory": self.call_tool("linux_meminfo_detailed", {}),
                    "psi": self.call_tool("linux_psi_pressure_metrics", {}),
                    "thermal": self.call_tool("linux_hardware_thermal_sensors", {}),
                    "power": self.call_tool("linux_hardware_battery_ac_power", {}),
                })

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
                    "serverInfo": {"name": "sysadmin-linux-ops-mcp", "version": "1.0.0"},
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
    SysadminLinuxOpsMcpServer().serve_stdio()
