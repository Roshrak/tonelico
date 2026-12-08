---
name: web-spa-automation-pitfalls
description: "Use when automating tricky SPAs, iframes, forms, or web meetings."
version: 1.0.0
author: Morgan (Hermes) — adapted for LibreWolf Marionette & NixOS
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [browser-use, librewolf, marionette, spa, react, iframes, forms, modals, web-conferencing]
    category: browser-use
    related_skills: [cu-toolkit, computer-use-router, browser-dialog-session-recovery]
---

# Web SPA, Iframe, Form & Conferencing Automation Pitfalls

Engine-agnostic DOM, SPA, iframe, modal, and web-client pitfalls translated for `~/computer-use/bin/cu browser` (LibreWolf Marionette v3 on `tonelico-nix`). Use whenever standard `click` / `fill` silently no-ops or targets the wrong element.

## 1. React & Modern SPA Event Pitfalls

### A. Pressable 5-Event Sequence (React / Comet / Custom Div Buttons)
Modern React apps bind handlers to pointer gestures rather than bare DOM `.click()`. When `cu browser click` or `el.click()` has no effect, dispatch the full sequence via `cu browser eval`:

```javascript
const el = document.querySelector('<selector>');
['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(type => {
  el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
});
```

### B. Controlled Input Native Setter (React 18 / Preact / Oracle JET)
Setting `input.value = '...'` via JS bypasses React's controlled state tracker, leaving Submit/Join buttons disabled.
- **First choice:** Use `cu browser fill "<selector>" "<value>"` (uses real WebDriver `ElementSendKeys`).
- **When scripting in `eval`:** Use the native prototype setter plus bubbling `input` and `change` events:

```javascript
const input = document.querySelector('<selector>');
Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set.call(input, 'Value');
input.dispatchEvent(new Event('input', { bubbles: true }));
input.dispatchEvent(new Event('change', { bubbles: true }));
```

### C. Scroll Before Measuring or Clicking (Viewport Clipping & High-DPI)
Elements below the fold fail clicks or return off-viewport rects. Always center the target before reading `getBoundingClientRect()` or clicking:

```javascript
el.scrollIntoView({ block: 'center', behavior: 'instant' });
```

### D. Stacked Modal DOM Leakage (`div[role="dialog"]` > 1)
Triggering sequential modals without waiting for the previous modal to unmount stacks multiple `div[role="dialog"]` nodes in the DOM; subsequent "Save"/"OK" selectors match hidden background dialogs.
- Check `document.querySelectorAll('div[role="dialog"]').length` before clicking modal actions.
- Explicitly close or wait for previous modals to unmount (or navigate cleanly) before opening the next item.
- After clicking Save on settings/avatar modals, check whether a **secondary confirmation dialog** (e.g., cross-service sync prompt) mounted on top before declaring completion.

### E. Duplicate `aria-label` & Custom Radio/Checkbox Traps
- **Duplicate `aria-label`:** Adjacent Cancel and Save controls can share an `aria-label`. Match by **exact visible text** (`el.innerText.trim() === '...'`) AND non-zero `getBoundingClientRect()`, never `aria-label` alone.
- **Custom radios/checkboxes:** Setting `.checked = true` or clicking an inner `<span>` fails to update framework state. Walk up to the enclosing container holding `input[type="radio"]` / `[role="radio"]`, click it, and **verify `aria-checked === 'true'` (or `.checked === true`)** afterward.

## 2. Forms, Honeypots & Google/Microsoft Forms

- **Honeypot inputs:** Signup forms inject invisible UUID-suffixed fields alongside visible inputs. Target exact `#id` or filter strictly by `el.offsetParent !== null && el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0` — never loose `[name*="..."]` substring selectors.
- **Phone-input widgets (`react-tel-input`):** JS prototype value setters leave `invalid-number` active and block submission. Use real keystroke entry (`cu browser fill`) in E.164 format (`+84...`, omitting the leading trunk `0`).
- **Google Forms custom controls (`jscontroller`) & hidden autosave backdrop:**
  - An `"Autosave your work"` / `"Tự động lưu câu trả lời của bạn"` overlay can dim the page without `[role="dialog"]`. Dismiss any visible `OK` / `Got it` / `Đã hiểu` button first.
  - Scroll each `role="radio"` / `role="checkbox"` `<div>` into center view, click via real click (not bare synthetic `.click()`), assert `aria-checked === 'true'` on every required question, and verify navigation to `/formResponse` after Submit.
