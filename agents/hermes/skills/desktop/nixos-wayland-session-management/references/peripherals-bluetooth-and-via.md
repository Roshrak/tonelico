# Bluetooth LE Peripherals (HoG / `uhid`) & Custom VIA Keyboards on NixOS Wayland

## 1. Troubleshooting Bluetooth LE Mice/Keyboards (HoG / `uhid`)
When a Bluetooth LE mouse or keyboard shows `Connected: yes` in `bluetoothctl` or the Noctalia bar but does not move the cursor or send keys in a Wayland session:
1. Check `/proc/bus/input/devices` and `/dev/input/event*` for a `uhid` kernel input node (`Sysfs=/devices/virtual/misc/uhid/...`) before inspecting the compositor:
   ```bash
   cat /proc/bus/input/devices | grep -A 8 -i "uhid"
   ```
   - **Pitfall**: Do not debug the Wayland compositor's `libinput` backend when `/proc/bus/input/devices` has no `uhid` entry for the Bluetooth device — Wayland compositors only consume kernel `/dev/input/event*` nodes created by BlueZ's `uhid` driver.
2. Inspect `journalctl -u bluetooth -n 50 --no-pager` for HoG errors:
   - `profiles/input/hog-lib.c:report_map_read_cb() Report Map read failed: Attribute requires authentication before read/write`
   - `profiles/input/hog-lib.c:proto_mode_read_cb() ATT protocol error`
   - **Pitfall (BlueZ 5.86 `bt_hog` In-Memory Wedge)**: In BlueZ `profiles/input/hog-lib.c`, if `report_map_read_cb()` fails once on an unauthenticated connection before SMP pairing finishes, `hog->get_rep_id` remains non-zero in memory and `hog->reports` is already populated. On subsequent reconnects (even after pairing completes), `remove_gatt_req()` skips reading the GATT `Report Map` (`0x2A4B`) and never calls `uhid_create()`, leaving the mouse `Connected: yes` with no `/dev/input/event*` node for the rest of `bluetoothd`'s lifetime.
3. Recover the device without re-pairing:
   - Confirm the bond and `[LongTermKey]` exist (`bluetoothctl info <MAC>` shows `Paired: yes`, `Bonded: yes`, `Trusted: yes`; redact any raw LTK/IRK values as `[REDACTED]` if inspecting `/var/lib/bluetooth`).
   - Restart `bluetooth.service` to clear the wedged in-memory `bt_hog` state in `bluetoothd`:
     ```bash
     /run/wrappers/bin/sudo systemctl restart bluetooth.service
     ```
   - Wake the BLE mouse/keyboard (move/click it so it advertises, or run `bluetoothctl connect <MAC>`) and verify the new `/devices/virtual/misc/uhid/...` node appears in `/proc/bus/input/devices` and `/run/wrappers/bin/sudo dmesg | tail -n 20`.
   - **Pitfall**: If capturing HCI packets with `btmon`, stop it with `pkill -x btmon` (exact process name) rather than `pkill -f btmon` — `-f` matches the parent shell command line and kills the subshell with `SIGTERM`.

## 2. Configuring Custom Keyboards via VIA & Raw HID on NixOS Wayland
When configuring custom QMK/VIA keyboards (e.g. Wave 75 RGB `36b0:3009`, Keychron, Womier) in pure Wayland (Niri/Hyprland/Sway/Umbriel):
1. **Wayland Flags for Electron VIA (`via-nativia`)**:
   - The packaged Electron binary defaults to X11 ozone and crashes with `Missing X server or $DISPLAY` in pure Wayland without XWayland.
   - Wrap or launch with `--ozone-platform-hint=auto --enable-features=UseOzonePlatform --no-sandbox` (e.g. in `~/.local/bin/via`).
   - Ensure `~/.config/gtk-3.0/noctalia-extensions.css` exists (even if empty) to prevent GTK theme parsing errors from spamming the logs.
