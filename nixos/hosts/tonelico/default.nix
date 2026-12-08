{ config, lib, pkgs, ... }:

let
  # Build against this host's selected kernel, keeping the previously verified
  # upstream revision rather than changing package inputs during restoration.
  acerWmiBattery = config.boot.kernelPackages.callPackage (
    { lib, stdenv, fetchFromGitHub, kernel }:
    stdenv.mkDerivation {
      pname = "acer-wmi-battery";
      version = "0.2.0";

      src = fetchFromGitHub {
        owner = "frederik-h";
        repo = "acer-wmi-battery";
        rev = "9f90d75cc9237aeed7964622d10dbdf4d2c7b518";
        hash = "sha256-CyKRpE3cnhEIFHc4Hal2PQUW7cd5k8+55S4QdSqGvNI=";
      };

      nativeBuildInputs = kernel.moduleBuildDependencies;
      hardeningDisable = [ "pic" ];

      buildPhase = ''
        runHook preBuild
        make -C ${kernel.dev}/lib/modules/${kernel.modDirVersion}/build M=$PWD modules
        runHook postBuild
      '';

      installPhase = ''
        runHook preInstall
        install -Dm644 acer-wmi-battery.ko \
          -t "$out/lib/modules/${kernel.modDirVersion}/extra"
        runHook postInstall
      '';

      meta = {
        description = "Acer WMI battery health control kernel module";
        homepage = "https://github.com/frederik-h/acer-wmi-battery";
        license = lib.licenses.gpl2Only;
        platforms = lib.platforms.linux;
      };
    }
  ) { };

  atkInfo = config.boot.kernelPackages.callPackage (
    { lib, stdenv, fetchFromGitHub, kernel, kernelModuleMakeFlags }:
    stdenv.mkDerivation {
      pname = "atk-info";
      version = "0.1.0-x1se";

      src = fetchFromGitHub {
        owner = "surfaceflinger";
        repo = "atk-info";
        rev = "60d230672cc0db3b4d0b026f8b41e3f2b0dfb7b6";
        hash = "sha256-04SpzhHD+yey/gnpxsvIgdaXi9Np0QwBJj7U4o3Dw/o=";
      };

      patches = [ ./atk-info-x1se.patch ];

      hardeningDisable = [ "pic" ];
      nativeBuildInputs = kernel.moduleBuildDependencies;
      makeFlags = kernelModuleMakeFlags ++ [
        "KDIR=${kernel.dev}/lib/modules/${kernel.modDirVersion}/build"
        "INSTALL_MOD_PATH=${placeholder "out"}"
        "INSTALL_MOD_DIR=extra"
        "INSTALL_MOD_STRIP=1"
        "DEPMOD=true"
      ];
      installTargets = [ "modules_install" ];
      installFlags = [
        "-C"
        "${kernel.dev}/lib/modules/${kernel.modDirVersion}/build"
        "M=$(PWD)"
      ];

      meta = {
        description = "Linux HID driver for ATK/Compx wireless mouse batteries via UPower";
        homepage = "https://github.com/surfaceflinger/atk-info";
        license = lib.licenses.gpl2Plus;
        platforms = lib.platforms.linux;
      };
    }
  ) { };
in

