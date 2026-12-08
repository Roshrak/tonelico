# Windows UIA Trees, Actionability & Post-Action Verification Pitfalls

## 1. Chromium / Electron & WPF Tree Pitfalls

### Chromium 138+ Needs No Relaunch Flag
- Chromium 138+ exposes full UIA to any UIA client without `--force-renderer-accessibility`. Never kill/relaunch a running app just to pass accessibility flags.

### First Contact Is Thin — Wait 10–25s & Take a Fresh Snapshot
- The first UIA read triggers lazy renderer tree construction (~1/13th of settled nodes; 10–25s cold).
- Pass `--timeout-ms 30000` on `snapshot`. Because the initiating handle can keep serving the thin shell, issue a **new** `snapshot` process after settle instead of retrying on the old handle.

### Thin Tree with `children_count` = Depth Effect, Not Settling
- Chromium nests controls under deep unnamed wrapper groups. If boundary nodes carry `children_count` and refs but zero buttons/textfields appear, do NOT wait longer — raise `--max-depth` (default 10) or drill into a boundary ref with `snapshot --root '@snap:eN'`.

### Covered Windows Freeze First-Contact Counts Indefinitely
- A Chromium window completely occluded by other windows during launch/settle stays stuck at its small initial node count. Bring the target forward or minimize covering windows during settle, then snapshot again.

### WPF Early-Read Permanent HWND Provider Trap
- Reading a WPF window before its automation peer initializes permanently binds the generic HWND provider (`ClassName HwndWrapper[...]`, 0 children) for that handle; in-process retries never recover.
- **Fix:** After launching WPF apps, run `wait --event window-opened` (or brief settle wait) before first snapshot. If hit, take a fresh `snapshot` from a new handle.

### Unnamed Web Content & Partial-Tree Proof
- Off macOS, a ref resolves only if a complete window read proved `(role, native_id, name, description)` was unique (bounds and values are never identity).
- Check `data.complete`, `truncated`, `subtree_truncated`, and `identity_unproven` on every snapshot. When `identity_unproven: true`, refs fail later with `AMBIGUOUS_TARGET (identity_not_unique)` — retake with a larger `--timeout-ms` before acting.
- Identical twins with no unique identity have no ref path on Windows; use `--headed mouse-click --xy X,Y` (after checking `get --property bounds` reports `data.live: true`).

## 2. Four-Way Delivery, Anti-Replay & Post-Action Verification

Every stateful action (`set-value`, `clear`, `type`, `toggle`, `check`, `uncheck`, `expand`, `collapse`) executes **once**, then polls live state every 50 ms up to 400 ms.

| Outcome | Envelope Signal | Meaning | Required Next Step |
| :--- | :--- | :--- | :--- |
| **Not delivered** | `disposition.delivery == "not_delivered"`, `disposition.retry == "safe"` | Action failed pre-dispatch (e.g. `STALE_REF`, `WINDOW_NOT_FOUND`) | Safe to refresh snapshot and retry |
| **Delivered & verified** | `disposition.delivery == "delivered_verified"` | Element postcondition matched (`set-value`/`type` still set `application_commit: "not_verified"`) | Confirm document/app-level effect independently if critical |
| **Delivered, unverified** | `disposition.delivery == "delivered_unverified"` | App reported ok but no observable proof (`secure_field`, `insufficient_evidence`, `press`, `system-tray`, Save button) | Inspect `data.surfaces` (pending modal/alert?) and run a fresh `get`/`snapshot`/disk read before any retry |
| **Contradicted / Uncertain** | `ACTION_FAILED` + `details.kind: "post_action_verification"`, or `delivery_uncertain` (`retry: "unsafe"`) | Action WAS sent, but readback differed or timed out (`APP_UNRESPONSIVE` on modal menu) | **NEVER blind-retry.** Inspect `details.post_state` and live UI first! |

### Reshaped-Value False Failure (`set-value`)
- If an app trims whitespace, reformats a date, or normalizes `42` → `42.0`, `set-value` returns `ACTION_FAILED (post_action_verification)` even though the write succeeded! (Numeric tolerance applies only to `slider`, `incrementor`, `scrollbar`, `handle` — not `textfield`.)
- Always compare `details.post_state.value` against your input before retrying.

### Post-Action Overlays (`data.surfaces`)
- If `data.surfaces` lists `sheet`, `alert`, or `menu`, the app is blocked waiting on that overlay. Snapshot `--surface <kind>` (never the parent window, never `--skeleton` on a surface) and handle it next.

## 3. Actionability Checks & Occlusion

Before ref dispatch, core checks `visible`, `stable`, `enabled`, `supported_action`, `policy`, `editable`, and `receives_events` (pointer actions only):
- **Transient checks** (`visible`, `stable`, `enabled`, `receives_events`) poll ~100 ms until `--timeout-ms` expires. A disabled offscreen control is NOT scrolled while disabled.
- **Terminal checks** (`supported_action`, `policy`, `editable`) fail immediately (`ACTION_NOT_SUPPORTED` / `POLICY_DENIED`).
- **Occlusion (`receives_events`):** Fails with `reason: "occluded by <role>"` + `occluder: { role, name, bounds }`. Dismiss the occluder or bring target forward before retrying — blind retries fail identically. Note `receives_events` fails open (`unknown` still dispatches).
- **Right-click modal trap:** `right-click` can return `APP_UNRESPONSIVE` (`delivery_uncertain`) right after a modal context menu opens. Check `snapshot --surface menu` before retrying!

## 4. Headless Save-As Recipe (Zero Keystrokes)

1. `restore --app <exe>` if minimized (behind other windows is fine).
2. Find `File` menuitem → `expand` → `wait --menu --app <exe>` → `snapshot --surface menu` → `click` `Save As...`.
3. `wait --window "Save As" --app <exe>` → `list-windows` to grab dialog `w-<hwnd>`.
4. **Filter by BOTH `--name "File name"` AND `--role textfield`** — `"File name"` matches 3 controls (`statictext`, `combobox`, `textfield`), and only `textfield` accepts `set-value`.
5. `set-value` the **full absolute path** directly into the `File name` field (skips fragile folder navigation).
6. Click `Save` (`delivered_unverified` is normal on shell dialogs).
7. **Do NOT sleep 1–2s and check disk immediately** — the Windows shell can take >10s between click return and file write! Run `wait --window "<filename>"` then read the file back from disk to verify.
