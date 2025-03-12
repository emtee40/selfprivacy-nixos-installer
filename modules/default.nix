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

  boot.loader.timeout = lib.mkForce 2;

  nix = {
    package = pkgs.nixVersions.latest;
    nixPath = lib.mapAttrsToList (key: value: "${key}=${value.to.path}") config.nix.registry;

    settings = {
      # Don't fetch flake-registry.json from github every time when trying to use any nix v3 command.
      flake-registry = pkgs.writeText "flake-registry.json" (builtins.toJSON {
        flakes = [];
        version = 2;
      });
      experimental-features = ["nix-command" "flakes"];
      allowed-users = ["root" "sp-installer"];
      trusted-users = ["root" "sp-installer"];
    };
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
      {
        from = "host";
        host.port = 4433;
        guest.port = 443;
      }
    ];
  };

  system.stateVersion = "24.11";
}
