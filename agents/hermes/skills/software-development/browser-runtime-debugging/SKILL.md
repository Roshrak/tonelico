---
name: browser-runtime-debugging
description: "Use when debugging or fixing browser DOM/extensions via CDP."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [cdp, browser, chromium, extension, dom, debugging, verification]
    related_skills: [desktop-reliability, inspecting-hermes-desktop-dom]
---

# Browser Runtime Debugging & Extension Remediation via CDP

Protocol for inspecting, diagnosing, and fixing browser DOM issues, visual artifacts, and intrusive extension injections live via Chrome DevTools Protocol (CDP).

## 1. Target Discovery
- Chromium and Electron instances run with `--remote-debugging-port=9222`.
- Probe active pages:
  ```bash
  curl -s http://127.0.0.1:9222/json
  ```
  Filter for targets with `"type": "page"` and extract their `webSocketDebuggerUrl` and `title`.

## 2. Live DOM Inspection via Built-in Node.js WebSocket
- Node.js 22+ includes native `WebSocket` (`globalThis.WebSocket`), eliminating external package dependencies.
- Evaluate expressions across tabs via CDP `Runtime.evaluate`:
  ```javascript
  const ws = new WebSocket(tab.webSocketDebuggerUrl);
  ws.onopen = () => {
    ws.send(JSON.stringify({
      id: 1,
      method: "Runtime.evaluate",
      params: {
        expression: `(() => {
          const els = Array.from(document.querySelectorAll("*")).filter(el =>
            el.textContent && el.textContent.includes("<target_text>")
          );
          return els.map(el => ({ tag: el.tagName, style: el.getAttribute("style"), html: el.outerHTML }));
        })()`,
        returnByValue: true
      }
    }));
  };
  ```

## 3. Tracing Injected Artifacts to Extensions
- Injected banners (e.g., fixed red warning bars, unwanted banners, overlays) are often added by extensions on non-HTTPS pages.
- Locate the extension source:
  ```bash
  grep -rn "<exact text>" ~/.config/chromium/Default/Extensions/
  ```
- Inspect `content.js` to see the injection logic (e.g., checking `window.location.protocol !== 'https:'` without whitelisting loopback or private addresses).

## 4. Two-Phase Remediation
1. **Persistent Fix (Source Patch):**
   - Edit the extension's `content.js` to neuter or restrict the function (e.g., exempting `localhost`, `127.0.0.1`, `::1`, or clearing the DOM injection logic completely).
2. **Immediate Live Fix (Zero-Restart Removal):**
   - Never force-kill the user's browser or reload tabs if avoidable.
   - Execute DOM removal live via CDP WebSocket across all active page tabs:
     ```javascript
     elements.forEach(el => el.remove());
     ```
   - This provides instant gratification and preserves active form inputs, playback, or work in progress.

## 5. Managing Extensions & Declarative Web Store Policies via `chrome://extensions` CDP
- **Declarative Policy-Managed Web Store Extensions (`ExtensionSettings`)**:
  - Prefer declarative `"ExtensionSettings"` (`"installation_mode": "normal_installed"`, `"toolbar_pin": "force_pinned"`, `"update_url": "https://clients2.google.com/service/update2/crx"`) in `/etc/chromium/policies/managed/default-browser.json` over unpacked `--load-extension` directories — policy-managed Web Store extensions install and update cleanly without triggering startup developer-mode warnings.
  - **Pitfall**: Never pass `--disable-background-networking` on Chromium's command line when using `ExtensionSettings` — it disables the background extension fetcher (`chrome.developerPrivate.autoUpdate()` / `repairExtension()`) so missing or newly declared policy extensions never download.
