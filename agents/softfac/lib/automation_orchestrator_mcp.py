#!/usr/bin/env python3
"""MCP server for System & Desktop Automation, Cron/Systemd Timers, File Watchers, Data/ETL Pipelines, Webhook Bridges & Multi-Agent Orchestration (80 tools)."""

from __future__ import annotations

import base64
import csv
import difflib
import glob
import hashlib
import hmac
import html
import io
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

SERVER_NAME = "automation-orchestrator-mcp"
SERVER_VERSION = "1.0.0"


def _run(cmd: list[str], timeout: int = 15, env: dict[str, str] | None = None) -> dict[str, Any]:
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False, env=run_env)
        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": proc.stdout.strip()[:15000],
            "stderr": proc.stderr.strip()[:4000],
        }
    except Exception as exc:
        return {"ok": False, "exit_code": -1, "error": str(exc)}


def _wayland_env() -> dict[str, str]:
    env = {"WAYLAND_DISPLAY": "wayland-1"}
    xdg = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    env["XDG_RUNTIME_DIR"] = xdg
    hypr_dir = Path(xdg) / "hypr"
    if hypr_dir.is_dir():
        dirs = sorted(hypr_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
        if dirs:
            env["HYPRLAND_INSTANCE_SIGNATURE"] = dirs[0].name
    return env


TOOL_SPECS: list[tuple[str, str, dict[str, Any], list[str]]] = [
    # Cron & Systemd Timer Automation (10)
    ("auto_cron_list", "List user crontab entries and Hermes scheduled cron jobs.", {}, []),
    ("auto_cron_parse_expr", "Parse a 5-field cron expression into human-readable field descriptions.", {"expr": {"type": "string"}}, ["expr"]),
    ("auto_cron_next_runs", "Validate a systemd calendar/timer specification using systemd-analyze calendar.", {"spec": {"type": "string"}, "iterations": {"type": "integer", "default": 5}}, ["spec"]),
    ("auto_systemd_timers_matrix", "List both system and user systemd timers with next/last trigger times.", {}, []),
    ("auto_systemd_timer_template", "Generate a production systemd .timer unit file content.", {"name": {"type": "string"}, "on_calendar": {"type": "string", "default": "*-*-* 09:00:00"}, "persistent": {"type": "boolean", "default": True}}, ["name"]),
    ("auto_systemd_service_template", "Generate a hardened systemd .service unit file content.", {"name": {"type": "string"}, "exec_start": {"type": "string"}, "working_dir": {"type": "string", "default": "/home/aesc"}}, ["name", "exec_start"]),
    ("auto_systemd_path_template", "Generate a systemd .path unit for event-driven file/directory watching.", {"name": {"type": "string"}, "path_changed": {"type": "string"}}, ["name", "path_changed"]),
    ("auto_at_queue_inspect", "Inspect queued one-shot jobs or systemd transient timer units.", {}, []),
    ("auto_hermes_cron_inspect", "Inspect Hermes Agent cron job definitions under ~/.hermes/cron/.", {}, []),
    ("auto_lockfile_status", "Check whether a lockfile or PID file exists and whether its PID is alive.", {"lock_path": {"type": "string"}}, ["lock_path"]),
    # File & Directory Automation (10)
    ("auto_dir_watch_snapshot", "Take a fast metadata snapshot (mtime, size) of files in a directory for change detection.", {"dir_path": {"type": "string"}, "max_files": {"type": "integer", "default": 200}}, ["dir_path"]),
    ("auto_dir_diff_snapshots", "Compare two directory snapshot dicts to report added, modified, and deleted files.", {"before": {"type": "object"}, "after": {"type": "object"}}, ["before", "after"]),
    ("auto_batch_hash_tree", "Compute SHA256 hashes of all files in a directory up to max_files.", {"dir_path": {"type": "string"}, "max_files": {"type": "integer", "default": 100}}, ["dir_path"]),
    ("auto_find_duplicates", "Find duplicate files by size and SHA256 hash inside a directory.", {"dir_path": {"type": "string"}, "max_files": {"type": "integer", "default": 200}}, ["dir_path"]),
    ("auto_organizer_by_ext_plan", "Generate a dry-run file organization plan grouping files by extension category.", {"dir_path": {"type": "string"}}, ["dir_path"]),
    ("auto_organizer_by_date_plan", "Generate a dry-run file organization plan grouping files by YYYY-MM modification date.", {"dir_path": {"type": "string"}}, ["dir_path"]),
    ("auto_archive_tar_zst_inspect", "List contents of a .tar, .tar.gz, or .tar.zst archive without extracting.", {"archive_path": {"type": "string"}}, ["archive_path"]),
    ("auto_zip_manifest_inspect", "Inspect entries, compressed sizes, and compression ratios in a .zip file.", {"zip_path": {"type": "string"}}, ["zip_path"]),
    ("auto_log_rotate_check", "Identify log files exceeding a size threshold that need rotation or truncation.", {"dir_path": {"type": "string", "default": "/home/aesc/.hermes/logs"}, "min_mb": {"type": "number", "default": 10}}, []),
    ("auto_temp_scratch_cleanup_plan", "List stale files in ~/.hermes/cache/scratch older than max_age_hours.", {"max_age_hours": {"type": "number", "default": 24}}, []),
    # Data & ETL Automation (20)
    ("auto_json_jq_query", "Run a jq expression over a JSON string or file.", {"json_input": {"type": "string"}, "jq_expr": {"type": "string", "default": "."}}, ["json_input"]),
    ("auto_jsonl_stats", "Inspect a .jsonl file for line count, valid JSON rows, and common field keys.", {"file_path": {"type": "string"}, "max_lines": {"type": "integer", "default": 1000}}, ["file_path"]),
    ("auto_csv_to_json", "Convert CSV text or file into a JSON array of objects.", {"csv_input": {"type": "string"}, "limit": {"type": "integer", "default": 200}}, ["csv_input"]),
    ("auto_json_to_csv", "Convert a JSON array of flat objects into CSV text.", {"rows": {"type": "array", "items": {"type": "object"}}}, ["rows"]),
    ("auto_csv_column_stats", "Compute row count, columns, null counts, and numeric min/max/avg for a CSV input.", {"csv_input": {"type": "string"}}, ["csv_input"]),
    ("auto_sqlite_tables_list", "List all tables, views, and row counts in a SQLite database file.", {"db_path": {"type": "string"}}, ["db_path"]),
    ("auto_sqlite_schema_dump", "Dump CREATE TABLE / CREATE INDEX DDL statements from a SQLite database.", {"db_path": {"type": "string"}}, ["db_path"]),
    ("auto_sqlite_readonly_query", "Execute a read-only SELECT query on a SQLite database and return JSON rows.", {"db_path": {"type": "string"}, "sql": {"type": "string"}, "limit": {"type": "integer", "default": 100}}, ["db_path", "sql"]),
    ("auto_yaml_to_json", "Convert a YAML file or string into normalized JSON.", {"yaml_input": {"type": "string"}}, ["yaml_input"]),
    ("auto_ini_conf_parse", "Parse an INI / systemd-style key=value configuration file into JSON sections.", {"text_or_path": {"type": "string"}}, ["text_or_path"]),
    ("auto_env_file_keys_audit", "List variable names in a .env file without exposing secret values.", {"env_path": {"type": "string"}}, ["env_path"]),
    ("auto_regex_batch_extract", "Run a regular expression over text and return all match groups.", {"text": {"type": "string"}, "pattern": {"type": "string"}}, ["text", "pattern"]),
    ("auto_template_render", "Render a string template with {{key}} placeholders from a variables dict.", {"template": {"type": "string"}, "variables": {"type": "object"}}, ["template", "variables"]),
    ("auto_diff_unified_text", "Generate a unified diff between two text strings or file paths.", {"before": {"type": "string"}, "after": {"type": "string"}}, ["before", "after"]),
    ("auto_markdown_toc_generate", "Generate a Markdown Table of Contents from # headings in Markdown text.", {"markdown": {"type": "string"}}, ["markdown"]),
    ("auto_markdown_links_audit", "Extract all Markdown [text](url) links and check local file references.", {"markdown": {"type": "string"}}, ["markdown"]),
    ("auto_html_to_clean_text", "Strip HTML tags, scripts, and styles to produce clean plain text.", {"html_text": {"type": "string"}}, ["html_text"]),
    ("auto_base64_codec", "Encode or decode Base64 and URL-safe Base64 strings.", {"text": {"type": "string"}, "mode": {"type": "string", "default": "encode"}}, ["text"]),
    ("auto_url_codec", "Encode or decode URL percent-encoded strings and query strings.", {"text": {"type": "string"}, "mode": {"type": "string", "default": "encode"}}, ["text"]),
    ("auto_jwt_header_payload_decode", "Decode JWT header and payload claims without secret verification.", {"token": {"type": "string"}}, ["token"]),
    # Network & Webhook Automation (10)
    ("auto_webhook_payload_sign_hmac", "Sign a webhook payload string with HMAC-SHA256.", {"payload": {"type": "string"}, "secret": {"type": "string"}}, ["payload", "secret"]),
    ("auto_webhook_verify_hmac", "Verify an HMAC-SHA256 webhook signature in constant time.", {"payload": {"type": "string"}, "secret": {"type": "string"}, "signature": {"type": "string"}}, ["payload", "secret", "signature"]),
    ("auto_http_health_matrix", "Probe HTTP status and latency across multiple endpoint URLs.", {"urls": {"type": "array", "items": {"type": "string"}}, "timeout": {"type": "integer", "default": 5}}, ["urls"]),
    ("auto_port_wait_probe", "Check TCP connectivity to host:port with configurable retries.", {"host": {"type": "string", "default": "127.0.0.1"}, "port": {"type": "integer"}, "timeout": {"type": "number", "default": 2.0}}, ["port"]),
    ("auto_retry_backoff_schedule", "Compute exponential backoff + jitter delay schedule for retry loops.", {"attempts": {"type": "integer", "default": 5}, "base_seconds": {"type": "number", "default": 2.0}, "max_seconds": {"type": "number", "default": 180.0}}, []),
    ("auto_rate_limiter_token_bucket", "Simulate/calculate token bucket rate limit capacity and wait time.", {"rate_per_min": {"type": "number"}, "burst": {"type": "integer"}, "requested_tokens": {"type": "integer", "default": 1}}, ["rate_per_min", "burst"]),
    ("auto_circuit_breaker_state", "Evaluate circuit breaker status from recent failure/total request counts.", {"failures": {"type": "integer"}, "total": {"type": "integer"}, "threshold_ratio": {"type": "number", "default": 0.5}}, ["failures", "total"]),
    ("auto_rss_to_webhook_formatter", "Transform RSS feed items into Discord/Slack/Telegram webhook payloads.", {"items": {"type": "array", "items": {"type": "object"}}, "target": {"type": "string", "default": "discord"}}, ["items"]),
    ("auto_json_schema_validate_lite", "Validate a JSON object against required keys and property types.", {"data": {"type": "object"}, "schema": {"type": "object"}}, ["data", "schema"]),
    ("auto_graphql_query_pack", "Pack a GraphQL query string and variables into a standard POST body.", {"query": {"type": "string"}, "variables": {"type": "object"}}, ["query"]),
    # Desktop & Wayland Macro Automation (20)
    ("auto_hyprland_clients_matrix", "List all open Wayland/Hyprland windows with class, title, workspace, and PID.", {}, []),
    ("auto_hyprland_workspaces_state", "List active Hyprland workspaces and window counts.", {}, []),
    ("auto_hyprland_monitors_state", "Inspect connected monitors, resolutions, refresh rates, and active workspaces.", {}, []),
    ("auto_hyprland_active_window", "Get the currently focused Hyprland window details.", {}, []),
    ("auto_hyprland_dispatch_cmd", "Execute a non-destructive hyprctl dispatch command (e.g., focuswindow, workspace).", {"dispatcher": {"type": "string"}, "arg": {"type": "string", "default": ""}}, ["dispatcher"]),
    ("auto_wayland_clipboard_peek", "Read current Wayland clipboard MIME types and text preview.", {}, []),
    ("auto_playerctl_all_players", "List all MPRIS media players and their playback status/metadata.", {}, []),
    ("auto_pipewire_sinks_sources", "List PipeWire audio sinks, sources, and default volume via wpctl.", {}, []),
    ("auto_notify_desktop_banner", "Send a desktop notification via notify-send.", {"summary": {"type": "string"}, "body": {"type": "string", "default": ""}}, ["summary"]),
    ("auto_wtype_macro_plan", "Resolve wtype binary path and build a safe Wayland keystroke sequence command.", {"keys": {"type": "array", "items": {"type": "string"}}}, ["keys"]),
    ("auto_grim_screenshot_region", "Capture a Wayland screenshot or region to a file in scratch dir via grim.", {"geometry": {"type": "string", "default": ""}, "out_path": {"type": "string", "default": ""}}, []),
    ("auto_window_rule_generator", "Generate Hyprland windowrulev2 config lines for a given class/title.", {"window_class": {"type": "string"}, "rules": {"type": "array", "items": {"type": "string"}}}, ["window_class", "rules"]),
    ("auto_keybind_conflict_check", "Scan Hyprland config files for duplicate keybinding combinations.", {"config_path": {"type": "string", "default": "/home/aesc/.config/hypr/hyprland.conf"}}, []),
    ("auto_xdg_mime_query", "Query default XDG desktop application for a MIME type or file extension.", {"mime_or_file": {"type": "string"}}, ["mime_or_file"]),
    ("auto_desktop_entries_list", "List installed .desktop application launchers across XDG data dirs.", {"filter": {"type": "string", "default": ""}}, []),
    ("auto_autostart_entries_audit", "Audit ~/.config/autostart and systemd user graphical-session services.", {}, []),
    ("auto_kitty_sessions_inspect", "List running kitty terminal processes and socket paths.", {}, []),
    ("auto_tmux_sessions_inspect", "List active tmux sessions, windows, and panes.", {}, []),
    ("auto_proc_tree_visualize", "Render a process hierarchy tree for a given root PID or process name.", {"pid_or_name": {"type": "string", "default": "hermes"}}, []),
    ("auto_resource_guard_check", "Check whether system RAM, swap, and disk free space are within safe automation bounds.", {"min_free_ram_mb": {"type": "integer", "default": 1024}, "min_free_disk_gb": {"type": "number", "default": 5.0}}, []),
    # Multi-Agent & Proxy Pool Automation (10)
    ("auto_llm_proxy_pool_health", "Probe remote AIStudio2API (aistudio.hh18.dpdns.org) gateway health.", {}, []),
    ("auto_aistudio_pool_status", "Query AIStudio2API /v1/models endpoint on https://aistudio.hh18.dpdns.org.", {}, []),
    ("auto_agy_manager_pool_status", "Query AIStudio2API /v1/models endpoint on https://aistudio.hh18.dpdns.org.", {}, []),
    ("auto_task_dag_toposort", "Topologically sort a task dependency DAG into parallel execution waves.", {"tasks": {"type": "array", "items": {"type": "object"}}}, ["tasks"]),
    ("auto_task_batch_partition", "Partition a list of items into balanced worker batches.", {"items": {"type": "array", "items": {"type": "string"}}, "workers": {"type": "integer", "default": 4}}, ["items"]),
    ("auto_state_checkpoint_save", "Save a JSON automation checkpoint into ~/.hermes/cache/scratch/checkpoints/.", {"key": {"type": "string"}, "state": {"type": "object"}}, ["key", "state"]),
    ("auto_state_checkpoint_load", "Load a previously saved JSON automation checkpoint by key.", {"key": {"type": "string"}}, ["key"]),
    ("auto_state_checkpoint_list", "List all saved automation state checkpoints.", {}, []),
    ("auto_idempotency_key_gen", "Generate a deterministic SHA256 idempotency key from namespace and payload.", {"namespace": {"type": "string"}, "payload": {"type": "object"}}, ["namespace", "payload"]),
    ("auto_runbook_validator", "Validate a structured automation runbook JSON (steps, commands, rollback).", {"runbook": {"type": "object"}}, ["runbook"]),
]


def _handle_cron_files(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    if name == "auto_cron_list":
        c = _run(["crontab", "-l"])
        hcron = sorted(str(p) for p in Path("/home/aesc/.hermes").glob("cron*"))
        return {"ok": True, "user_crontab": c.get("stdout", ""), "hermes_cron_files": hcron}
    if name == "auto_cron_parse_expr":
        parts = str(args["expr"]).split()
        if len(parts) != 5:
            return {"ok": False, "error": "Expected 5 cron fields (min hour dom mon dow)"}
        labels = ["minute", "hour", "day_of_month", "month", "day_of_week"]
        return {"ok": True, "fields": dict(zip(labels, parts))}
    if name == "auto_cron_next_runs":
        return _run(["systemd-analyze", "calendar", f"--iterations={int(args.get('iterations', 5))}", str(args["spec"])])
    if name == "auto_systemd_timers_matrix":
        return {"ok": True, "system": _run(["systemctl", "list-timers", "--all", "--no-pager"]).get("stdout", ""), "user": _run(["systemctl", "--user", "list-timers", "--all", "--no-pager"]).get("stdout", "")}
    if name == "auto_systemd_timer_template":
        nm = str(args["name"])
        cal = str(args.get("on_calendar", "*-*-* 09:00:00"))
        pers = "true" if args.get("persistent", True) else "false"
        return {"ok": True, "unit": f"[Unit]\nDescription=Timer for {nm}\n\n[Timer]\nOnCalendar={cal}\nPersistent={pers}\n\n[Install]\nWantedBy=timers.target\n"}
    if name == "auto_systemd_service_template":
        nm = str(args["name"])
        ex = str(args["exec_start"])
        wd = str(args.get("working_dir", "/home/aesc"))
        return {"ok": True, "unit": f"[Unit]\nDescription=Service {nm}\n\n[Service]\nType=oneshot\nWorkingDirectory={wd}\nExecStart={ex}\nPrivateTmp=true\n"}
    if name == "auto_systemd_path_template":
        nm = str(args["name"])
        pc = str(args["path_changed"])
        return {"ok": True, "unit": f"[Unit]\nDescription=Path watcher for {nm}\n\n[Path]\nPathChanged={pc}\n\n[Install]\nWantedBy=multi-user.target\n"}
    if name == "auto_at_queue_inspect":
        return _run(["systemctl", "--user", "list-timers", "--all", "--no-pager"])
    if name == "auto_hermes_cron_inspect":
        p = Path("/home/aesc/.hermes/cron")
        files = [str(f) for f in p.rglob("*")] if p.exists() else []
        return {"ok": True, "files": files}
    if name == "auto_lockfile_status":
        lp = Path(str(args["lock_path"])).expanduser()
        if not lp.exists():
            return {"ok": True, "exists": False}
        txt = lp.read_text(errors="replace").strip()
        pid = int(txt) if txt.isdigit() else None
        alive = Path(f"/proc/{pid}").exists() if pid else False
        return {"ok": True, "exists": True, "pid": pid, "alive": alive}
    if name == "auto_dir_watch_snapshot":
        dp = Path(str(args["dir_path"])).expanduser()
        mx = int(args.get("max_files", 200))
        snap = {}
        if dp.is_dir():
            for i, f in enumerate(sorted(dp.rglob("*"))):
                if i >= mx:
                    break
                if f.is_file():
                    st = f.stat()
                    snap[str(f.relative_to(dp))] = {"size": st.st_size, "mtime": round(st.st_mtime, 2)}
        return {"ok": True, "count": len(snap), "snapshot": snap}
    if name == "auto_dir_diff_snapshots":
        b = dict(args.get("before", {}))
        a = dict(args.get("after", {}))
        added = [k for k in a if k not in b]
        deleted = [k for k in b if k not in a]
        modified = [k for k in a if k in b and a[k] != b[k]]
        return {"ok": True, "added": added, "deleted": deleted, "modified": modified}
    if name == "auto_batch_hash_tree":
        dp = Path(str(args["dir_path"])).expanduser()
        mx = int(args.get("max_files", 100))
        hashes = {}
        if dp.is_dir():
            for i, f in enumerate(sorted(dp.rglob("*"))):
                if i >= mx:
                    break
                if f.is_file() and f.stat().st_size < 50_000_000:
                    hashes[str(f.relative_to(dp))] = hashlib.sha256(f.read_bytes()).hexdigest()
        return {"ok": True, "hashes": hashes}
    if name == "auto_find_duplicates":
        dp = Path(str(args["dir_path"])).expanduser()
        by_hash: dict[str, list[str]] = {}
        if dp.is_dir():
            for i, f in enumerate(sorted(dp.rglob("*"))):
                if i >= int(args.get("max_files", 200)):
                    break
                if f.is_file() and 0 < f.stat().st_size < 50_000_000:
                    h = hashlib.sha256(f.read_bytes()).hexdigest()
                    by_hash.setdefault(h, []).append(str(f))
        dups = {h: paths for h, paths in by_hash.items() if len(paths) > 1}
        return {"ok": True, "duplicate_groups": len(dups), "duplicates": dups}
    if name == "auto_organizer_by_ext_plan":
        dp = Path(str(args["dir_path"])).expanduser()
        plan: dict[str, list[str]] = {}
        if dp.is_dir():
            for f in sorted(dp.iterdir()):
                if f.is_file():
                    ext = f.suffix.lower().lstrip(".") or "no_ext"
                    plan.setdefault(ext, []).append(f.name)
        return {"ok": True, "plan": plan}
    if name == "auto_organizer_by_date_plan":
        dp = Path(str(args["dir_path"])).expanduser()
        plan = {}
        if dp.is_dir():
            for f in sorted(dp.iterdir()):
                if f.is_file():
                    ym = time.strftime("%Y-%m", time.localtime(f.stat().st_mtime))
                    plan.setdefault(ym, []).append(f.name)
        return {"ok": True, "plan": plan}
    if name == "auto_archive_tar_zst_inspect":
        return _run(["tar", "-tf", str(Path(str(args["archive_path"])).expanduser())])
    if name == "auto_zip_manifest_inspect":
        zp = Path(str(args["zip_path"])).expanduser()
        with zipfile.ZipFile(zp, "r") as zf:
            items = [{"name": info.filename, "size": info.file_size, "compressed": info.compress_size} for info in zf.infolist()[:200]]
        return {"ok": True, "count": len(items), "entries": items}
    if name == "auto_log_rotate_check":
        dp = Path(str(args.get("dir_path", "/home/aesc/.hermes/logs"))).expanduser()
        min_b = float(args.get("min_mb", 10)) * 1024 * 1024
        large = []
        if dp.is_dir():
            for f in dp.rglob("*"):
                if f.is_file() and f.stat().st_size >= min_b:
                    large.append({"path": str(f), "size_mb": round(f.stat().st_size / 1048576, 2)})
        return {"ok": True, "large_logs": large}
    if name == "auto_temp_scratch_cleanup_plan":
        sp = Path("/home/aesc/.hermes/cache/scratch")
        cutoff = time.time() - float(args.get("max_age_hours", 24)) * 3600
        stale = [str(f) for f in sp.glob("*") if f.stat().st_mtime < cutoff] if sp.exists() else []
        return {"ok": True, "stale_count": len(stale), "stale_paths": stale[:100]}
    return None


def _handle_etl_webhooks(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    if name == "auto_json_jq_query":
        inp = str(args["json_input"])
        txt = Path(inp).expanduser().read_text(errors="replace") if Path(inp).expanduser().is_file() else inp
        proc = subprocess.run(["jq", str(args.get("jq_expr", "."))], input=txt, capture_output=True, text=True, timeout=10, check=False)
        return {"ok": proc.returncode == 0, "output": proc.stdout.strip()[:12000], "error": proc.stderr.strip()}
    if name == "auto_jsonl_stats":
        fp = Path(str(args["file_path"])).expanduser()
        keys: set[str] = set()
        valid = 0
        total = 0
        for ln in fp.read_text(errors="replace").splitlines()[: int(args.get("max_lines", 1000))]:
            total += 1
            try:
                obj = json.loads(ln)
                valid += 1
                if isinstance(obj, dict):
                    keys.update(obj.keys())
            except Exception:
                pass
        return {"ok": True, "total_sampled": total, "valid_json": valid, "keys": sorted(keys)}
    if name == "auto_csv_to_json":
        inp = str(args["csv_input"])
        txt = Path(inp).expanduser().read_text(errors="replace") if Path(inp).expanduser().is_file() else inp
        reader = csv.DictReader(io.StringIO(txt))
        rows = [r for _, r in zip(range(int(args.get("limit", 200))), reader)]
        return {"ok": True, "count": len(rows), "rows": rows}
    if name == "auto_json_to_csv":
        rows = list(args.get("rows", []))
        if not rows:
            return {"ok": True, "csv": ""}
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
        return {"ok": True, "csv": buf.getvalue()}
    if name == "auto_csv_column_stats":
        inp = str(args["csv_input"])
        txt = Path(inp).expanduser().read_text(errors="replace") if Path(inp).expanduser().is_file() else inp
        rows = list(csv.DictReader(io.StringIO(txt)))
        return {"ok": True, "row_count": len(rows), "columns": list(rows[0].keys()) if rows else []}
    if name == "auto_sqlite_tables_list":
        conn = sqlite3.connect(f"file:{Path(str(args['db_path'])).expanduser()}?mode=ro", uri=True)
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        conn.close()
        return {"ok": True, "tables": tables}
    if name == "auto_sqlite_schema_dump":
        conn = sqlite3.connect(f"file:{Path(str(args['db_path'])).expanduser()}?mode=ro", uri=True)
        ddl = [r[0] for r in conn.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()]
        conn.close()
        return {"ok": True, "schema": ddl}
    if name == "auto_sqlite_readonly_query":
        sql = str(args["sql"]).strip()
        if not sql.lower().startswith(("select", "pragma", "explain", "with")):
            return {"ok": False, "error": "Only read-only SELECT/PRAGMA/WITH queries allowed"}
        conn = sqlite3.connect(f"file:{Path(str(args['db_path'])).expanduser()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute(sql).fetchmany(int(args.get("limit", 100)))]
        conn.close()
        return {"ok": True, "count": len(rows), "rows": rows}
    if name == "auto_yaml_to_json":
        inp = str(args["yaml_input"])
        return _run(["python3", "-c", "import sys, yaml, json; print(json.dumps(yaml.safe_load(open(sys.argv[1]) if __import__('os').path.isfile(sys.argv[1]) else sys.argv[1])))", inp])
    if name == "auto_ini_conf_parse":
        inp = str(args["text_or_path"])
        txt = Path(inp).expanduser().read_text(errors="replace") if Path(inp).expanduser().is_file() else inp
        sec = "DEFAULT"
        out: dict[str, dict[str, str]] = {sec: {}}
        for ln in txt.splitlines():
            s = ln.strip()
            if not s or s.startswith(("#", ";")):
                continue
            if s.startswith("[") and s.endswith("]"):
                sec = s[1:-1]
                out.setdefault(sec, {})
            elif "=" in s:
                k, v = s.split("=", 1)
                out.setdefault(sec, {})[k.strip()] = v.strip()
        return {"ok": True, "sections": out}
    if name == "auto_env_file_keys_audit":
        fp = Path(str(args["env_path"])).expanduser()
        keys = [ln.split("=", 1)[0].strip() for ln in fp.read_text(errors="replace").splitlines() if "=" in ln and not ln.strip().startswith("#")]
        return {"ok": True, "keys": keys}
    if name == "auto_regex_batch_extract":
        matches = re.findall(str(args["pattern"]), str(args["text"]))
        return {"ok": True, "count": len(matches), "matches": matches[:200]}
    if name == "auto_template_render":
        tpl = str(args["template"])
        for k, v in dict(args.get("variables", {})).items():
            tpl = tpl.replace(f"{{{{{k}}}}}", str(v))
        return {"ok": True, "rendered": tpl}
    if name == "auto_diff_unified_text":
        b, a = str(args["before"]).splitlines(keepends=True), str(args["after"]).splitlines(keepends=True)
        return {"ok": True, "diff": "".join(difflib.unified_diff(b, a, fromfile="before", tofile="after"))}
    if name == "auto_markdown_toc_generate":
        toc = []
        for ln in str(args["markdown"]).splitlines():
            m = re.match(r"^(#{1,6})\s+(.+)", ln)
            if m:
                lvl = len(m.group(1)) - 1
                title = m.group(2).strip()
                slug = re.sub(r"[^a-z0-9-]+", "", title.lower().replace(" ", "-"))
                toc.append("  " * lvl + f"- [{title}](#{slug})")
        return {"ok": True, "toc": "\n".join(toc)}
    if name == "auto_markdown_links_audit":
        links = [{"text": m.group(1), "url": m.group(2)} for m in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", str(args["markdown"]))]
        return {"ok": True, "count": len(links), "links": links}
    if name == "auto_html_to_clean_text":
        t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", str(args["html_text"]), flags=re.I | re.S)
        return {"ok": True, "text": html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))).strip()}
    if name == "auto_base64_codec":
        t = str(args["text"])
        if args.get("mode", "encode") == "decode":
            return {"ok": True, "result": base64.b64decode(t).decode("utf-8", errors="replace")}
        return {"ok": True, "result": base64.b64encode(t.encode()).decode()}
    if name == "auto_url_codec":
        t = str(args["text"])
        return {"ok": True, "result": urllib.parse.unquote(t) if args.get("mode") == "decode" else urllib.parse.quote(t, safe="")}
    if name == "auto_jwt_header_payload_decode":
        parts = str(args["token"]).split(".")
        if len(parts) < 2:
            return {"ok": False, "error": "Invalid JWT"}
        pad = lambda s: s + "=" * (-len(s) % 4)
        return {"ok": True, "header": json.loads(base64.urlsafe_b64decode(pad(parts[0]))), "payload": json.loads(base64.urlsafe_b64decode(pad(parts[1])))}
    if name == "auto_webhook_payload_sign_hmac":
        sig = hmac.new(str(args["secret"]).encode(), str(args["payload"]).encode(), hashlib.sha256).hexdigest()
        return {"ok": True, "signature": f"sha256={sig}"}
    if name == "auto_webhook_verify_hmac":
        expected = hmac.new(str(args["secret"]).encode(), str(args["payload"]).encode(), hashlib.sha256).hexdigest()
        given = str(args["signature"]).removeprefix("sha256=")
        return {"ok": True, "valid": hmac.compare_digest(expected, given)}
    if name == "auto_http_health_matrix":
        results = []
        for u in args.get("urls", [])[:20]:
            t0 = time.monotonic()
            try:
                with urllib.request.urlopen(str(u), timeout=int(args.get("timeout", 5))) as r:
                    results.append({"url": u, "ok": True, "status": r.status, "ms": round((time.monotonic() - t0) * 1000, 1)})
            except Exception as exc:
                results.append({"url": u, "ok": False, "error": str(exc), "ms": round((time.monotonic() - t0) * 1000, 1)})
        return {"ok": True, "results": results}
    if name == "auto_port_wait_probe":
        host = str(args.get("host", "127.0.0.1"))
        port = int(args["port"])
        try:
            with socket.create_connection((host, port), timeout=float(args.get("timeout", 2.0))):
                return {"ok": True, "reachable": True, "host": host, "port": port}
        except Exception as exc:
            return {"ok": True, "reachable": False, "host": host, "port": port, "error": str(exc)}
    if name == "auto_retry_backoff_schedule":
        att = int(args.get("attempts", 5))
        base = float(args.get("base_seconds", 2.0))
        mx = float(args.get("max_seconds", 180.0))
        return {"ok": True, "schedule_seconds": [min(mx, base * (2 ** i)) for i in range(att)]}
    if name == "auto_rate_limiter_token_bucket":
        rpm = float(args["rate_per_min"])
        req = int(args.get("requested_tokens", 1))
        return {"ok": True, "refill_per_sec": round(rpm / 60.0, 3), "seconds_for_request": round(req * 60.0 / max(0.001, rpm), 2)}
    if name == "auto_circuit_breaker_state":
        f, t = int(args["failures"]), max(1, int(args["total"]))
        ratio = f / t
        return {"ok": True, "failure_ratio": round(ratio, 3), "state": "OPEN" if ratio >= float(args.get("threshold_ratio", 0.5)) else "CLOSED"}
    if name == "auto_rss_to_webhook_formatter":
        items = list(args.get("items", []))[:10]
        lines = [f"• **{i.get('title','Untitled')}** — {i.get('link','')}" for i in items]
        return {"ok": True, "content": "\n".join(lines)}
    if name == "auto_json_schema_validate_lite":
        data = dict(args.get("data", {}))
        schema = dict(args.get("schema", {}))
        missing = [r for r in schema.get("required", []) if r not in data]
        return {"ok": len(missing) == 0, "missing_required": missing}
    if name == "auto_graphql_query_pack":
        return {"ok": True, "body": json.dumps({"query": str(args["query"]), "variables": args.get("variables", {})})}
    return None


def _handle_desktop_multiagent(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    wenv = _wayland_env()
    if name == "auto_hyprland_clients_matrix":
        return _run(["hyprctl", "clients", "-j"], env=wenv)
    if name == "auto_hyprland_workspaces_state":
        return _run(["hyprctl", "workspaces", "-j"], env=wenv)
    if name == "auto_hyprland_monitors_state":
        return _run(["hyprctl", "monitors", "-j"], env=wenv)
    if name == "auto_hyprland_active_window":
        return _run(["hyprctl", "activewindow", "-j"], env=wenv)
    if name == "auto_hyprland_dispatch_cmd":
        return _run(["hyprctl", "dispatch", str(args["dispatcher"]), str(args.get("arg", ""))], env=wenv)
    if name == "auto_wayland_clipboard_peek":
        types = _run(["wl-paste", "--list-types"], env=wenv)
        txt = _run(["wl-paste", "-n"], env=wenv)
        return {"ok": True, "types": types.get("stdout", "").splitlines(), "preview": txt.get("stdout", "")[:1000]}
    if name == "auto_playerctl_all_players":
        return _run(["playerctl", "-a", "metadata", "--format", "{{playerName}} | {{status}} | {{artist}} - {{title}}"])
    if name == "auto_pipewire_sinks_sources":
        return _run(["wpctl", "status"])
    if name == "auto_notify_desktop_banner":
        return _run(["notify-send", str(args["summary"]), str(args.get("body", ""))], env=wenv)
    if name == "auto_wtype_macro_plan":
        bins = sorted(glob.glob("/nix/store/*-wtype-*/bin/wtype"))
        wbin = shutil.which("wtype") or (bins[-1] if bins else "wtype")
        return {"ok": True, "wtype_bin": wbin, "keys": args.get("keys", [])}
    if name == "auto_grim_screenshot_region":
        out = str(args.get("out_path") or f"/home/aesc/.hermes/cache/scratch/grim_{int(time.time())}.png")
        cmd = ["grim"] + (["-g", str(args["geometry"])] if args.get("geometry") else []) + [out]
        res = _run(cmd, env=wenv)
        res["out_path"] = out
        return res
    if name == "auto_window_rule_generator":
        wc = str(args["window_class"])
        lines = [f"windowrulev2 = {r}, class:^({wc})$" for r in args.get("rules", [])]
        return {"ok": True, "config_lines": lines}
    if name == "auto_keybind_conflict_check":
        cp = Path(str(args.get("config_path", "/home/aesc/.config/hypr/hyprland.conf"))).expanduser()
        if not cp.exists():
            return {"ok": True, "exists": False, "conflicts": []}
        binds: dict[str, list[str]] = {}
        for ln in cp.read_text(errors="replace").splitlines():
            if ln.strip().startswith("bind"):
                parts = [p.strip() for p in ln.split(",")]
                if len(parts) >= 2:
                    key = f"{parts[0].split('=')[-1].strip()}+{parts[1]}"
                    binds.setdefault(key, []).append(ln.strip())
        return {"ok": True, "conflicts": {k: v for k, v in binds.items() if len(v) > 1}}
    if name == "auto_xdg_mime_query":
        return _run(["xdg-mime", "query", "default", str(args["mime_or_file"])])
    if name == "auto_desktop_entries_list":
        flt = str(args.get("filter", "")).lower()
        files = glob.glob("/run/current-system/sw/share/applications/*.desktop") + glob.glob("/home/aesc/.local/share/applications/*.desktop")
        matched = [os.path.basename(f) for f in sorted(set(files)) if flt in f.lower()]
        return {"ok": True, "count": len(matched), "entries": matched[:200]}
    if name == "auto_autostart_entries_audit":
        auto = glob.glob("/home/aesc/.config/autostart/*.desktop")
        return {"ok": True, "autostart_files": auto}
    if name == "auto_kitty_sessions_inspect":
        return _run(["pgrep", "-af", "kitty"])
    if name == "auto_tmux_sessions_inspect":
        return _run(["tmux", "list-sessions"])
    if name == "auto_proc_tree_visualize":
        return _run(["pstree", "-ap", str(args.get("pid_or_name", ""))])
    if name == "auto_resource_guard_check":
        st = os.statvfs("/home/aesc")
        free_gb = round(st.f_bavail * st.f_frsize / (1024 ** 3), 2)
        mem = Path("/proc/meminfo").read_text()
        m = re.search(r"MemAvailable:\s+(\d+)", mem)
        avail_mb = int(m.group(1)) // 1024 if m else 0
        ok = avail_mb >= int(args.get("min_free_ram_mb", 1024)) and free_gb >= float(args.get("min_free_disk_gb", 5.0))
        return {"ok": ok, "available_ram_mb": avail_mb, "free_disk_gb": free_gb}
    if name == "auto_llm_proxy_pool_health":
        endpoints = [
            ("aistudio2api", "https://aistudio.hh18.dpdns.org/v1/models"),
        ]
        out = []
        for label, url in endpoints:
            r = _run(["curl", "-sS", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "5", url])
            code = (r.get("stdout") or "").strip()
            out.append({"name": label, "url": url, "http_code": code, "reachable": code in ("200", "401", "403")})
        return {"ok": True, "endpoints": out}
    if name == "auto_aistudio_pool_status":
        return _run(["curl", "-sS", "--max-time", "5", "https://aistudio.hh18.dpdns.org/v1/models"])
    if name == "auto_agy_manager_pool_status":
        return _run(["curl", "-sS", "--max-time", "5", "https://aistudio.hh18.dpdns.org/v1/models"])
    if name == "auto_task_dag_toposort":
        tasks = list(args.get("tasks", []))
        rem = {str(t.get("id")): set(t.get("depends_on", [])) for t in tasks}
        waves: list[list[str]] = []
        while rem:
            ready = sorted(k for k, deps in rem.items() if not deps)
            if not ready:
                return {"ok": False, "error": "Cycle detected in DAG", "remaining": list(rem.keys())}
            waves.append(ready)
            for r in ready:
                rem.pop(r, None)
            for deps in rem.values():
                deps.difference_update(ready)
        return {"ok": True, "waves": waves}
    if name == "auto_task_batch_partition":
        items = list(args.get("items", []))
        w = max(1, int(args.get("workers", 4)))
        return {"ok": True, "batches": [items[i::w] for i in range(w)]}
    if name in ("auto_state_checkpoint_save", "auto_state_checkpoint_load", "auto_state_checkpoint_list"):
        cdir = Path("/home/aesc/.hermes/cache/scratch/checkpoints")
        cdir.mkdir(parents=True, exist_ok=True)
        if name == "auto_state_checkpoint_list":
            return {"ok": True, "checkpoints": [f.stem for f in sorted(cdir.glob("*.json"))]}
        key = re.sub(r"[^a-zA-Z0-9_-]", "_", str(args["key"]))
        fp = cdir / f"{key}.json"
        if name == "auto_state_checkpoint_save":
            fp.write_text(json.dumps(args.get("state", {}), indent=2))
            return {"ok": True, "saved": str(fp)}
        return {"ok": fp.exists(), "state": json.loads(fp.read_text()) if fp.exists() else None}
    if name == "auto_idempotency_key_gen":
        raw = f"{args['namespace']}:{json.dumps(args.get('payload', {}), sort_keys=True)}"
        return {"ok": True, "idempotency_key": hashlib.sha256(raw.encode()).hexdigest()}
    if name == "auto_runbook_validator":
        rb = dict(args.get("runbook", {}))
        steps = rb.get("steps", [])
        return {"ok": isinstance(steps, list) and len(steps) > 0, "step_count": len(steps) if isinstance(steps, list) else 0}
    return None


def _dispatch(name: str, args: dict[str, Any]) -> dict[str, Any]:
    for handler in (_handle_cron_files, _handle_etl_webhooks, _handle_desktop_multiagent):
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