2. **NixOS udev Permissions for Raw HID**:
   - Ensure the keyboard's vendor/product IDs have a udev rule exposing `hidraw*` to user sessions:
     ```nix
     KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="<VID>", ATTRS{idProduct}=="<PID>", MODE="0660", GROUP="users", TAG+="uaccess"
     ```
   - Verify access with `test -r /dev/hidrawX && test -w /dev/hidrawX`.
3. **Resolving VIA "Searching for devices..." Hangs**:
   - **V2 Definitions Toggle**: Custom keyboards whose JSON files lack the `v3` `$schema` are V2 definitions. Loading them on the **Design** tab while `Use V2 definitions (deprecated)` is **OFF** will preview the keymap but will fail to pair in the **Configure** tab. Always toggle `Use V2 definitions (deprecated)` to **ON** before clicking **Load Draft Definition**.
   - **Physical Wired Mode Requirement**: Tri-mode keyboards (Wired / 2.4G / Bluetooth) must be in active USB wired mode (e.g. `Fn + 5` on Wave 75; `Fn + 4` is 2.4G wireless). QMK/VIA configuration packets are ignored over wireless modes.
   - **Dongle Endpoint Interference**: If the wireless 2.4G USB dongle (`36b0:3002`) is plugged into the laptop alongside the USB cable, unplug it temporarily. Electron VIA's `select-hid-device` picks `deviceList[0]` automatically; if the dongle or the boot keyboard endpoint (`hidraw1`) sits before the raw HID endpoint (`hidraw2`, usagePage `0xFF60`), VIA sends probe packets to the wrong interface, receives `[Errno 11] Resource temporarily unavailable`, and hangs indefinitely.

## 3. Diagnosing Wireless Peripheral Battery Reporting (Bluetooth vs. 2.4 GHz)
When checking or adding keyboard/mouse battery tracking across Bluetooth and 2.4 GHz on NixOS:
1. **Check Native System Sources First (`upower` & `BlueZ`):**
   - Run `upower -d`, `ls /sys/class/power_supply/`, and `bluetoothctl info <MAC>`.
   - Bluetooth devices implementing standard GATT Battery Service (`0x180F`) report automatically into `upower` (`/org/freedesktop/UPower/devices/...`) with no vendor tools needed.
2. **Inspect 2.4 GHz USB Dongle HID Descriptors (`hid-generic` vs. Kernel/Userspace Driver):**
   - Standard `hid-generic` bindings on 2.4 GHz receivers do not populate `/sys/class/power_supply` unless the firmware exposes standard HID Battery Strength usages or a dedicated kernel/userspace HID driver polls them.
   - Check `lsusb` and inspect every interface under `/sys/bus/hid/devices/0003:<VID>:<PID>.*/{uevent,report_descriptor,hidraw}` to identify whether vendor-defined collections (`0xFF00`/`0xFF60`) exist and verify `/dev/hidraw*` `uaccess`/`0660` permissions in `/etc/udev/rules.d/`.
   - **ATK/VXE/Kysona 2.4 GHz mice (`VID 0x373B` / `0x3554`):** Speak the checksummed 17-byte `0x08` Kysona HID report protocol (`hid-kysona` kernel driver / `atk-info` / Chromium WebHID); compatible once `hidraw` permissions are present.
   - **RDMCTMZT / WOBKEY 2.4 GHz keyboards (`VID 0x36B0:3002`):** Do not expose standard HID battery reports or QMK/VIA raw HID access over the 2.4 GHz receiver (VIA requires USB wired mode).
3. **Evaluate Third-Party Battery Monitor Repos Before Adopting:**
   - Check the repo's `Makefile`/build files and `src/drivers/` against both host OS APIs and exact `VID:PID` tables before recommending or porting — lightweight Windows monitors (e.g. MinGW Win32 `SetupDi`/`HidD` taskbar binaries) cannot access Linux `/dev/hidraw*` or BlueZ natively even under Wine, and often cover only specific mouse protocols while missing `0x36B0` keyboards.

