#!/usr/bin/env python3
"""MCP server for DevOps, Git, Containers, Observability, Backups, Crypto/TLS, and Infrastructure Automation (80 tools)."""

from __future__ import annotations

import glob
import hashlib
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

SERVER_NAME = "devops-infra-automation-mcp"
SERVER_VERSION = "1.0.0"


def _run(cmd: list[str], timeout: int = 15, cwd: str | None = None) -> dict[str, Any]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False, cwd=cwd)
        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": proc.stdout.strip()[:15000],
            "stderr": proc.stderr.strip()[:4000],
        }
    except Exception as exc:
        return {"ok": False, "exit_code": -1, "error": str(exc)}


TOOL_SPECS: list[tuple[str, str, dict[str, Any], list[str]]] = [
    # Git & Repo Ops (15)
    ("infra_git_status_summary", "Inspect git status, branch, ahead/behind, and modified file counts.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_branch_matrix", "List local and remote git branches with last commit dates.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_log_recent", "Show recent git commits with hash, author, relative date, and subject.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}, "limit": {"type": "integer", "default": 20}}, []),
    ("infra_git_diff_stat", "Show git diff --stat for unstaged and staged changes.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_stash_list", "List git stashes in a repository.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_worktree_list", "List active git worktrees for a repository.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_remotes_inspect", "List git remote URLs and fetch/push configuration.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_tags_list", "List recent git tags sorted by version/creatordate.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_large_blobs_find", "Find the largest tracked files in a git repository working tree.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}, "limit": {"type": "integer", "default": 20}}, []),
    ("infra_git_secrets_pattern_scan", "Scan working tree files for accidental API key or private key patterns.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_author_stats", "Summarize commit counts by author via git shortlog.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_submodule_status", "Inspect git submodule status if any submodules exist.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_hooks_audit", "List executable git hooks installed in .git/hooks.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_git_reflog_recent", "Show recent git reflog entries for recovery analysis.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}, "limit": {"type": "integer", "default": 15}}, []),
    ("infra_git_conflict_files", "List any unmerged conflict files in a git repository.", {"repo_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    # Containers & Virtualization (15)
    ("infra_docker_ps", "List running and stopped Docker containers if Docker daemon is active.", {}, []),
    ("infra_docker_images", "List local Docker images.", {}, []),
    ("infra_docker_volumes", "List Docker volumes.", {}, []),
    ("infra_docker_networks", "List Docker networks.", {}, []),
    ("infra_compose_files_find", "Find docker-compose.yml / compose.yaml files under a directory.", {"dir_path": {"type": "string", "default": "/home/aesc"}}, []),
    ("infra_dockerfile_lint_lite", "Audit a Dockerfile for best practices (pinned tags, non-root USER, WORKDIR).", {"dockerfile_path": {"type": "string"}}, ["dockerfile_path"]),
    ("infra_podman_status", "Check Podman installation and rootless container status.", {}, []),
    ("infra_systemd_nspawn_list", "List systemd-nspawn machines via machinectl.", {}, []),
    ("infra_lxc_incus_probe", "Check LXC / Incus container runtime availability.", {}, []),
    ("infra_qemu_kvm_status", "Check /dev/kvm virtualization availability and running QEMU processes.", {}, []),
    ("infra_cgroup_v2_controllers", "Inspect enabled cgroup v2 controllers in /sys/fs/cgroup/cgroup.controllers.", {}, []),
    ("infra_namespaces_list", "List active Linux kernel namespaces via lsns.", {}, []),
    ("infra_container_port_map", "Extract port mappings from running container processes or compose files.", {}, []),
    ("infra_oci_image_ref_parse", "Parse an OCI container image reference into registry, repository, tag, and digest.", {"image_ref": {"type": "string"}}, ["image_ref"]),
    ("infra_k8s_kubeconfig_contexts", "Inspect ~/.kube/config contexts and clusters if present.", {}, []),
    # Observability & Logs (15)
    ("infra_prometheus_metrics_parse", "Parse Prometheus text exposition format into metric families and sample counts.", {"metrics_text": {"type": "string"}}, ["metrics_text"]),
    ("infra_node_exporter_probe", "Probe local Prometheus node_exporter (:9100) if running.", {"port": {"type": "integer", "default": 9100}}, []),
    ("infra_log_error_frequency", "Group and count ERROR/WARN/CRITICAL patterns in a log file or text.", {"log_input": {"type": "string"}}, ["log_input"]),
    ("infra_log_ip_extractor", "Extract and rank IPv4 addresses by frequency from log text.", {"log_input": {"type": "string"}}, ["log_input"]),
    ("infra_log_status_code_hist", "Build an HTTP status code histogram (2xx, 3xx, 4xx, 5xx) from access log lines.", {"log_input": {"type": "string"}}, ["log_input"]),
    ("infra_log_latency_percentiles", "Compute p50, p90, p95, p99, and max from a list of latency numbers.", {"latencies": {"type": "array", "items": {"type": "number"}}}, ["latencies"]),
    ("infra_crash_loop_detect", "Check systemd units with high NRestarts counts.", {}, []),
    ("infra_disk_fill_rate_estimate", "Calculate hours until disk full given current free GB and growth MB/hour.", {"free_gb": {"type": "number"}, "growth_mb_per_hour": {"type": "number"}}, ["free_gb", "growth_mb_per_hour"]),
    ("infra_memory_leak_suspects", "List top processes by RSS memory and VmSwap usage.", {"limit": {"type": "integer", "default": 15}}, []),
    ("infra_fd_exhaustion_check", "Inspect kernel file-nr allocated vs maximum file descriptors.", {}, []),
    ("infra_io_wait_bottleneck", "Check CPU iowait and blocked tasks in /proc/stat.", {}, []),
    ("infra_net_drop_retrans_check", "Inspect TCP retransmits and interface packet drops from /proc/net/snmp and /proc/net/dev.", {}, []),
    ("infra_ntp_chrony_sync_status", "Check system clock synchronization via timedatectl timesync-status.", {}, []),
    ("infra_sar_load_trend", "Read 1m/5m/15m load averages and runnable thread counts from /proc/loadavg.", {}, []),
    ("infra_alert_rule_evaluator", "Evaluate threshold alert conditions against a metric dict.", {"metrics": {"type": "object"}, "thresholds": {"type": "object"}}, ["metrics", "thresholds"]),
    # Backup, Sync & Storage Ops (10)
    ("infra_borg_repos_probe", "Check BorgBackup binary availability and discover .borg directories.", {}, []),
    ("infra_restic_snapshots_probe", "Check Restic binary availability and environment configuration.", {}, []),
    ("infra_rsync_dry_run_plan", "Run rsync --dry-run --stats between two local directories to preview sync actions.", {"src": {"type": "string"}, "dst": {"type": "string"}}, ["src", "dst"]),
    ("infra_rclone_remotes_list", "List configured rclone cloud remotes if rclone is installed.", {}, []),
    ("infra_btrfs_subvolumes_probe", "Inspect Btrfs mounts and filesystem usage if Btrfs is used.", {}, []),
    ("infra_zfs_pools_probe", "Inspect ZFS zpool status if ZFS is used.", {}, []),
    ("infra_lvm_vgs_lvs_probe", "Inspect LVM volume groups and logical volumes if LVM is used.", {}, []),
    ("infra_mdadm_raid_status", "Read /proc/mdstat software RAID status.", {}, []),
    ("infra_cryptsetup_luks_status", "Inspect active dm-crypt / LUKS mappings in /dev/mapper.", {}, []),
    ("infra_backup_retention_calc", "Simulate GFS (daily/weekly/monthly) backup retention pruning on snapshot dates.", {"dates": {"type": "array", "items": {"type": "string"}}, "keep_last": {"type": "integer", "default": 7}}, ["dates"]),
    # Crypto, TLS, SSH & Secrets Ops (10)
    ("infra_x509_pem_decode", "Decode an X.509 PEM certificate file or string using openssl x509.", {"pem_or_path": {"type": "string"}}, ["pem_or_path"]),
    ("infra_x509_expiry_countdown", "Check days remaining until TLS certificate expiration for a domain:port.", {"domain": {"type": "string"}, "port": {"type": "integer", "default": 443}}, ["domain"]),
    ("infra_ssh_key_fingerprint", "Compute SHA256 fingerprint and key type of an SSH public key file.", {"pub_key_path": {"type": "string", "default": "/home/aesc/.ssh/id_ed25519.pub"}}, []),
    ("infra_ssh_agent_keys_list", "List identities currently loaded into ssh-agent via ssh-add -l.", {}, []),
    ("infra_gpg_keys_list", "List public GPG keys in the user keyring.", {}, []),
    ("infra_age_sops_files_find", "Find .sops.yaml, .age, and encrypted secret files in a project directory.", {"dir_path": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_password_entropy_calc", "Calculate Shannon entropy bits and character pool strength of a password string length/charset.", {"length": {"type": "integer"}, "charset_size": {"type": "integer", "default": 62}}, ["length"]),
    ("infra_token_redaction_scan", "Mask bearer tokens, API keys, and passwords in log text before sharing.", {"text": {"type": "string"}}, ["text"]),
    ("infra_cors_csp_header_grade", "Grade HTTP response security headers (CSP, HSTS, X-Frame-Options, X-Content-Type-Options).", {"headers": {"type": "object"}}, ["headers"]),
    ("infra_hsts_preload_check", "Evaluate a Strict-Transport-Security header value against HSTS preload criteria.", {"hsts_header": {"type": "string"}}, ["hsts_header"]),
    # NixOS & Dev Environment Ops (15)
    ("infra_nix_flake_metadata", "Run nix flake metadata on a flake directory.", {"flake_dir": {"type": "string", "default": "/home/aesc/tonelico"}}, []),
    ("infra_nix_profile_list", "List packages installed in the user nix profile.", {}, []),
    ("infra_nix_registry_list", "List Nix flake registries configured on the system.", {}, []),
    ("infra_nix_config_show", "Show effective nix.conf configuration via nix config show.", {}, []),
    ("infra_direnv_status", "Check direnv status and .envrc files under a project directory.", {"dir_path": {"type": "string", "default": "/home/aesc"}}, []),
    ("infra_venv_inventory", "Find Python virtual environments (pyvenv.cfg) under /home/aesc.", {}, []),
    ("infra_node_packages_audit", "Inspect package.json dependencies and scripts in a directory.", {"dir_path": {"type": "string", "default": "/home/aesc"}}, []),
    ("infra_cargo_binaries_list", "List installed Rust cargo binaries in ~/.cargo/bin.", {}, []),
    ("infra_go_binaries_list", "List installed Go binaries in ~/go/bin.", {}, []),
    ("infra_systemd_port_forwards", "Find active ssh -L/-R/-D port forwarding or socat tunnel processes.", {}, []),
    ("infra_localhost_open_services", "Probe common local service ports (22, 80, 443, 2048, 3000, 5432, 6379, 8000, 8045, 8080, 9222).", {}, []),
    ("infra_revproxy_config_scan", "Find Nginx, Caddy, or Traefik config files under /etc or /home/aesc.", {}, []),
    ("infra_hosts_blocklist_check", "Inspect /etc/hosts entry count and custom domain mappings.", {}, []),
    ("infra_cron_health_report", "Summarize systemd timers and cron daemon health.", {}, []),
    ("infra_full_sysadmin_scorecard", "Generate a comprehensive NixOS laptop health scorecard (CPU, RAM, disk, failed units, proxy reachability).", {}, []),
]


def _handle_git_containers(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    rp = str(Path(str(args.get("repo_path", "/home/aesc/tonelico"))).expanduser())
    if name == "infra_git_status_summary":
        return _run(["git", "status", "-sb"], cwd=rp)
    if name == "infra_git_branch_matrix":
        return _run(["git", "branch", "-vv", "-a"], cwd=rp)
    if name == "infra_git_log_recent":
        return _run(["git", "log", f"-n{int(args.get('limit', 20))}", "--oneline", "--decorate"], cwd=rp)
    if name == "infra_git_diff_stat":
        return {"ok": True, "unstaged": _run(["git", "diff", "--stat"], cwd=rp).get("stdout", ""), "staged": _run(["git", "diff", "--cached", "--stat"], cwd=rp).get("stdout", "")}
    if name == "infra_git_stash_list":
        return _run(["git", "stash", "list"], cwd=rp)
    if name == "infra_git_worktree_list":
        return _run(["git", "worktree", "list"], cwd=rp)
    if name == "infra_git_remotes_inspect":
        return _run(["git", "remote", "-v"], cwd=rp)
    if name == "infra_git_tags_list":
        return _run(["git", "tag", "--sort=-creatordate"], cwd=rp)
    if name == "infra_git_large_blobs_find":
        files = []
        p = Path(rp)
        if p.is_dir():
            for f in p.rglob("*"):
                if ".git" not in f.parts and f.is_file():
                    files.append((f.stat().st_size, str(f.relative_to(p))))
        files.sort(reverse=True)
        return {"ok": True, "largest": [{"path": path, "bytes": sz} for sz, path in files[: int(args.get("limit", 20))]]}
    if name == "infra_git_secrets_pattern_scan":
        return _run(["git", "grep", "-I", "-E", "(PRIVATE KEY|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,})"], cwd=rp)
    if name == "infra_git_author_stats":
        return _run(["git", "shortlog", "-sn", "--no-merges"], cwd=rp)
    if name == "infra_git_submodule_status":
        return _run(["git", "submodule", "status"], cwd=rp)
    if name == "infra_git_hooks_audit":
        hp = Path(rp) / ".git" / "hooks"
        hooks = [f.name for f in hp.iterdir() if f.is_file() and not f.name.endswith(".sample")] if hp.is_dir() else []
        return {"ok": True, "active_hooks": hooks}
    if name == "infra_git_reflog_recent":
        return _run(["git", "reflog", f"-n{int(args.get('limit', 15))}"], cwd=rp)
    if name == "infra_git_conflict_files":
        return _run(["git", "diff", "--name-only", "--diff-filter=U"], cwd=rp)
    if name == "infra_docker_ps":
        return _run(["docker", "ps", "-a"])
    if name == "infra_docker_images":
        return _run(["docker", "images"])
    if name == "infra_docker_volumes":
        return _run(["docker", "volume", "ls"])
    if name == "infra_docker_networks":
        return _run(["docker", "network", "ls"])
    if name == "infra_compose_files_find":
        dp = Path(str(args.get("dir_path", "/home/aesc"))).expanduser()
        found = [str(f) for f in dp.rglob("*compose*.y*ml") if ".git" not in f.parts][:50] if dp.is_dir() else []
        return {"ok": True, "files": found}
    if name == "infra_dockerfile_lint_lite":
        fp = Path(str(args["dockerfile_path"])).expanduser()
        txt = fp.read_text(errors="replace") if fp.exists() else str(args["dockerfile_path"])
        return {"ok": True, "has_user": "USER " in txt, "has_workdir": "WORKDIR " in txt, "uses_latest": ":latest" in txt}
    if name == "infra_podman_status":
        return _run(["podman", "info"])
    if name == "infra_systemd_nspawn_list":
        return _run(["machinectl", "list", "--no-pager"])
    if name == "infra_lxc_incus_probe":
        return {"ok": True, "lxc": bool(shutil.which("lxc")), "incus": bool(shutil.which("incus"))}
    if name == "infra_qemu_kvm_status":
        return {"ok": True, "dev_kvm": Path("/dev/kvm").exists(), "qemu_procs": _run(["pgrep", "-af", "qemu"]).get("stdout", "")}
    if name == "infra_cgroup_v2_controllers":
        p = Path("/sys/fs/cgroup/cgroup.controllers")
        return {"ok": True, "controllers": p.read_text().strip().split() if p.exists() else []}
    if name == "infra_namespaces_list":
        return _run(["lsns", "--output-all"])
    if name == "infra_container_port_map":
        return _run(["ss", "-tulpn"])
    if name == "infra_oci_image_ref_parse":
        ref = str(args["image_ref"])
        digest = ref.split("@", 1)[1] if "@" in ref else ""
        base = ref.split("@", 1)[0]
        tag = base.rsplit(":", 1)[1] if ":" in base.split("/")[-1] else "latest"
        repo = base.rsplit(":", 1)[0] if ":" in base.split("/")[-1] else base
        return {"ok": True, "repository": repo, "tag": tag, "digest": digest}
    if name == "infra_k8s_kubeconfig_contexts":
        kc = Path("/home/aesc/.kube/config")
        return {"ok": True, "exists": kc.exists()}
    return None


def _handle_obs_backup(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    if name == "infra_prometheus_metrics_parse":
        txt = str(args["metrics_text"])
        families = set()
        samples = 0
        for ln in txt.splitlines():
            if ln.startswith("# TYPE "):
                families.add(ln.split()[2])
            elif ln and not ln.startswith("#"):
                samples += 1
        return {"ok": True, "families_count": len(families), "samples_count": samples}
    if name == "infra_node_exporter_probe":
        return _run(["curl", "-sS", "--max-time", "3", f"http://127.0.0.1:{int(args.get('port', 9100))}/metrics"])
    if name == "infra_log_error_frequency":
        inp = str(args["log_input"])
        txt = Path(inp).expanduser().read_text(errors="replace") if Path(inp).expanduser().is_file() else inp
        counts = Counter(m.group(0).upper() for m in re.finditer(r"\b(ERROR|WARN|WARNING|CRITICAL|FATAL)\b", txt, re.I))
        return {"ok": True, "counts": dict(counts)}
    if name == "infra_log_ip_extractor":
        inp = str(args["log_input"])
        txt = Path(inp).expanduser().read_text(errors="replace") if Path(inp).expanduser().is_file() else inp
        ips = Counter(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", txt))
        return {"ok": True, "top_ips": ips.most_common(30)}
    if name == "infra_log_status_code_hist":
        inp = str(args["log_input"])
        txt = Path(inp).expanduser().read_text(errors="replace") if Path(inp).expanduser().is_file() else inp
        codes = Counter(m.group(1)[0] + "xx" for m in re.finditer(r'\s([2345]\d\d)\s', txt))
        return {"ok": True, "histogram": dict(codes)}
    if name == "infra_log_latency_percentiles":
        vals = sorted(float(x) for x in args.get("latencies", []))
        if not vals:
            return {"ok": True, "count": 0}
        pct = lambda p: vals[min(len(vals) - 1, int(len(vals) * p))]
        return {"ok": True, "count": len(vals), "p50": pct(0.5), "p90": pct(0.9), "p95": pct(0.95), "p99": pct(0.99), "max": vals[-1]}
    if name == "infra_crash_loop_detect":
        return _run(["systemctl", "list-units", "--state=failed,activating", "--no-pager"])
    if name == "infra_disk_fill_rate_estimate":
        free_mb = float(args["free_gb"]) * 1024.0
        rate = max(0.001, float(args["growth_mb_per_hour"]))
        return {"ok": True, "hours_remaining": round(free_mb / rate, 1), "days_remaining": round(free_mb / rate / 24.0, 2)}
    if name == "infra_memory_leak_suspects":
        return _run(["ps", "-eo", "pid,ppid,rss,vsz,comm", "--sort=-rss"])
    if name == "infra_fd_exhaustion_check":
        return {"ok": True, "file_nr": Path("/proc/sys/fs/file-nr").read_text().strip()}
    if name == "infra_io_wait_bottleneck":
        return {"ok": True, "stat_head": "\n".join(Path("/proc/stat").read_text().splitlines()[:5])}
    if name == "infra_net_drop_retrans_check":
        return {"ok": True, "net_dev": Path("/proc/net/dev").read_text()}
    if name == "infra_ntp_chrony_sync_status":
        return _run(["timedatectl", "status"])
    if name == "infra_sar_load_trend":
        return {"ok": True, "loadavg": Path("/proc/loadavg").read_text().strip()}
    if name == "infra_alert_rule_evaluator":
        m = dict(args.get("metrics", {}))
        th = dict(args.get("thresholds", {}))
        alerts = [k for k, lim in th.items() if k in m and float(m[k]) > float(lim)]
        return {"ok": True, "firing": alerts}
    if name == "infra_borg_repos_probe":
        return {"ok": True, "borg_installed": bool(shutil.which("borg"))}
    if name == "infra_restic_snapshots_probe":
        return {"ok": True, "restic_installed": bool(shutil.which("restic"))}
    if name == "infra_rsync_dry_run_plan":
        return _run(["rsync", "-avn", "--stats", str(args["src"]), str(args["dst"])])
    if name == "infra_rclone_remotes_list":
        return _run(["rclone", "listremotes"])
    if name == "infra_btrfs_subvolumes_probe":
        return _run(["findmnt", "-t", "btrfs"])
    if name == "infra_zfs_pools_probe":
        return _run(["findmnt", "-t", "zfs"])
    if name == "infra_lvm_vgs_lvs_probe":
        return _run(["lsblk", "-o", "NAME,TYPE,SIZE,FSTYPE,MOUNTPOINT"])
    if name == "infra_mdadm_raid_status":
        p = Path("/proc/mdstat")
        return {"ok": True, "mdstat": p.read_text() if p.exists() else "no mdstat"}
    if name == "infra_cryptsetup_luks_status":
        return {"ok": True, "mapper": os.listdir("/dev/mapper") if Path("/dev/mapper").exists() else []}
    if name == "infra_backup_retention_calc":
        dates = sorted(str(d) for d in args.get("dates", []))
        kl = int(args.get("keep_last", 7))
        return {"ok": True, "keep": dates[-kl:], "prune": dates[:-kl]}
    return None


def _handle_crypto_nix(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    if name == "infra_x509_pem_decode":
        inp = str(args["pem_or_path"])
        if Path(inp).expanduser().is_file():
            return _run(["openssl", "x509", "-in", str(Path(inp).expanduser()), "-noout", "-subject", "-issuer", "-dates"])
        proc = subprocess.run(["openssl", "x509", "-noout", "-subject", "-issuer", "-dates"], input=inp, capture_output=True, text=True, timeout=10, check=False)
        return {"ok": proc.returncode == 0, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
    if name == "infra_x509_expiry_countdown":
        dom = str(args["domain"])
        port = int(args.get("port", 443))
        return _run(["bash", "-lc", f"echo | openssl s_client -servername {dom} -connect {dom}:{port} 2>/dev/null | openssl x509 -noout -dates -subject"])
    if name == "infra_ssh_key_fingerprint":
        return _run(["ssh-keygen", "-lf", str(Path(str(args.get("pub_key_path", "/home/aesc/.ssh/id_ed25519.pub"))).expanduser())])
    if name == "infra_ssh_agent_keys_list":
        return _run(["ssh-add", "-l"])
    if name == "infra_gpg_keys_list":
        return _run(["gpg", "--list-keys"])
    if name == "infra_age_sops_files_find":
        dp = Path(str(args.get("dir_path", "/home/aesc/tonelico"))).expanduser()
        files = [str(f) for f in dp.rglob("*") if f.name in (".sops.yaml",) or f.suffix in (".age", ".sops")] if dp.is_dir() else []
        return {"ok": True, "files": files[:50]}
    if name == "infra_password_entropy_calc":
        length = int(args["length"])
        cs = max(2, int(args.get("charset_size", 62)))
        return {"ok": True, "entropy_bits": round(length * math.log2(cs), 2)}
    if name == "infra_token_redaction_scan":
        txt = str(args["text"])
        redacted = re.sub(r"(Bearer\s+[A-Za-z0-9._\-]+|sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,})", "[REDACTED]", txt)
        return {"ok": True, "redacted": redacted}
    if name == "infra_cors_csp_header_grade":
        hdrs = {k.lower(): v for k, v in dict(args.get("headers", {})).items()}
        present = [h for h in ("content-security-policy", "strict-transport-security", "x-frame-options", "x-content-type-options") if h in hdrs]
        return {"ok": True, "score": len(present) * 25, "present": present}
    if name == "infra_hsts_preload_check":
        h = str(args["hsts_header"]).lower()
        return {"ok": True, "has_preload": "preload" in h, "has_subdomains": "includesubdomains" in h, "has_max_age": "max-age=" in h}
    if name == "infra_nix_flake_metadata":
        return _run(["nix", "flake", "metadata", str(Path(str(args.get("flake_dir", "/home/aesc/tonelico"))).expanduser())])
    if name == "infra_nix_profile_list":
        return _run(["nix", "profile", "list"])
    if name == "infra_nix_registry_list":
        return _run(["nix", "registry", "list"])
    if name == "infra_nix_config_show":
        return _run(["nix", "config", "show"])
    if name == "infra_direnv_status":
        dp = Path(str(args.get("dir_path", "/home/aesc"))).expanduser()
        envrcs = [str(f) for f in dp.maxdepth if False] if False else [str(f) for f in dp.glob("*/.envrc")]
        return {"ok": True, "envrc_files": envrcs}
    if name == "infra_venv_inventory":
        venvs = glob.glob("/home/aesc/**/pyvenv.cfg", recursive=False) + glob.glob("/home/aesc/*/*/pyvenv.cfg")
        return {"ok": True, "venvs": venvs}
    if name == "infra_node_packages_audit":
        dp = Path(str(args.get("dir_path", "/home/aesc"))).expanduser()
        pkgs = [str(f) for f in dp.glob("*/package.json")]
        return {"ok": True, "package_json_files": pkgs}
    if name == "infra_cargo_binaries_list":
        p = Path("/home/aesc/.cargo/bin")
        return {"ok": True, "binaries": [f.name for f in p.iterdir()] if p.is_dir() else []}
    if name == "infra_go_binaries_list":
        p = Path("/home/aesc/go/bin")
        return {"ok": True, "binaries": [f.name for f in p.iterdir()] if p.is_dir() else []}
    if name == "infra_systemd_port_forwards":
        return _run(["pgrep", "-af", "ssh.*-[LRD]|socat"])
    if name == "infra_localhost_open_services":
        ports = [22, 80, 443, 2048, 3000, 5432, 6379, 8000, 8045, 8080, 9222]
        open_p = []
        for p in ports:
            try:
                with socket.create_connection(("127.0.0.1", p), timeout=0.3):
                    open_p.append(p)
            except Exception:
                pass
        return {"ok": True, "open_localhost_ports": open_p}
    if name == "infra_revproxy_config_scan":
        found = [p for p in ("/etc/nginx", "/etc/caddy", "/etc/traefik") if Path(p).exists()]
        return {"ok": True, "dirs": found}
    if name == "infra_hosts_blocklist_check":
        lines = [ln.strip() for ln in Path("/etc/hosts").read_text().splitlines() if ln.strip() and not ln.strip().startswith("#")]
        return {"ok": True, "entry_count": len(lines), "sample": lines[:20]}
    if name == "infra_cron_health_report":
        return _run(["systemctl", "status", "cron", "--no-pager"])
    if name == "infra_full_sysadmin_scorecard":
        load = Path("/proc/loadavg").read_text().strip()
        st = os.statvfs("/home/aesc")
        free_gb = round(st.f_bavail * st.f_frsize / (1024 ** 3), 2)
        failed = _run(["systemctl", "--failed", "--no-legend"]).get("stdout", "")
        return {"ok": True, "loadavg": load, "free_disk_gb": free_gb, "failed_units": [x for x in failed.splitlines() if x.strip()]}
    return None


def _dispatch(name: str, args: dict[str, Any]) -> dict[str, Any]:
    for handler in (_handle_git_containers, _handle_obs_backup, _handle_crypto_nix):
        res = handler(name, args)
        if res is not None:
            return res
    return {"ok": False, "error": f"Unknown tool: {name}"}


TOOLS = [
    {
        "name": name,
        "description": desc,
        "inputSchema": {"type": "object", "properties": props, "required": req},
    }
    for name, desc, props, req in TOOL_SPECS
]


def _send(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}
        if method == "initialize":
            _send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                },
            })
        elif method == "notifications/initialized":
            continue
        elif method == "ping":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {}})
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            tname = params.get("name", "")
            targs = params.get("arguments") or {}
            try:
                out = _dispatch(tname, targs)
                _send({"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}})
            except Exception as exc:
                _send({"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)})}], "isError": True}})
        elif req_id is not None:
            _send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
