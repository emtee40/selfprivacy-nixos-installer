{
  inputs,
  pkgs,
  modulesPath,
  config,
  lib,
  ...
}: {
  imports = [
    "${modulesPath}/installer/cd-dvd/iso-image.nix"
    ./cage.nix
    ./user.nix
    ./installer.nix
  ];

  boot.postBootCommands = lib.mkForce ''
    ${config.nix.package.out}/bin/nix-store --load-db < /nix/store/nix-path-registration
  '';

  boot.loader.timeout = lib.mkForce 2;

  system.nixos = {
    label = lib.mkForce "sp-installer-${inputs.self.rev or "dev"}";
  };

  isoImage = {
    isoBaseName = "sp-installer";
    volumeID = "sp-${pkgs.system}-${inputs.self.shortRev or "dev"}";
    makeEfiBootable = true;
    makeUsbBootable = true;
    makeBiosBootable = false; # syslinux introduces a lot of problems
    efiSplashImage = ../assets/background.png; # TODO: Fix. Doesn't work in GRUB some reason.
  };

  virtualisation.vmVariant = {
    virtualisation.forwardPorts = [
      { from = "host"; host.port = 4433; guest.port = 443; }
    ];
  };

  system.stateVersion = "24.11";
}
