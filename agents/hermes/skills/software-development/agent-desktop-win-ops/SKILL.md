---
name: agent-desktop-win-ops
description: "Use when driving Windows GUI apps via agent-desktop.exe CLI."
version: 1.0.0
author: Morgan (Hermes) — distilled from agent-desktop-win v1.2.0 (Envelope 2.6)
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [windows, uia, agent-desktop, computer-use, softfac, gui, automation]
    category: software-development
    related_skills: [softfac-windows-operations, softfac-windows-desktop-orchestration, softfac-windows-remediation-automation]
---

# `agent-desktop.exe` Windows Operational Guide (v1.2.0 · Envelope 2.6)

Operational playbook for driving native Windows GUI apps via `agent-desktop.exe` (Native Rust UIA runtime, JSON envelope `2.6`). Complements `softfac-windows-operations` (which governs building/auditing the repo).

> **Scope note:** Windows-only (`agent-desktop.exe`). On NixOS `tonelico-nix`, use `~/computer-use/bin/cu` (`cu-toolkit` / `computer-use-router`) — never run Windows CLI commands on Linux.

Canonical loop: `status/permissions → snapshot/find → @<snapshot_id>:eN → actionability → act → read disposition & post_state → verify`.

## 1. Critical v1.2.0 Rules & Pitfalls

1. **Qualified refs only (`@<snapshot_id>:eN`) & PowerShell `@` splatting trap:**
   - Bare `@eN` and `--snapshot` fail with `INVALID_ARGS`. Always pass `@s8f3k2p9:e5`.
   - **In PowerShell, single-quote every ref (`'@s8f3k2p9:e5'`)** — an unquoted leading `@` is parsed as PowerShell splatting.
2. **`--app` matches executable name, NOT window title:**
   - Pass process image name from `list-apps` (e.g. `Notepad.exe`). When multiple windows share one executable (`WindowsTerminal.exe`, `explorer.exe`), run `list-windows` and target `--window-id w-<hwnd>`.
3. **Strict headless vs `--headed` split:**
   - **Headless (default, 0 focus steal):** `click`, `set-value`, `clear`, `select`, `check`, `uncheck`, `toggle`, `expand`, `collapse`, `scroll`, `scroll-to`. Prefer `set-value` over `type` for silent fills.
   - **Requires global `--headed` (before subcommand, or returns `POLICY_DENIED`):** `type`, `right-click`, `double-click`, `triple-click`, `focus`, `hover`, `drag`, `mouse-click`, `mouse-move`, `mouse-wheel`, `open-system-surface`, notification mutations.
4. **Minimized windows are offscreen:**
   - `minimized: true` marks all children offscreen. Call `agent-desktop restore --window-id w-<hwnd>` before `snapshot`; avoid `focus-window` unless foreground is required.
5. **Windows `launch` requires backslashes:**
   - Forward slashes (`C:/Path/App.exe`) return `INVALID_ARGS: Invalid app identifier`. Pass `'C:\Path\App.exe'` or a bare System32 binary (`notepad.exe`).
6. **Secret-safe `--stdin` input:**
   - Use `printf '%s' ... | agent-desktop set-value @snap:e2 --stdin` (or `type --stdin`, `clipboard-set --stdin`) to keep sensitive values out of process `argv` and redact `post_state.value` from JSON. Never put sensitive text in `batch` JSON args.
7. **Always pass `--role` with `find` on complex web UIA trees (Gmail, Electron):**
   - Web apps emit `role: "unknown"` nodes that make bare `find --name` fail with `INVALID_ARGS: RefEntry contains an invalid role`. Always pair with `--role` (e.g., `--role link`, `--role button`).
8. **Qt `QLineEdit` & `QTreeWidget` quirks:**
   - `set-value` (`ValuePattern.SetValue`) does not emit Qt's `textEdited`, leaving Submit/Register buttons disabled → use `--headed focus` + `press ctrl+a` + `--headed type` (or `clipboard-set` + `press ctrl+v`).
   - Unnamed custom-painted `QTreeWidget` rows share identical identity (`AMBIGUOUS_TARGET`) → take 1:1 pixel `screenshot --window-id w-<hwnd>` and use `--headed mouse-click --xy <x>,<y>`.