- **Enabling Unpacked `--load-extension` When Required**:
  - Chromium 138+ automatically disables unpacked `--load-extension` directories with `disable_reasons: [16777216]` (`DISABLE_UNSUPPORTED_DEVELOPER_EXTENSION`) unless Developer Mode is enabled in the profile (`"extensions": {"ui": {"developer_mode": true}}` in `Default/Preferences`) and allowed by policy (`"ExtensionDeveloperModeSettings": 0` in `/etc/chromium/policies/managed/default-browser.json`).
  - To enable Developer Mode and activate an unpacked extension live without restarting Chromium:
    1. Open a temporary `chrome://extensions` target via `PUT http://127.0.0.1:9222/json/new?chrome://extensions`.
    2. Connect to its `webSocketDebuggerUrl` and evaluate via `Runtime.evaluate` (`awaitPromise: true`):
       ```javascript
       await chrome.developerPrivate.updateProfileConfiguration({
         inDeveloperMode: true,
         isMv2DeprecationNoticeDismissed: true
       });
       await new Promise(r => chrome.management.setEnabled(extensionId, true, r));
       await chrome.developerPrivate.updateExtensionConfiguration({
         extensionId,
         pinnedToToolbar: true
       });
       ```
       - **Pitfall**: `chrome.developerPrivate.updateExtensionConfiguration` rejects `isActive` (`Unexpected property: 'isActive'`); always use `chrome.management.setEnabled(extensionId, true)` to enable an extension and `updateExtensionConfiguration` only for properties like `pinnedToToolbar`, `incognitoAccess`, or `fileAccess`.
    3. Close the temporary `chrome://extensions` tab via `http://127.0.0.1:9222/json/close/<tab_id>`.
- **Removing Installed Extensions Without Triggering `Error ⋮` or `ERR_FILE_NOT_FOUND`**:
  - To permanently purge retired or corrupted extension entries without leaving ghost entries in `chrome://extensions`, stop Chromium, delete their keys from `.extensions.settings.<id>` in both `~/.config/chromium/Default/Preferences` and `~/.config/chromium/Default/Secure Preferences` with `jq`, and remove their folders from `~/.config/chromium/Default/Extensions/`. Never delete an extension folder while Chromium is running without also disabling/removing its registry state, as Chromium's in-memory `ExtensionRegistry` rewrites `Preferences` on exit and displays the `Error ⋮` badge.
- **Browser Privacy & Performance Flag Pitfalls**:
  - Do not combine `--renderer-process-limit=4` and `--process-per-site` on desktop — once background extensions and service workers take 2–3 renderer slots, all interactive tabs get forced into a single V8 renderer thread and stutter.
  - Do not enable `--aggressive-cache-discard`, tiny `--media-cache-size`, or disable `BackForwardCache`/`Prerender2` — doing so constantly evicts decoded images and video buffers during scroll/playback and forces full network reloads on Back/Forward navigation.
  - Do not pass `--fingerprinting-canvas-measuretext-noise`, `--fingerprinting-client-rects-noise`, or `"DefaultLocalFontsSetting": 2` — randomizing `measureText()` and `getBoundingClientRect()` breaks UI box alignment on modern web apps and triggers anti-bot challenges.
