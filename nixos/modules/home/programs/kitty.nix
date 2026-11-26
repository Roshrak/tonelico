{ ... }:
{
  homeManager.kitty =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      portable =
        path: lib.replaceStrings [ "/home/aesc" ] [ config.home.homeDirectory ] (builtins.readFile path);

      kittyWrapper = pkgs.writeScript "kitty-session-wrapper" ''
        #!${pkgs.bash}/bin/bash
        set -u

        home_dir="''${HOME:-${config.home.homeDirectory}}"

        match_desktop() {
          case "''${1:-}" in
            *sway*|*Sway*|*SWAY*) printf '%s\n' sway ;;
            *niri*|*Niri*|*NIRI*) printf '%s\n' niri ;;
            *umbriel*|*Umbriel*|*UMBRIEL*) printf '%s\n' umbriel ;;
            *mango*|*Mango*|*MANGO*) printf '%s\n' mango ;;
            *hyprland*|*Hyprland*|*HYPRLAND*) printf '%s\n' hyprland ;;
            *kde*|*KDE*|*plasma*|*Plasma*|*PLASMA*) printf '%s\n' kde ;;
          esac
        }

        resolve_profile() {
          local tp="$1" xcd="$2" xsd="$3" ds="$4"
          local swaysock="$5" nirisock="$6" umbrielsock="$7" hyprsig="$8" mangosig="$9"
          local kdefull="''${10}" kdever="''${11}" runtime_dir="''${12}"
          local p=""

          case "''${tp,,}" in
            sway|niri|umbriel|mango|hyprland|kde)
              printf '%s\n' "''${tp,,}"
              return 0
              ;;
          esac

          for desktop_val in "$xcd" "$xsd" "$ds"; do
            p="$(match_desktop "$desktop_val")"
            if [ -n "$p" ]; then
              printf '%s\n' "$p"
              return 0
            fi
          done

          if [ -n "$swaysock" ] && [ -S "$swaysock" ]; then
            printf '%s\n' sway
            return 0
          fi
          if [ -n "$nirisock" ] && [ -S "$nirisock" ]; then
            printf '%s\n' niri
            return 0
          fi
          if [ -n "$umbrielsock" ] && [ -S "$umbrielsock" ]; then
            printf '%s\n' umbriel
            return 0
          fi
          if [ -n "$hyprsig" ] && [ -n "$runtime_dir" ] && [ -S "$runtime_dir/hypr/$hyprsig/.socket.sock" ]; then
            printf '%s\n' hyprland
            return 0
          fi
          if [ -n "$mangosig" ]; then
            printf '%s\n' mango
            return 0
          fi
          if [ -n "$kdefull" ] || [ -n "$kdever" ]; then
            printf '%s\n' kde
            return 0
          fi

          return 1
        }

        if [ -z "''${KITTY_CONFIG_DIRECTORY:-}" ]; then
          profile="$(resolve_profile \
            "''${THEME_PROFILE:-}" \
            "''${XDG_CURRENT_DESKTOP:-}" \
            "''${XDG_SESSION_DESKTOP:-}" \
            "''${DESKTOP_SESSION:-}" \
            "''${SWAYSOCK:-}" \
            "''${NIRI_SOCKET:-}" \
            "''${UMBRIEL_SOCKET:-}" \
            "''${HYPRLAND_INSTANCE_SIGNATURE:-}" \
            "''${MANGO_INSTANCE_SIGNATURE:-}" \
            "''${KDE_FULL_SESSION:-}" \
            "''${KDE_SESSION_VERSION:-}" \
            "''${XDG_RUNTIME_DIR:-}" \
            || true)"

          if [ -z "$profile" ] && { [ -n "''${XDG_RUNTIME_DIR:-}" ] || [ -n "''${DBUS_SESSION_BUS_ADDRESS:-}" ]; }; then
            systemctl_bin=""
            if [ -x /run/current-system/sw/bin/systemctl ]; then
              systemctl_bin=/run/current-system/sw/bin/systemctl
            elif command -v systemctl >/dev/null 2>&1; then
              systemctl_bin="$(command -v systemctl)"
            fi
            if [ -n "$systemctl_bin" ]; then
              s_tp="" s_xcd="" s_xsd="" s_ds=""
              s_sway="" s_niri="" s_umbriel="" s_hypr="" s_mango=""
              s_kdefull="" s_kdever=""
              while IFS= read -r line; do
                case "$line" in
                  THEME_PROFILE=*) s_tp="''${line#*=}" ;;
                  XDG_CURRENT_DESKTOP=*) s_xcd="''${line#*=}" ;;
                  XDG_SESSION_DESKTOP=*) s_xsd="''${line#*=}" ;;
                  DESKTOP_SESSION=*) s_ds="''${line#*=}" ;;
                  SWAYSOCK=*) s_sway="''${line#*=}" ;;
                  NIRI_SOCKET=*) s_niri="''${line#*=}" ;;
                  UMBRIEL_SOCKET=*) s_umbriel="''${line#*=}" ;;
                  HYPRLAND_INSTANCE_SIGNATURE=*) s_hypr="''${line#*=}" ;;
                  MANGO_INSTANCE_SIGNATURE=*) s_mango="''${line#*=}" ;;
                  KDE_FULL_SESSION=*) s_kdefull="''${line#*=}" ;;
                  KDE_SESSION_VERSION=*) s_kdever="''${line#*=}" ;;
                esac
              done < <("$systemctl_bin" --user show-environment 2>/dev/null || true)

              profile="$(resolve_profile \
                "$s_tp" "$s_xcd" "$s_xsd" "$s_ds" \
                "$s_sway" "$s_niri" "$s_umbriel" "$s_hypr" "$s_mango" \
                "$s_kdefull" "$s_kdever" "''${XDG_RUNTIME_DIR:-}" \
                || true)"
            fi
          fi

          if [ -n "$profile" ] && [ -f "$home_dir/.config/kitty/profiles/$profile/kitty.conf" ]; then
            export KITTY_CONFIG_DIRECTORY="$home_dir/.config/kitty/profiles/$profile"
          else
            unset KITTY_CONFIG_DIRECTORY
          fi
        fi

        exec -a "$0" "${pkgs.kitty}/bin/kitty" "$@"
      '';

      kittyWrapped = pkgs.symlinkJoin {
        name = "kitty-profile-wrapped-${pkgs.kitty.version}";
        paths = [ pkgs.kitty ];
        postBuild = ''
          rm -f "$out/bin/kitty"
          install -m 0755 ${kittyWrapper} "$out/bin/kitty"
        '';
        meta = pkgs.kitty.meta;
        passthru = pkgs.kitty.passthru;
      };
    in
    {
      programs.kitty = {
        enable = true;
        package = kittyWrapped;
        shellIntegration.enableBashIntegration = false;
        shellIntegration.mode = null; # Preserve Kitty's existing automatic integration.
        extraConfig = portable ../../../home/files/config/kitty/kitty.conf;
      };
      xdg.configFile."kitty/common.conf".text = portable ../../../home/files/config/kitty/common.conf;
      xdg.configFile."kitty/tonelico-comic-mono.conf".source =
        ../../../home/files/config/kitty/tonelico-comic-mono.conf;
    }
  ;
}
