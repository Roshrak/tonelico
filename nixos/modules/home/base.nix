{ ... }:
{
  homeManager.home-base =
    { config, ... }:
    {
      # First Home Manager activation. This is a compatibility version, not a
      # release selector; preserve it when updating Home Manager later.
      home.stateVersion = "26.05";
      xdg.enable = true;
      home.sessionPath = [ "${config.home.homeDirectory}/.local/bin" ];
      home.sessionVariables = {
        BROWSER = "librewolf";
        TERMINAL = "kitty";
        XCURSOR_THEME = "Bibata-Modern-Ice";
        XCURSOR_SIZE = "24";
      };

      # Suppress broken XDG autostart tray entries (warp-taskbar is masked by
      # user choice; nm-applet fails headless before X11 DISPLAY exists while
      # Noctalia owns network UI across all Wayland sessions).
      xdg.configFile."autostart/com.cloudflare.WarpTaskbar.desktop" = {
        force = true;
        text = ''
          [Desktop Entry]
          Type=Application
          Name=Cloudflare Zero Trust
          Hidden=true
        '';
      };
      xdg.configFile."autostart/nm-applet.desktop" = {
        force = true;
        text = ''
          [Desktop Entry]
          Type=Application
          Name=NetworkManager Applet
          Hidden=true
        '';
      };

      # Activation must not restart the current desktop or working agents.
      # Existing enablement links are preserved; new logins use these definitions.
      systemd.user.startServices = false;
    };
}
