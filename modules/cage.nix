{
  pkgs,
  self,
  ...
}: let
in {
  environment.systemPackages = [pkgs.foot];
  fonts = {
    enableDefaultPackages = false;
    packages = with pkgs; [
      roboto-mono
    ];

    fontconfig = {
      defaultFonts = {
        monospace = ["Roboto Mono"];
      };
    };
  };
  # selfprivacy-nixos-config uses old NixOS release, we need to update this to hardware.graphics once selfprivacy-nixos-config will update nixpkgs revision.
  hardware.opengl.enable = true;
  services.cage = {
    enable = true;
    user = "installer";
    program = "${pkgs.foot}/bin/foot -H ${self.packages.${pkgs.system}.installer-status}/bin/app.py";
  };
  boot.kernelParams = [
    "quiet"
    "splash"
  ];
}