- **Declarative LibreWolf Setup & Multi-Account Cookie Migration**:
  - LibreWolf 147+ uses XDG Base Directory (`~/.config/librewolf/librewolf/<profile>.default`) rather than `~/.librewolf/`. Configure settings via `programs.librewolf.policies.Preferences` and `SanitizeOnShutdown` (`Locked = true`, all `false`) in Home Manager so settings apply regardless of profile path and cookies/sessions survive browser restarts.
  - Replace legacy `privacy.resistFingerprinting = true` (which forces UTC timezone, light mode, and 60Hz frame caps) with `privacy.fingerprintingProtection = true` and synchronous `privacy.fingerprintingProtection.overrides = "+AllTargets,-CSSPrefersColorScheme,-JSDateTimeUTC,-FrameRate,-WindowDevicePixelRatio,-CanvasRandomization,-EfficientCanvasRandomization,-CanvasImageExtractionPrompt,-CanvasExtractionFromThirdPartiesIsBlocked,-CanvasExtractionBeforeUserInputIsBlocked,-WebGLRandomization,-WebGLRenderCapability"` (`StaticPrefs`). Never rely solely on per-domain `privacy.fingerprintingProtection.granularOverrides` for WebGL or 2D-canvas apps: `FingerprintingWebCompatService.init()` awaits `#importRemoteSettingsOverrides()` before calling `#importPrefOverrides()`, so `granularOverrides` misses the first tab loaded on startup until a manual page refresh (`CanvasRandomization` + `WebGLRenderCapability` remain active, corrupting `getImageData` reads and clamping `MAX_TEXTURE_SIZE = 2048`), and `+AllTargets` includes `WindowDevicePixelRatio` (spoofing `devicePixelRatio = 2` on `scale = 1.0` monitors). Also set `webgl.disabled = false` and `librewolf.webgl.prompt = false` in `programs.librewolf.settings` and `user.js` (`policies-schema.json` rejects `librewolf.*`).
  - **Universal Dark Mode & Hardcoded Light Site Inversion**:
    - `prefers-color-scheme: dark`, `ui.systemUsesDarkTheme = 1`, and `layout.css.prefers-color-scheme.content-override = 0` only work on web pages that define `@media (prefers-color-scheme: dark)` stylesheets. Websites that hardcode `#ffffff` backgrounds (such as Wattpad or FanFiction) ignore native browser dark mode flags completely and stay light.
    - To enforce dark mode across the entire web without breaking native dark pages, declaratively install Dark Reader (`addon@darkreader.org`) via `programs.librewolf.policies.ExtensionSettings` (`installation_mode = "normal_installed"`, `install_url = "https://addons.mozilla.org/firefox/downloads/latest/darkreader/latest.xpi"`).
    - Lock `browser.theme.unified-color-scheme = true` in `programs.librewolf.policies.Preferences` to prevent custom lightweight themes (such as persona themes lacking `"content_color_scheme": "dark"`) from overriding `browser.theme.content-theme` back to `2` (system/light) in `LightweightThemeConsumer.sys.mjs`.
    - Ensure `librewolf.overrides.cfg` is placed in both `~/.librewolf/` and `$LW_ROOT` (`~/.config/librewolf/librewolf/librewolf.overrides.cfg`), as LibreWolf 147+ prioritizes the XDG config path.
  - Add Google as the default search engine declaratively via `programs.librewolf.policies.SearchEngines` (`Default = "Google"`, `Add = [{ Name = "Google"; URLTemplate = "https://www.google.com/search?q={searchTerms}"; SuggestURLTemplate = "https://www.google.com/complete/search?client=firefox&q={searchTerms}"; }]`).
  - To migrate Chromium sessions and more than 10 Google accounts into LibreWolf: export decrypted cookies via CDP `Network.getAllCookies`, insert the primary session (`originAttributes = ""`) into `cookies.sqlite` (`moz_cookies` with `schemeMap = 2` for HTTPS or `3` for HTTP), and place accounts beyond Google's 10-account-per-jar limit into Firefox Multi-Account Containers (`originAttributes = "^userContextId=<N>"` in `moz_cookies` with matching `userContextId` entries in `containers.json`).
  - **Marionette Verification for Firefox/LibreWolf (CSS, Startup FPP & Live WebGL2)**:
    - For CSS/DOM checks without disturbing the active desktop, launch `librewolf --headless --no-remote --profile <scratch_copy> --marionette` on a dynamically bound `marionette.port`. For WebGL2/GPU verification, omit `--headless` and launch on the active compositor (`WAYLAND_DISPLAY` + `MOZ_ENABLE_WAYLAND=1`) with a scratch copy of the profile (`user.js`, `prefs.js`, `permissions.sqlite`) and `pageLoadStrategy: "eager"`—`--headless` bypasses the real Wayland/Mesa EGL path, `about:*` privileged URLs cannot be queried from Marionette content context, and hardcoding port `2828` collides with existing browser sessions.
    - **Pitfall (Detecting Startup Races vs. Post-Refresh State)**: Execute the first `WebDriver:Navigate` immediately after opening the session without sleeping on `about:blank` or calling `WebDriver:Refresh` first — delaying or refreshing masks async startup races (`FingerprintingWebCompatService.init()`) so `nav1` passes in test harnesses while breaking on cold browser launch. Verify `window.devicePixelRatio`, 2D canvas `getImageData` pixel determinism (`fillRect` -> `getImageData`), and `gl.getParameter(gl.MAX_TEXTURE_SIZE)` on that initial `nav1` load.
    - **Pitfall (Wayland `grim` Compositor Verification & Tab Occlusion)**: Do not trust `gl.readPixels` alone for WebGL rendering checks; close extra startup/extension tabs via `WebDriver:GetWindowHandles`/`CloseWindow` (extension welcome pages otherwise stay in the foreground), focus the browser window (`hyprctl dispatch focuswindow`), drive interactive `WheelEvent` zoom/view transitions, capture real Wayland frames (`grim -g "$GEOM"`), check PNG file-size drops for intermittent canvas blackouts, inspect downscaled (`~1024px` JPEG) frames with `vision_analyze`, and restore the user's original workspace in `finally`.
    - **Pitfall (Testing Unlocked Prefs Without Stripping Nix Mesa/EGL)**: Never invoke `librewolf-unwrapped` directly to bypass locked `policies.json` during WebGL debugging — it omits the Nix wrapper's `LD_LIBRARY_PATH` (`/run/opengl-driver/lib` / `libglvnd`) and breaks `getContext("webgl2")` (`MAX_TEXTURE_SIZE: 0`). Clone `/etc/profiles/per-user/aesc/bin/librewolf` to `$TMPDIR` and swap only the final `exec ... .librewolf-wrapped` line to `exec .../librewolf-unwrapped "$@"` so GPU drivers remain intact.
    - Drive Marionette TCP commands:
      1. Receive initial banner `{applicationType: "gecko", marionetteProtocol: 3}`.
      2. Send `WebDriver:NewSession` (`[0, 1, "WebDriver:NewSession", {"capabilities": {"pageLoadStrategy": "eager"}}]`).
      3. Send `WebDriver:Navigate` (`[0, 2, "WebDriver:Navigate", {"url": "<target_url>"}]`).
      4. Send `WebDriver:ExecuteScript` (`[0, 3, "WebDriver:ExecuteScript", {"script": "return {bg: window.getComputedStyle(document.body).backgroundColor, dark: window.matchMedia('(prefers-color-scheme: dark)').matches, dr: !!document.querySelector('.darkreader'), gl2: !!document.createElement('canvas').getContext('webgl2')};", "args": []}]`).
      5. Read evaluated state, close socket, terminate browser process (`os.getpid()`/direct handle, never `pkill -f` matching the harness), and remove the scratch profile.