9. **PowerShell `$PID` & `Start-Process` space-splitting pitfalls:**
   - `$PID` / `$pId` is reserved read-only in PowerShell (`SessionStateUnauthorizedAccessException`); use `$procId` / `$targetPid`.
   - `Start-Process -ArgumentList` splits arguments containing spaces unless inner-quoted; prefer Python `subprocess.Popen([exe, "--flag=Value With Space"])`. In MSYS/Git-Bash, use `powershell.exe Start-Process` instead of `cmd.exe /c start` (which throws `Access is denied` on GUI binaries).

## 2. Core CLI Quick Reference

### Observation (Read-Only)
```powershell
agent-desktop status
agent-desktop permissions
agent-desktop list-apps
agent-desktop list-windows --app "Notepad.exe"
agent-desktop list-surfaces --app "Notepad.exe"
# Dense apps (>50 controls): skeleton (depth 3) + incremental subtree drill
agent-desktop snapshot --skeleton --app "Code.exe" -i --compact
agent-desktop snapshot --root '@s8f3k2p9:e3' -i --compact
# Targeted lookup (use --limit 2 before mutating to prove uniqueness)
agent-desktop find --window-id w-328666 --role button --name "OK" --exact --limit 2
agent-desktop get '@s8f3k2p9:e2' --property value
agent-desktop get '@s8f3k2p9:e2' --property bounds   # check data.live == true before clicking!
agent-desktop is '@s8f3k2p9:e2' --property enabled  # result:false + applicable:false == UNKNOWN!
agent-desktop screenshot --window-id w-328666 out.png
```

### Interaction & Waits
```powershell
# Headless semantic (preferred)
agent-desktop click '@s8f3k2p9:e5'
agent-desktop set-value '@s8f3k2p9:e2' "value"
agent-desktop check '@s8f3k2p9:e6'                  # idempotent; prefer check/uncheck over toggle
agent-desktop select '@s8f3k2p9:e7' "Option A"
agent-desktop expand '@s8f3k2p9:e8'
agent-desktop scroll-to '@s8f3k2p9:e10'

# Headed physical (takes foreground)
agent-desktop --headed type '@s8f3k2p9:e2' "text" --interval-ms 40
agent-desktop --headed double-click '@s8f3k2p9:e5'
agent-desktop --headed drag --from '@s8f3k2p9:e1' --to '@s8f3k2p9:e5' --drop-delay 800 --timeout-ms 10000
agent-desktop --headed mouse-click --xy 500,300
agent-desktop press ctrl+s --app "Notepad.exe" --wait-for "button:Save" --wait-timeout 5000

# Event/state waits (never fixed sleeps; in batch, action + wait captures baseline BEFORE action)
agent-desktop wait --element '@s8f3k2p9:e5' --predicate actionable --action type --timeout 5000
agent-desktop wait --window "Save As" --app "Notepad.exe" --timeout 10000
agent-desktop wait --menu --app "Notepad.exe" --timeout 3000
agent-desktop wait --event window-opened --app "Notepad.exe" --timeout 10000
```

### Sessions, Tracing & Batch
```powershell
$start = agent-desktop session start --name "run-1" | ConvertFrom-Json
$env:AGENT_DESKTOP_SESSION = $start.data.session_id
# Start session BEFORE first snapshot (session-scoped refs cannot see global snapshots)
agent-desktop batch '[{"command":"click","args":{"ref_id":"@s8f3k2p9:e1"}},{"command":"wait","args":{"event":"window-opened","app":"Notepad.exe","timeout":5000}}]' --stop-on-error
agent-desktop trace show --limit 50
agent-desktop session end $env:AGENT_DESKTOP_SESSION
```

## 3. Deep References (Load When Needed)

- `references/tree-and-verification-pitfalls.md` — Chromium/Electron 10–25s settle, covered-window freeze, depth vs settle, WPF permanent HWND binding, partial-tree/identity-proof flags, 4-way delivery & anti-replay contract, reshaped-value verification, actionability & occlusion checks, headless Save-As recipe.
- `references/permissions-shell-and-troubleshooting.md` — UIPI boundary (`E_ACCESSDENIED`), why `SendInput` return values lie, blocked key combos, protected processes, `AGENT_DESKTOP_HOME` DACL / foreign-principal fix, cross-process interaction lease, shell surfaces, notification index fingerprinting, UWP `ApplicationFrameHost` suspension, COM MTA, DPI awareness, unsigned binary execution controls.
