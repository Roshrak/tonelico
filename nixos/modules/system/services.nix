{ ... }:
{
  nixos.services =
    { pkgs, ... }:
    {
      # File manager integration, removable drives, and encrypted Secret Service.
      services.gvfs.enable = true;
      # GVFS spawns wsdd by name; give this package the missing discovery helper.
      # Keep the full GNOME integration and existing wrapper arguments.
      services.gvfs.package = pkgs.gnome.gvfs;
      systemd.user.services.gvfs-daemon.path = [ pkgs.wsdd ];
      services.udisks2.enable = true;
      services.gnome.gnome-keyring.enable = true;
      # Pinned during the GNOME/XFCE/X11 removal (was implied by the GNOME module):
      # colord is used by Plasma/KWin color management, and glib-networking provides
      # TLS to GTK/GIO applications in the remaining sessions.
      services.colord.enable = true;
      services.gnome.glib-networking.enable = true;
      # NixOS lists every D-Bus package twice (its own dbus-1 dir and system-path).
      # dbus-broker logs "Ignoring duplicate name" for each one on every boot and
      # reload; the classic dbus-daemon resolves the same names without warnings.
      services.dbus.implementation = "dbus";
      services.accounts-daemon.enable = true;
      programs.dconf.enable = true;
      programs.gdk-pixbuf.modulePackages = [ pkgs.librsvg ];

      programs.nix-ld = {
        enable = true;
        libraries = with pkgs; [
          stdenv.cc.cc
          zlib
          zstd
          glib
          libglvnd
          libxkbcommon
          libx11
          libxi
          libxcb
          wayland
          level-zero
          onetbb
        ];
      };
      xdg.portal.enable = true;
      services.flatpak.enable = true;
    }
  ;
}
