{ ... }:
{
  homeManager.utilities =
    { pkgs, ... }:
    {
      home.packages = with pkgs; [
        file-roller
        seahorse
        gnome-disk-utility
        gparted
        wev
        kdePackages.fcitx5-configtool
        nano
        btop
        ripgrep
        fd
        tree
        rclone
        zenity
        fzf
        tealdeer
        file
        ffmpeg
        poppler-utils
        gitleaks
      ];
    }
  ;
}
