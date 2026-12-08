{ ... }:
{
  nixos.virtualization =
    { lib, pkgs, ... }:

    {
      virtualisation.libvirtd = {
        enable = true;
        onBoot = "ignore";

        qemu = {
          swtpm.enable = true;
          vhostUserPackages = with pkgs; [
            virtiofsd
          ];
        };
      };

      # Socket-activate libvirtd on demand via libvirtd.socket instead of
      # pulling the daemon into every boot when no VMs are running.
      systemd.services.libvirtd.wantedBy = lib.mkForce [ ];
      systemd.services.libvirt-guests.wantedBy = lib.mkForce [ ];

      programs.virt-manager.enable = true;
      virtualisation.spiceUSBRedirection.enable = true;

      users.users.aesc.extraGroups = [
        "libvirtd"
      ];

      environment.systemPackages = with pkgs; [
        dnsmasq
        swtpm
        virtiofsd
      ];
    }
  ;
}
