{ ... }:
{
  homeManager.shell =
    { lib, config, ... }:
    {
      programs.bash = {
        enable = true;
        package = null; # NixOS supplies the account's shell.
        shellAliases = {
          agy = "agy --dangerously-skip-permissions";
          opencode = "opencode --auto";
          # Claude Code never saves folder trust for $HOME; start it in ~/vivian instead.
          cv = "cd ~/vivian && claude";
          ls = "eza --icons";
          cat = "bat --paging=never";
        };
        initExtra = ''
          export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
          export NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt
          export BUN_OPTIONS="--use-system-ca"

          # Window title: running command name while busy, "Morgan" at the prompt.
          __morgan_idle() { printf '\033]0;Morgan\007'; }
          __morgan_preexec() {
            [ -n "''${COMP_LINE:-}" ] && return
            case "$BASH_COMMAND" in
              __morgan_*|starship_*|__zoxide_*|PROMPT_COMMAND*) return ;;
            esac
            printf '\033]0;%s\007' "''${BASH_COMMAND%% *}"
          }
          trap '__morgan_preexec' DEBUG
          PROMPT_COMMAND="''${PROMPT_COMMAND:+$PROMPT_COMMAND; }__morgan_idle"

          # Do not export KITTY_CONFIG_DIRECTORY from shell init: login-shell
          # reentry in niri-session/start-umbriel would import it into the shared
          # systemd/D-Bus env. The kitty wrapper resolves the live session profile.
        '';
      };

      programs.starship = {
        enable = true;
        enableBashIntegration = true;
      };
      xdg.configFile."starship.toml".source = ../../../home/files/config/starship/starship.toml;

      programs.zoxide = {
        enable = true;
        enableBashIntegration = true;
      };

      programs.bat.enable = true;

      programs.eza = {
        enable = true;
        enableBashIntegration = true;
        icons = "auto";
      };

      programs.yazi = {
        enable = true;
        enableBashIntegration = true;
        shellWrapperName = "y";
      };
    }
  ;
}
