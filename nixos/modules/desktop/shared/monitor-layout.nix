{ ... }:
{
  nixos.monitor-layout =
    { pkgs, ... }:

    let
      mkKanshiConfig =
        desktop:
        pkgs.writeText "tonelico-kanshi-${desktop}.conf" ''
          # Keep the internal laptop panel to the right and place the external panel
          # to its left. The extended dual-output profile precedes laptop-only and
          # external-only so Kanshi picks extended automatically when both heads are
          # connected, while Super+P can switch profiles cleanly via kanshictl.
          profile extended {
            output HDMI-A-1 enable mode 1920x1080 position 0,60 scale 1
            output eDP-1 enable position 1920,0 scale 1
            exec /run/current-system/sw/bin/desktop-main-pointer ${desktop}
          }

          profile laptop-only {
            output HDMI-A-1 disable
            output eDP-1 enable position 0,0 scale 1
            exec /run/current-system/sw/bin/desktop-main-pointer ${desktop}
          }

          profile external-only {
            output HDMI-A-1 enable mode 1920x1080 position 0,0 scale 1
            output eDP-1 disable
          }

          profile single-laptop {
            output eDP-1 enable position 0,0 scale 1
            exec /run/current-system/sw/bin/desktop-main-pointer ${desktop}
          }
        '';
      displayModeMenu = pkgs.writeShellApplication {
        name = "display-mode-menu";
        runtimeInputs = [
          pkgs.coreutils
          pkgs.fuzzel
          pkgs.kanshi
          pkgs.wl-mirror
          pkgs.wlr-randr
          pkgs.libnotify
          pkgs.procps
          pkgs.jq
          pkgs.gawk
          pkgs.gnugrep
        ];
        text = ''
          set -euo pipefail

          # Toggle off if popup is already open
          if pkill -x fuzzel 2>/dev/null; then
            exit 0
          fi

          INTERNAL="eDP-1"

          # Detect active compositor via live IPC probes so stale session variables
          # never route output commands to the wrong backend.
          COMP="wlr"
          if [ -n "''${HYPRLAND_INSTANCE_SIGNATURE:-}" ] && command -v hyprctl >/dev/null 2>&1 && hyprctl monitors all -j >/dev/null 2>&1; then
            COMP="hyprland"
          elif { [ -n "''${UMBRIEL_SOCKET:-}" ] || [ "''${THEME_PROFILE:-}" = "umbriel" ] || [ "''${XDG_CURRENT_DESKTOP:-}" = "umbriel" ]; } \
            && command -v umbriel >/dev/null 2>&1 && umbriel outputs >/dev/null 2>&1; then
            COMP="umbriel"
          elif [ -n "''${NIRI_SOCKET:-}" ] && command -v niri >/dev/null 2>&1 && niri msg -j outputs >/dev/null 2>&1; then
            COMP="niri"
          elif [ -n "''${SWAYSOCK:-}" ] && command -v swaymsg >/dev/null 2>&1 && swaymsg -t get_outputs >/dev/null 2>&1; then
            COMP="sway"
          elif { [ -n "''${MANGO_INSTANCE_SIGNATURE:-}" ] || [ "''${THEME_PROFILE:-}" = "mango" ] || [ "''${XDG_CURRENT_DESKTOP:-}" = "mango" ]; } \
            && wlr-randr >/dev/null 2>&1; then
            COMP="mango"
          elif [ "''${XDG_CURRENT_DESKTOP:-}" = "KDE" ] && command -v kscreen-doctor >/dev/null 2>&1; then
            COMP="plasma"
          fi

          detect_external() {
            case "$COMP" in
              hyprland)
                hyprctl monitors all -j 2>/dev/null | jq -r --arg int "$INTERNAL" '.[] | select(.name != $int) | .name' | head -n1
                ;;
              umbriel)
                umbriel outputs 2>/dev/null | awk -v intp="$INTERNAL" '/^[^ ]/ && $1 != intp {print $1; exit}'
                ;;
              niri)
                niri msg -j outputs 2>/dev/null | jq -r --arg int "$INTERNAL" 'keys[] | select(. != $int)' | head -n1
                ;;
              sway)
                swaymsg -t get_outputs 2>/dev/null | jq -r --arg int "$INTERNAL" '.[] | select(.name != $int) | .name' | head -n1
                ;;
              plasma)
                kscreen-doctor -j 2>/dev/null | jq -r --arg int "$INTERNAL" '.outputs[] | select(.name != $int) | .name' | head -n1
                ;;
              *)
                wlr-randr --json 2>/dev/null | jq -r --arg int "$INTERNAL" '.[] | select(.name != $int) | .name' | head -n1 \
                  || wlr-randr 2>/dev/null | awk -v intp="$INTERNAL" '/^[^ ]/ && $1 != intp {print $1; exit}'
                ;;
            esac
          }

          internal_is_enabled() {
            case "$COMP" in
              hyprland)
                hyprctl monitors -j 2>/dev/null | jq -e --arg int "$INTERNAL" '.[] | select(.name == $int and ((.disabled // false) == false))' >/dev/null 2>&1
                ;;
              umbriel)
                umbriel outputs 2>/dev/null | awk -v intp="$INTERNAL" '/^[^ ]/{cur=($1==intp)} cur && $1=="Enabled:"{found=($2=="yes"); exit} END{exit (found ? 0 : 1)}'
                ;;
              niri)
                niri msg -j outputs 2>/dev/null | jq -e --arg int "$INTERNAL" '.[$int] != null and .[$int].current_mode != null' >/dev/null 2>&1
                ;;
              sway)
                swaymsg -t get_outputs 2>/dev/null | jq -e --arg int "$INTERNAL" '.[] | select(.name == $int and .active == true)' >/dev/null 2>&1
                ;;
              plasma)
                kscreen-doctor -j 2>/dev/null | jq -e --arg int "$INTERNAL" '.outputs[] | select(.name == $int and .enabled == true)' >/dev/null 2>&1
                ;;
              *)
                wlr-randr --json 2>/dev/null | jq -e --arg int "$INTERNAL" '.[] | select(.name == $int and .enabled == true)' >/dev/null 2>&1
                ;;
            esac
          }

          EXT="$(detect_external || true)"

          # Pin the popup to eDP-1 whenever the laptop panel is enabled so Super+P
          # never appears on an off/unplugged HDMI connector kept alive by kernel params.
          FUZZEL_OUT_ARGS=()
          if internal_is_enabled; then
            FUZZEL_OUT_ARGS=(--output "$INTERNAL")
          elif [ -n "$EXT" ]; then
            FUZZEL_OUT_ARGS=(--output "$EXT")
          fi

          # Detect active WM profile for live Noctalia/WM theme colors
          PROFILE="''${THEME_PROFILE:-}"
          if [ -z "$PROFILE" ]; then
            case "$COMP" in
              hyprland|umbriel|niri|sway|mango) PROFILE="$COMP" ;;
              *)
                case "''${XDG_CURRENT_DESKTOP:-}" in
                  *niri*|*Niri*) PROFILE="niri" ;;
                  *umbriel*|*Umbriel*) PROFILE="umbriel" ;;
                  *sway*|*Sway*) PROFILE="sway" ;;
                  *mango*|*Mango*) PROFILE="mango" ;;
                  *hyprland*|*Hyprland*) PROFILE="hyprland" ;;
                  *) PROFILE="niri" ;;
                esac
                ;;
            esac
          fi

          THEME_FILE="$HOME/.config/kitty/profiles/$PROFILE/theme.conf"
          [ -f "$THEME_FILE" ] || THEME_FILE="$HOME/.config/kitty/theme-active.conf"

          read_hex() {
            local key="$1" fallback="$2" val=""
            if [ -f "$THEME_FILE" ]; then
              val="$(awk -v k="$key" '$1 == k { gsub(/^#/, "", $2); print $2; exit }' "$THEME_FILE" 2>/dev/null || true)"
            fi
            if [[ "$val" =~ ^[0-9a-fA-F]{6}$ ]]; then
              printf '%s' "$val"
            else
              printf '%s' "$fallback"
            fi
          }

          BG="$(read_hex background 1e1e1e)"
          FG="$(read_hex foreground f0f0f0)"
          ACCENT="$(read_hex active_border_color 4c7899)"
          SEL_BG="$(read_hex active_tab_background "$ACCENT")"
          SEL_FG="$(read_hex active_tab_foreground "$BG")"

          CHOICE="$(
            printf '%s\n' \
              "Extended (External left + Laptop right)" \
              "Duplicate / Mirror (Laptop -> External)" \
              "External Only" \
              "Laptop Only (eDP-1)" \
            | fuzzel --dmenu \
                "''${FUZZEL_OUT_ARGS[@]}" \
                --layer=overlay \
                --keyboard-focus=exclusive \
                --prompt "Display > " \
                --lines 4 \
                --width 42 \
                --font "Comic Mono:size=12" \
                --horizontal-pad 20 \
                --vertical-pad 14 \
                --inner-pad 8 \
                --border-width 1 \
                --border-radius 0 \
                --background-color "''${BG}f2" \
                --text-color "''${FG}ff" \
                --prompt-color "''${ACCENT}ff" \
                --input-color "''${FG}ff" \
                --match-color "''${ACCENT}ff" \
                --selection-color "''${SEL_BG}ff" \
                --selection-text-color "''${SEL_FG}ff" \
                --selection-match-color "''${SEL_FG}ff" \
                --border-color "''${ACCENT}ff"
          )" || exit 0

          [ -n "$CHOICE" ] || exit 0

          # Stop any existing software mirror before switching
          pkill -x wl-mirror 2>/dev/null || true

          if [ "$CHOICE" != "Laptop Only (eDP-1)" ] && [ -z "$EXT" ]; then
            notify-send -a "Display Mode" "Display Mode" "No external monitor detected."
            exit 0
          fi

          case "$CHOICE" in
            "Extended (External left + Laptop right)")
              case "$COMP" in
                hyprland)
                  hyprctl eval "
                  hl.monitor({ output = \"$EXT\", mode = \"1920x1080@60\", position = \"0x60\", scale = 1, transform = 0, disabled = false })
                  hl.monitor({ output = \"$INTERNAL\", mode = \"preferred\", position = \"1920x0\", scale = 1, transform = 0, disabled = false })
                  " >/dev/null
                  for ws in 1 2 3 4 5 6 7 8 9; do
                    hyprctl dispatch moveworkspacetomonitor "$ws" "$INTERNAL" >/dev/null 2>&1 || true
                  done
                  hyprctl dispatch moveworkspacetomonitor 10 "$EXT" >/dev/null 2>&1 || true
                  /run/current-system/sw/bin/desktop-main-pointer hyprland >/dev/null 2>&1 || true
                  ;;
                umbriel)
                  umbriel config set "output.$EXT.mode" '"1920x1080@60.000"' >/dev/null 2>&1 || true
                  umbriel config set "output.$EXT.scale" "1.0" >/dev/null 2>&1 || true
                  umbriel config set "output.$EXT.position" "[0, 60]"
                  umbriel config set "output.$INTERNAL.scale" "1.0" >/dev/null 2>&1 || true
                  umbriel config set "output.$INTERNAL.position" "[1920, 0]"
                  umbriel msg output-enable "$INTERNAL" >/dev/null 2>&1 || true
                  umbriel msg output-enable "$EXT" >/dev/null 2>&1 || true
                  /run/current-system/sw/bin/desktop-main-pointer umbriel >/dev/null 2>&1 || true
                  ;;
                niri)
                  kanshictl switch extended >/dev/null 2>&1 || true
                  niri msg output "$EXT" on
                  niri msg output "$INTERNAL" on
                  niri msg output "$EXT" mode "1920x1080@60.000" >/dev/null 2>&1 \
                    || niri msg output "$EXT" custom-mode "1920x1080@60" >/dev/null 2>&1 || true
                  niri msg output "$EXT" scale 1 >/dev/null 2>&1 || true
                  niri msg output "$INTERNAL" scale 1 >/dev/null 2>&1 || true
                  niri msg output "$EXT" position set 0 60
                  niri msg output "$INTERNAL" position set 1920 0
                  /run/current-system/sw/bin/desktop-main-pointer niri >/dev/null 2>&1 || true
                  ;;
                sway)
                  kanshictl switch extended >/dev/null 2>&1 || true
                  swaymsg "output $EXT enable mode 1920x1080 pos 0 60 scale 1; output $INTERNAL enable mode 1920x1200 pos 1920 0 scale 1" >/dev/null 2>&1 \
                    || swaymsg "output $EXT enable mode --custom 1920x1080@60Hz pos 0 60 scale 1; output $INTERNAL enable pos 1920 0 scale 1" >/dev/null
                  /run/current-system/sw/bin/desktop-main-pointer sway >/dev/null 2>&1 || true
                  ;;
                plasma)
                  kscreen-doctor "output.$EXT.enable" "output.$EXT.mode.1920x1080@60" "output.$EXT.position.0,60" "output.$EXT.scale.1" \
                    "output.$INTERNAL.enable" "output.$INTERNAL.position.1920,0" "output.$INTERNAL.scale.1" "output.$INTERNAL.primary" >/dev/null 2>&1 || true
                  ;;
                *)
                  kanshictl switch extended >/dev/null 2>&1 || true
                  wlr-randr --output "$EXT" --on --mode 1920x1080 --pos 0,60 --scale 1 --output "$INTERNAL" --on --pos 1920,0 --scale 1 \
                    || wlr-randr --output "$EXT" --on --custom-mode 1920x1080@60Hz --pos 0,60 --scale 1 --output "$INTERNAL" --on --pos 1920,0 --scale 1
                  if [ "$COMP" = "mango" ]; then
                    /run/current-system/sw/bin/desktop-main-pointer mango >/dev/null 2>&1 || true
                  fi
                  ;;
              esac
              notify-send -a "Display Mode" "Display Mode" "Extended ($EXT + $INTERNAL)"
              ;;

            "Duplicate / Mirror (Laptop -> External)")
              case "$COMP" in
                hyprland)
                  hyprctl eval "
                  hl.monitor({ output = \"$INTERNAL\", mode = \"preferred\", position = \"0x0\", scale = 1, transform = 0, disabled = false })
                  hl.monitor({ output = \"$EXT\", mode = \"1920x1080@60\", position = \"auto\", scale = 1, transform = 0, mirror = \"$INTERNAL\", disabled = false })
                  " >/dev/null
                  ;;
                umbriel)
                  umbriel config set "output.$EXT.mode" '"1920x1080@60.000"' >/dev/null 2>&1 || true
                  umbriel config set "output.$EXT.position" "[0, 60]"
                  umbriel config set "output.$INTERNAL.position" "[1920, 0]"
                  umbriel msg output-enable "$INTERNAL" >/dev/null 2>&1 || true
                  umbriel msg output-enable "$EXT" >/dev/null 2>&1 || true
                  nohup wl-mirror --backend extcopy --fullscreen-output "$EXT" "$INTERNAL" >/dev/null 2>&1 &
                  ;;
                niri)
                  kanshictl switch extended >/dev/null 2>&1 || true
                  niri msg output "$INTERNAL" on
                  niri msg output "$EXT" on
                  niri msg output "$EXT" mode "1920x1080@60.000" >/dev/null 2>&1 \
                    || niri msg output "$EXT" custom-mode "1920x1080@60" >/dev/null 2>&1 || true
                  niri msg output "$EXT" position set 0 60
                  niri msg output "$INTERNAL" position set 1920 0
                  nohup wl-mirror --fullscreen-output "$EXT" "$INTERNAL" >/dev/null 2>&1 &
                  ;;
                sway)
                  kanshictl switch extended >/dev/null 2>&1 || true
                  swaymsg "output $EXT enable mode 1920x1080 pos 0 60 scale 1; output $INTERNAL enable mode 1920x1200 pos 1920 0 scale 1" >/dev/null 2>&1 \
                    || swaymsg "output $EXT enable mode --custom 1920x1080@60Hz pos 0 60 scale 1; output $INTERNAL enable pos 1920 0 scale 1" >/dev/null
                  nohup wl-mirror --fullscreen-output "$EXT" "$INTERNAL" >/dev/null 2>&1 &
                  ;;
                plasma)
                  kscreen-doctor "output.$INTERNAL.enable" "output.$INTERNAL.position.0,0" "output.$INTERNAL.scale.1" \
                    "output.$EXT.enable" "output.$EXT.mode.1920x1080@60" "output.$EXT.position.0,0" "output.$EXT.scale.1" >/dev/null 2>&1 || true
                  ;;
                *)
                  kanshictl switch extended >/dev/null 2>&1 || true
                  wlr-randr --output "$EXT" --on --mode 1920x1080 --pos 0,60 --scale 1 --output "$INTERNAL" --on --pos 1920,0 --scale 1 \
                    || wlr-randr --output "$EXT" --on --custom-mode 1920x1080@60Hz --pos 0,60 --scale 1 --output "$INTERNAL" --on --pos 1920,0 --scale 1
                  nohup wl-mirror --fullscreen-output "$EXT" "$INTERNAL" >/dev/null 2>&1 &
                  ;;
              esac
              notify-send -a "Display Mode" "Display Mode" "Duplicate / Mirror ($INTERNAL -> $EXT)"
              ;;

            "External Only")
              case "$COMP" in
                hyprland)
                  hyprctl eval "
                  hl.monitor({ output = \"$EXT\", mode = \"1920x1080@60\", position = \"0x0\", scale = 1, transform = 0, disabled = false })
                  hl.monitor({ output = \"$INTERNAL\", disabled = true })
                  " >/dev/null
                  ;;
                umbriel)
                  umbriel config set "output.$EXT.mode" '"1920x1080@60.000"' >/dev/null 2>&1 || true
                  umbriel msg output-enable "$EXT" >/dev/null 2>&1 || true
                  umbriel config set "output.$EXT.position" "[0, 0]"
                  umbriel msg output-disable "$INTERNAL"
                  ;;
                niri)
                  kanshictl switch external-only >/dev/null 2>&1 || true
                  niri msg output "$EXT" on
                  niri msg output "$EXT" mode "1920x1080@60.000" >/dev/null 2>&1 \
                    || niri msg output "$EXT" custom-mode "1920x1080@60" >/dev/null 2>&1 || true
                  niri msg output "$EXT" position set 0 0
                  niri msg output "$INTERNAL" off
                  ;;
                sway)
                  kanshictl switch external-only >/dev/null 2>&1 || true
                  swaymsg "output $EXT enable mode 1920x1080 pos 0 0 scale 1; output $INTERNAL disable" >/dev/null 2>&1 \
                    || swaymsg "output $EXT enable mode --custom 1920x1080@60Hz pos 0 0 scale 1; output $INTERNAL disable" >/dev/null
                  ;;
                plasma)
                  kscreen-doctor "output.$EXT.enable" "output.$EXT.mode.1920x1080@60" "output.$EXT.position.0,0" "output.$EXT.primary" \
                    "output.$INTERNAL.disable" >/dev/null 2>&1 || true
                  ;;
                *)
                  kanshictl switch external-only >/dev/null 2>&1 || true
                  wlr-randr --output "$EXT" --on --mode 1920x1080 --pos 0,0 --scale 1 --output "$INTERNAL" --off \
                    || wlr-randr --output "$EXT" --on --custom-mode 1920x1080@60Hz --pos 0,0 --scale 1 --output "$INTERNAL" --off
                  ;;
              esac
              notify-send -a "Display Mode" "Display Mode" "External Only ($EXT)"
              ;;

            "Laptop Only (eDP-1)")
              case "$COMP" in
                hyprland)
                  if [ -n "$EXT" ]; then
                    hyprctl eval "
                    hl.monitor({ output = \"$INTERNAL\", mode = \"preferred\", position = \"0x0\", scale = 1, transform = 0, disabled = false })
                    hl.monitor({ output = \"$EXT\", disabled = true })
                    " >/dev/null
                  else
                    hyprctl eval "
                    hl.monitor({ output = \"$INTERNAL\", mode = \"preferred\", position = \"0x0\", scale = 1, transform = 0, disabled = false })
                    " >/dev/null
                  fi
                  for ws in 1 2 3 4 5 6 7 8 9; do
                    hyprctl dispatch moveworkspacetomonitor "$ws" "$INTERNAL" >/dev/null 2>&1 || true
                  done
                  /run/current-system/sw/bin/desktop-main-pointer hyprland >/dev/null 2>&1 || true
                  ;;
                umbriel)
                  umbriel msg output-enable "$INTERNAL" >/dev/null 2>&1 || true
                  umbriel config set "output.$INTERNAL.position" "[0, 0]"
                  if [ -n "$EXT" ]; then
                    umbriel msg output-disable "$EXT" >/dev/null 2>&1 || true
                  fi
                  ;;
                niri)
                  kanshictl switch laptop-only >/dev/null 2>&1 || true
                  niri msg output "$INTERNAL" on
                  niri msg output "$INTERNAL" position set 0 0
                  if [ -n "$EXT" ]; then
                    niri msg output "$EXT" off >/dev/null 2>&1 || true
                  fi
                  /run/current-system/sw/bin/desktop-main-pointer niri >/dev/null 2>&1 || true
                  ;;
                sway)
                  kanshictl switch laptop-only >/dev/null 2>&1 || true
                  if [ -n "$EXT" ]; then
                    swaymsg "output $INTERNAL enable pos 0 0 scale 1; output $EXT disable" >/dev/null
                  else
                    swaymsg "output $INTERNAL enable pos 0 0 scale 1" >/dev/null
                  fi
                  /run/current-system/sw/bin/desktop-main-pointer sway >/dev/null 2>&1 || true
                  ;;
                plasma)
                  if [ -n "$EXT" ]; then
                    kscreen-doctor "output.$INTERNAL.enable" "output.$INTERNAL.position.0,0" "output.$INTERNAL.primary" "output.$EXT.disable" >/dev/null 2>&1 || true
                  else
                    kscreen-doctor "output.$INTERNAL.enable" "output.$INTERNAL.position.0,0" "output.$INTERNAL.primary" >/dev/null 2>&1 || true
                  fi
                  ;;
                *)
                  kanshictl switch laptop-only >/dev/null 2>&1 || true
                  if [ -n "$EXT" ]; then
                    wlr-randr --output "$INTERNAL" --on --pos 0,0 --scale 1 --output "$EXT" --off
                  else
                    wlr-randr --output "$INTERNAL" --on --pos 0,0 --scale 1
                  fi
                  if [ "$COMP" = "mango" ]; then
                    /run/current-system/sw/bin/desktop-main-pointer mango >/dev/null 2>&1 || true
                  fi
                  ;;
              esac
              notify-send -a "Display Mode" "Display Mode" "Laptop Only ($INTERNAL)"
              ;;
          esac
        '';
      };
    in
    {
      # Kanshi uses the Wayland output-management protocol and reacts only to
      # output changes; it does not poll.  Start it explicitly from each compatible
      # compositor with a session-specific config path.
      environment.systemPackages = [
        pkgs.kanshi
        pkgs.wl-mirror
        pkgs.fuzzel
        displayModeMenu
      ];

      environment.etc."kanshi/mango.conf".source = mkKanshiConfig "mango";
      environment.etc."kanshi/niri.conf".source = mkKanshiConfig "niri";
      environment.etc."kanshi/umbriel.conf".source = mkKanshiConfig "umbriel";
      environment.etc."kanshi/sway.conf".source = mkKanshiConfig "sway";
      # Hyprland owns its portrait-aware monitor layout natively in hyprland.lua
      # (single source of truth), so it does not use a kanshi profile.
    }
  ;
}