{
  imports = [ ./input-devices.nix ];

  # Hardware-adaptive kernel modules and low-latency driver options.
  # Device-specific units below check sysfs/DMI/CPU vendor before running, so
  # this host profile works on any future laptop or desktop without manual edits.
  boot.extraModulePackages = [ acerWmiBattery atkInfo ];
  # The 2nd screen (bare 1920x1080@60Hz LCD on a Realtek RTK 0x1920 driver board,
  # HDMI-A-1) drops its hot-plug line every few seconds. Force the connector
  # enabled AND supply its native 256-byte EDID in firmware so cold boots or
  # mid-flap probes never fall back to 1024x768 VESA modes.
  hardware.display = {
    edid.packages = [
      (pkgs.runCommand "edid-rtk-hdmi-1080p" { } ''
        mkdir -p "$out/lib/firmware/edid"
        ${pkgs.coreutils}/bin/base64 -di > "$out/lib/firmware/edid/rtk-hdmi-1080p.bin" <<'EOF'
        AP///////wBKiyAZgBAgGQAeAQOAAAB47O6Ro1RMmSYPUFQjCADRwLMAlQCBAGFARUCBQIHAAjqA
        GHE4LUBYLCUAWMMQAAAeAAAA/AAACiAgICAgICAgICAgAAAA/wAACiAgICAgICAgICAgAAAA/QA4
        P1RUEwAKICAgICAgAaMCAzLyTxAFBBMUH2xsbCdsbGxLTOIA1eMFwAAjCX8HgwEAAGcDDAAQADhI
        5gYFAWlpTwI6gBhxOC1AWCwlAFjDEAAAHgEdgBhxHBYgWCwlAFjDEAAAngAAAAAAAAAAAAAAAAAA
        AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAbg==
        EOF
        [ "$(${pkgs.coreutils}/bin/wc -c < "$out/lib/firmware/edid/rtk-hdmi-1080p.bin")" -eq 256 ]
      '')
    ];
    outputs."HDMI-A-1" = {
      edid = "rtk-hdmi-1080p.bin";
      mode = "1920x1080@60e";
    };
  };
  boot.extraModprobeConfig = ''
    options acer-wmi-battery enable_health_mode=1
    options atk_info poll_interval_ms=30000
    options snd_hda_intel power_save=0 power_save_controller=N
    options iwlwifi power_save=0
    options iwlmvm power_scheme=1
  '';
  systemd.services.acer-wmi-battery = {
    description = "Enable and verify Acer 80% battery charge limit";
    wantedBy = [ "multi-user.target" ];
    after = [ "systemd-modules-load.service" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      # Only Acer laptops with a battery have this firmware interface. Any other
      # machine skips the unit cleanly (exit 1 in ExecCondition is a skip).
      # Use POSIX shell globbing instead of `compgen` (absent in non-interactive bash).
      ExecCondition = pkgs.writeShellScript "acer-wmi-battery-only-on-acer" ''
        grep -qx 'Acer' /sys/class/dmi/id/sys_vendor || exit 1
        for b in /sys/class/power_supply/BAT*; do
          [ -e "$b" ] && exit 0
        done
        exit 1
      '';
      # Extra modules live outside kmod's default /lib/modules on NixOS.
      ExecStart = pkgs.writeShellScript "load-acer-wmi-battery" ''
        if [ -d "/run/current-system/kernel-modules/lib/modules/$(uname -r)" ]; then
          exec ${pkgs.kmod}/bin/modprobe --dirname /run/current-system/kernel-modules acer_wmi_battery enable_health_mode=1
        else
          exec ${pkgs.kmod}/bin/modprobe --dirname /run/booted-system/kernel-modules acer_wmi_battery enable_health_mode=1
        fi
      '';
      # Also reapply when the module is already loaded. Verify the driver's
      # firmware readback when present; skip gracefully on Acer models without it.
      ExecStartPost = pkgs.writeShellScript "verify-acer-battery-limit" ''
        set -eu
        control=/sys/bus/wmi/drivers/acer-wmi-battery/health_mode
        if [ ! -e "$control" ]; then
          printf 'Acer WMI battery health_mode interface not present on this model; skipping.\n'
          exit 0
        fi
        printf '1\n' > "$control"
        read -r enabled < "$control"
        if [ "$enabled" != 1 ]; then
          printf 'Acer 80%% charge limit was not accepted (health_mode=%s)\n' "$enabled" >&2
          exit 1
        fi
        printf 'Acer 80%% battery charge limit verified: health_mode=1\n'
      '';
    };
  };

  systemd.services.atk-info = {
    description = "Load ATK/Compx wireless mouse battery HID driver (2.4GHz / wired via UPower)";
    wantedBy = [ "multi-user.target" ];
    after = [ "systemd-modules-load.service" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      ExecStart = pkgs.writeShellScript "load-atk-info" ''
        set -eu
        if [ -d "/run/current-system/kernel-modules/lib/modules/$(uname -r)" ]; then
          ${pkgs.kmod}/bin/modprobe --dirname /run/current-system/kernel-modules atk_info poll_interval_ms=30000
        else
          ${pkgs.kmod}/bin/modprobe --dirname /run/booted-system/kernel-modules atk_info poll_interval_ms=30000
        fi
        # Rebind any already-attached 2.4GHz / wired 0x373b HID interfaces from hid-generic to atk-info.
        for dev in /sys/bus/hid/drivers/hid-generic/0003:0000373B:*; do
          [ -e "$dev" ] || continue
          name="$(basename "$dev")"
          printf '%s' "$name" > /sys/bus/hid/drivers/hid-generic/unbind 2>/dev/null || true
          printf '%s' "$name" > /sys/bus/hid/drivers/atk-info/bind 2>/dev/null || true
        done
      '';
    };
  };

  # CPU microcode updates and GPU/media runtimes.
  # Mesa + libva auto-select the active GPU driver (iHD on Intel, radeonsi on AMD, etc.).
  hardware.cpu.intel.updateMicrocode = lib.mkDefault config.hardware.enableRedistributableFirmware;
  hardware.cpu.amd.updateMicrocode = lib.mkDefault config.hardware.enableRedistributableFirmware;
  hardware.graphics.extraPackages = with pkgs; [
    intel-media-driver
    vpl-gpu-rt
    intel-compute-runtime
  ];
  services.thermald.enable = true;
  systemd.services.thermald.unitConfig.ConditionCPUVendor = "GenuineIntel";

  # Fix for PixArt PIXA3848 I2C Touchpad boot race condition (only runs on machines
  # that physically expose the PIXA3848 ACPI device).
  systemd.services.pixart-touchpad-fix = {
    description = "Fix PixArt PIXA3848 I2C Touchpad Initialization";
    wantedBy = [ "multi-user.target" ];
    after = [ "multi-user.target" ];
    unitConfig.ConditionPathExists = "/sys/bus/acpi/devices/PIXA3848:00";
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = false;
      ExecStart = pkgs.writeShellScript "pixart-touchpad-fix" ''
        if [ -e /sys/bus/acpi/devices/PIXA3848:00 ] && ! grep -q "PIXA3848.*Touchpad" /proc/bus/input/devices; then
          echo "PIXA3848 touchpad not detected in input devices. Reloading i2c_hid_acpi..."
          ${pkgs.kmod}/bin/modprobe -r i2c_hid_acpi || true
          sleep 0.5
          ${pkgs.kmod}/bin/modprobe i2c_hid_acpi
        else
          echo "PIXA3848 touchpad is already initialized."
        fi
      '';
    };
  };

  # Ensure the touchpad is re-checked upon resuming from sleep/suspend on hardware with PIXA3848
  powerManagement.resumeCommands = ''
    if [ -e /sys/bus/acpi/devices/PIXA3848:00 ] && ! grep -q "PIXA3848.*Touchpad" /proc/bus/input/devices; then
      ${pkgs.kmod}/bin/modprobe -r i2c_hid_acpi || true
      sleep 0.5
      ${pkgs.kmod}/bin/modprobe i2c_hid_acpi
    fi
  '';
}
