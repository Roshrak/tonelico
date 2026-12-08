# Windows Permissions, UIPI, Shell Surfaces & Troubleshooting

## 1. Integrity Levels & UIPI Boundary

Windows gates automation by **process integrity level** (no macOS TCC permission dialog):
- **Same-integrity targets** work with zero grants (`agent-desktop permissions` probes UIA live).
- **UIPI (Medium → High elevated target):**
  - **Reads succeed** across the boundary (UIA tree, bounds, `WM_GETTEXT`).
  - **Writes fail** with `PERM_DENIED` (`COM HRESULT 0x80070005 E_ACCESSDENIED`). Fix: elevate the driving terminal to match, or avoid elevated targets.
  - **`SendInput` return values prove NOTHING:** Win32 `SendInput` reports success even when UIPI silently drops every event. Only process-token integrity checks or fresh post-action readbacks distinguish delivered from dropped input.
- **`focus-window`** crosses UIPI (gated by Windows foreground-lock heuristic instead); if focus cannot be confirmed before timeout, higher-integrity returns `PERM_DENIED` and equal-integrity returns `ACTION_FAILED`.

## 2. Hard-Blocked Key Combos, Protected Processes & Interaction Lease

- **Blocked shortcuts** (all modifier orders, `meta`/`cmd`/`super` → `win` aliases, and modifier supersets like `alt+shift+tab` return `POLICY_DENIED`; require `--force`):
  `alt+f4`, `win+l`, `win+d`, `alt+tab`, `win+r`, `win+x`, `win+e`, `ctrl+shift+esc`.
  (`ctrl+alt+delete` cannot be synthesized by `SendInput` at all.)
- **Protected processes** (`close-app` refuses with `INVALID_ARGS`, `not_delivered`):
  `csrss.exe`, `wininit.exe`, `winlogon.exe`, `services.exe`, `lsass.exe`, `smss.exe`, `lsaiso.exe`, `dwm.exe`, `explorer.exe`.
- **Cross-process interaction lease:** Interactive commands acquire an exclusive token-derived lock file so concurrent processes cannot interleave focus/clicks/typing. Do not bypass the lease; serialize multi-step sequences (e.g., spreadsheet cell click → edit → commit) in one writer because the lease covers individual commands, not compound transactions.

## 3. State Directory DACL & Foreign-Principal Ownership

- `agent-desktop` enforces strict DACLs on `~/.agent-desktop` (`SYSTEM`, `Administrators`, current user only).
- **Sandbox ACE error** (`private file DACL grants an untrusted principal`, e.g. `CodexSandboxUsers`) or **cross-elevation ownership error** (`INTERNAL: private file parent is owned by a foreign principal`):
  - **Clean fix:** Point `AGENT_DESKTOP_HOME` to a fresh absolute directory owned by the current elevation level. Never loosen ACLs or take ownership to bypass the guard.
  - If a sandbox injected a stray ACE on a user-owned dir, remove only that ACE (e.g. `MSYS_NO_PATHCONV=1 icacls "<dir>" /remove "CodexSandboxUsers"`).

## 4. Shell Surfaces, Notifications & UWP Hosting

- **Shell surfaces** (`start-menu`, `taskbar`, `system-tray`, `system-tray-overflow`, `action-center`):
  - `open-system-surface` takes foreground → requires global `--headed` (`POLICY_DENIED` headless).
  - Read with `snapshot --surface <kind>` (never `snapshot --window-id` — shell windows are excluded from the normal window inventory).
  - `quick-settings` is invalid → use `action-center`.
- **Notifications (Action Center via UIA landmarks, no WinRT consent needed):**
  - `list-notifications` works headless ONLY if Action Center is already open; otherwise pass `--headed`. All mutations require `--headed`.
  - **Index is NOT identity:** Notifications reorder asynchronously. Every single-item mutation requires `--expected-app` or `--expected-title` fingerprint (`NOTIFICATION_NOT_FOUND` on drift).
  - **`wait --notification` toast gap:** Action Center collects toasts only while open, and each poll (~1.25s + 500ms sleep) opens/closes it. Hold Action Center open across the staging window if testing toast arrival so polls adopt it without closing.
  - **Output is unredacted** (contains background agent names, message titles/bodies) — treat as sensitive.
- **UWP / `ApplicationFrameHost` suspension:**
  - Suspended UWP apps (Settings, Calculator, etc.) drop their `CoreWindow`, so `list-windows` reports `ApplicationFrameHost` and PID checks fail closed. Activate the app to resume it, then re-list.
- **Cursor overlay + Job Objects:**
  - A harness `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` terminates the detached overlay renderer when the job closes (expected, not a defect). Overlay adds ~355 ms per headless click; leave disabled in tight loops.

## 5. Symptom-to-Fix Quick Matrix

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `COM multithreaded apartment` error | Embedding host thread initialized incompatible COM apartment | Initialize via library bootstrap entrypoint (caller defect, not target app) |
| Coordinate clicks land offset on scaled/multi-monitor setup | Process lacks Per-Monitor V2 DPI awareness or host locked it | Run from plain terminal (not embedded host); prefer qualified refs over `--xy` |
| Unsigned binary won't launch | SmartScreen (Mark-of-the-Web), AV quarantine, or Win11 Smart App Control | Verify SHA-256 checksum; npm install avoids MOTW; Smart App Control requires signed build or turning SAC off |
| `list-surfaces` shows `unclassified: ["menu"]` | Busy target couldn't be classified | Treat as **unknown**, not absent; retry after settle |
| `close-app` returns `ok: true` with `not_delivered` | App had already exited before signal | Read `disposition`, not `ok` alone |