## 6. Automating Embedded Router / Admin Web UIs over CDP
- **Server-side active-page state:** Embedded `.asp`/CGI web servers (e.g., Econet/ZTE/ISP ONTs) track the last-requested `.asp` page in server-side session state. Fetching other `.asp` pages via background `fetch()` shifts the server's active page context and causes subsequent form submissions to redirect or fail. Always navigate the tab back to the target page (`location.href = '/cgi-bin/...'`) and wait for `onload` initialization before calling `doSubmit()`.
- **Custom dropdown (`custom-select`) synchronization:** When `<select>` elements are wrapped in `.custom-select` containers, call the page's native selector helper (e.g., `setSelect(id, val)` / `cs_chooseoption`) and invoke its visibility/change handler (e.g., `Show_DNS_mode()`, `RATypeClick()`, `typev6Click()`) rather than setting `.value` alone, ensuring both hidden form fields and visible UI controls serialize accurately.
- **Upstream IPv6 verification before enabling LAN SLAAC/DHCPv6:** ISP ONTs often display a delegated WAN `/64` prefix (`wan_ipv6_stt: up`) even when the upstream OLT drops outbound IPv6 packets (`ping6_ret: 1`). After enabling LAN SLAAC/DHCPv6, immediately verify end-to-end routing with `ping -6 -c 3 -W 2 2606:4700:4700::1111`; if packet loss is 100%, disable LAN SLAAC and DHCPv6 so clients do not suffer Happy Eyeballs connection timeouts.

## 7. Independent Verification
- Follow the Three-Stage Execution Invariant:
  - Take a screenshot with `grim` (exporting `WAYLAND_DISPLAY=wayland-1`).
  - Run local OCR (`mcp__paddleocr__ocr`) or `vision_analyze` on the captured image, and re-read live DOM state via CDP `Runtime.evaluate`.
  - Verify that the target state is confirmed both in the DOM and on screen.
- **Investigating Unattached Visual Bug Reports & Screen Recordings**:
  - When the user reports a recent visual glitch without attaching a file, check `wl-paste -l` (Wayland clipboard) and the newest OBS screen recordings (`ls -lt ~/Videos/OBS/*.mp4`) in addition to screenshot directories.
  - For intermittent blackouts or strobing in video captures, extract high-fps tail segments via `ffmpeg`, scan extracted frame byte sizes to pinpoint blackout frames, and scale composite grids or HiDPI captures down (`<= 1296px` JPEG) before calling `vision_analyze` to prevent vision timeouts.