- **Schedule-gated forms:** When a form reports closed ("no longer accepting responses"), inspect technical details / announcement dates before diagnosing it as an auth/permission failure.
- **Mutually exclusive platform settings:** When a documented setting is missing from a settings menu (e.g. privacy lock hidden while a creator/professional mode is enabled), check for conflicting account modes before assuming the selector changed.

## 3. Iframes & Coordinate Offsets

- **Iframe-relative `getBoundingClientRect()` offset rule:** `el.getBoundingClientRect()` evaluated inside a child iframe returns coordinates relative to the **iframe's viewport**, not the top-level document! Fixed headers (e.g. cloud console bars ~165px tall) shift every raw coordinate click off-target.
  - Always add `(iframeRect.left, iframeRect.top)` from the top-level document to the child element's center before issuing any top-level coordinate click.
  - Prefer Marionette frame switching (`WebDriver:SwitchToFrame` / `WebDriver:SwitchToParentFrame`) for DOM actions inside iframes so selectors execute natively in frame scope.

## 4. Web Terminals (`xterm.js` / Cloud Consoles)

- Clicking `.terminal` or the `<canvas>` often fails to grab keyboard focus. Explicitly focus the hidden helper first:
  ```javascript
  document.querySelector('textarea.xterm-helper-textarea')?.focus();
  ```
- Send real keystrokes (`cu browser` / `/dev/uinput`) rather than writing `.value`.
- Because `xterm.js` renders to `<canvas>` and omits prompt output from standard DOM text, verify command output with `cu browser screenshot <path>` + OCR (`tesseract`/`paddleocr`) or `vision_analyze`.

## 5. Downloads, Bulk Folders & Authenticated Attachments

- **Same-origin authenticated attachments:** If clicking a webmail download button silently fails or routes to an unexpected path, fetch same-origin attachment URLs inside the authenticated page context (`fetch(url, { credentials: 'include' })`) to inherit session cookies cleanly.
- **OneDrive / SharePoint bulk folders:** Click the top-level **Download** button with **zero items selected** so SharePoint bundles the full folder tree into one ZIP instead of triggering per-file rate limits.
- **LibreWolf download verification:** Wait for `.part` files in `~/computer-use/downloads/` to disappear and verify non-zero byte size + SHA-256 (`cu playbook download` handles this automatically).

## 6. Web Conferencing (Teams / Zoom Web Clients)

- **Direct web client URLs (skip native launcher prompts):**
  - Zoom: `https://app.zoom.us/wc/<meeting_id>/join?pwd=<passcode>`
  - Teams: `https://teams.cloud.microsoft/_#/meet/<meeting_id>?p=<passcode>` (or click "Continue on this browser" if redirected to `/dl/launcher/launcher.html`).
- **Pre-join safety & Zoom post-join auto-unmute trap:**
  - Verify Camera OFF and Mic MUTED before joining.
  - Use the React native value setter (or `cu browser fill`) on `#input-for-name` so the Join button enables.
  - After clicking Join Audio by Computer (`.join-audio-container__btn`), **immediately re-read `aria-label`**: if it flipped to `"mute my microphone"` (unmuted!), click again immediately to mute!
- **End-of-meeting supervision & NixOS audio capture:**
  - Require a **3-tick confirmation debounce** on end markers (`/postattendee`, host-ended banner, missing call toolbar) before terminating recording.
  - On NixOS (PipeWire): record output loopback from the PipeWire monitor sink via `pw-record` / `parec` (never Windows WASAPI/DirectShow).

## 7. Authentication, 2FA & Session Safety

- **Credentials & 2FA:** Never compute raw TOTP codes from secrets, never type passwords manually, and never print tokens/secrets. Stop at login/MFA walls or use `browser_vault` / `browser_vault_enter_code` when available.
- **Live 2FA challenge trap:** Never close or restart the browser while a push/number-match 2FA challenge is pending — closing invalidates the server challenge token. Wait for Roshrak to complete it first.
- **Never kill Roshrak's personal LibreWolf:** Always use the isolated `~/computer-use/profile` (`cu-browser`). Closing all LibreWolf windows requires explicit one-shot `cu-gate` approval.
