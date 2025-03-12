{
  pkgs,
  self,
  inputs,
  lib,
  modulesPath,
  config,
  ...
}: let
  call-flake = inputs.selfprivacy-nixos-config.inputs.call-flake;

  getAllInputs' = inputs:
    lib.mapAttrsToList (
      name: flake:
        [flake.outPath]
        ++ (
          if flake ? inputs
          then (getAllInputs' flake.inputs)
          else []
        )
    )
    inputs;

  getAllInputs = flake: lib.flatten (getAllInputs' flake.inputs);

  mkTemplateSystem = import ../packages/make-selfprivacy-system {inherit inputs;};

  # exact copy of system generated in tests/installation.nix, anyway useful for cache.
  systemTestTemplate = mkTemplateSystem {
    deployment = {
      system.stateVersion = lib.mkForce lib.trivial.release;
      boot.loader.grub.enable = false;
      boot.loader.systemd-boot = {
        enable = true;
        memtest86.enable = true;
      };

      environment.etc."selfprivacy/nixos-config-source".enable = false;
      system.activationScripts.selfprivacy-nixos-config-source =
        lib.mkForce {text = "";};

      fileSystems."/boot" = {
        device = "/dev/disk/by-partlabel/disk-main-esp";
        fsType = "vfat";
      };
      fileSystems."/" = {
        device = "/dev/disk/by-partlabel/disk-main-root";
        fsType = "ext4";
      };

      networking.useDHCP = true;

      nixpkgs.hostPlatform = pkgs.system;
    };

    hardwareConfiguration = {modulesPath, ...}: {
      imports = [
        (modulesPath + "/profiles/qemu-guest.nix")
      ];

      boot.initrd.availableKernelModules = ["ata_piix" "uhci_hcd" "virtio_pci" "floppy" "sr_mod" "virtio_blk"];
      boot.initrd.kernelModules = [];
      boot.kernelModules = ["kvm-amd"];
      boot.extraModulePackages = [];
    };

    userdata.volumes = [
      {
        "device" = "/dev/disk/by-partlabel/disk-main-root";
        "fsType" = "ext4";
        "mountPoint" = "/volumes/system";
      }
    ];
  };

  systemTemplate = inputs.selfprivacy-nixos-template.nixosConfigurations.default.extendModules {
    modules = [
      # Replace with hardware.enableAllHardware when we will update NixOS
      "${modulesPath}/profiles/all-hardware.nix"
      {
        system.stateVersion = lib.mkForce lib.trivial.release;
        boot.loader.grub.enable = false;
        boot.loader.systemd-boot = {
          enable = true;
          memtest86.enable = true;
        };

        networking.useDHCP = true;
      }
    ];
  };

  dependencies =
    [
      systemTemplate.pkgs.stdenv.drvPath
      (systemTemplate.pkgs.closureInfo {rootPaths = [];}).drvPath

      # https://github.com/NixOS/nixpkgs/blob/f2fd33a198a58c4f3d53213f01432e4d88474956/nixos/modules/system/activation/top-level.nix#L342
      systemTemplate.pkgs.perlPackages.ConfigIniFiles
      systemTemplate.pkgs.perlPackages.FileSlurp

      systemTemplate.config.system.build.toplevel
      systemTestTemplate.config.system.build.toplevel

      (import ../packages/disko-closure {
        inherit lib pkgs;
        disko = inputs.disko;
      })

      inputs.selfprivacy-nixos-config
      inputs.selfprivacy-nixos-template
    ]
    ++ (getAllInputs (call-flake "${inputs.selfprivacy-nixos-template}/sp-modules"))
    ++ (getAllInputs (inputs.selfprivacy-nixos-config));

  installationClosure = pkgs.closureInfo {rootPaths = dependencies;};
in {
  system.build.systemTemplate = systemTestTemplate;

  networking.firewall.allowedTCPPorts = [443];

  # Helpful for debugging, let's leave it just in case :)
  nix.registry.nixpkgs.to.type = "path";
  nix.registry.nixpkgs.to.path = inputs.nixpkgs;

  environment.systemPackages = with pkgs; [
    git
  ];

  boot.postBootCommands = lib.mkForce ''
    ${config.nix.package.out}/bin/nix-store --load-db < ${installationClosure}/registration
  '';

  systemd.services.sp-installer-ca = {
    enable = true;
    unitConfig = {
      Type = "oneshot";
    };
    path = [pkgs.mkcert];
    environment.CAROOT = "/run/sp-ca";
    environment.TRUST_STORES = " "; # dont install certs
    script = ''
      mkdir $CAROOT
      mkcert -install
    '';
    wantedBy = ["multi-user.target"];
  };

  systemd.services.sp-installer = {
    enable = true;
    description = "SelfPrivacy Installer daemon";
    path = [
      pkgs.bash
      pkgs.git
      pkgs.mkcert
      pkgs.mkpasswd
      pkgs.openssl
      pkgs.util-linux
      config.nix.package
      config.system.build.nixos-install
      config.system.build.nixos-generate-config
      inputs.disko.packages.${pkgs.system}.disko
    ];
    environment = {
      CAROOT = "/run/sp-ca";
      SELFPRIVACY_SYSTEM = pkgs.system;
      SELFPRIVACY_NIXOS_RELEASE = lib.trivial.release;
      SELFPRIVACY_CLOSURE_PATHS = "${installationClosure}/store-paths";
    };
    unitConfig = {
      Type = "simple";
    };
    serviceConfig = {
      ExecStart = "${self.packages.${pkgs.system}.installer}/bin/app.py";
    };
    before = ["sp-installer-ca.service"];
    wantedBy = ["multi-user.target"];
  };
  systemd.sockets.sp-installer = {
    listenStreams = [
      "/run/sp-installer.sock"
    ];
    socketConfig.SocketMode = "0666";
    wantedBy = ["sockets.target"];
  };

  environment.etc = {
    "sp-installer/nixos-template".source = inputs.selfprivacy-nixos-template;
    "sp-installer/apply-disko.nix".source = pkgs.writeText "apply-disko" ''
      {
        disko.devices = builtins.fromJSON (builtins.readFile /run/disko-config.json);
      }
    '';
  };

  system.extraDependencies = [
    installationClosure
  ];
}
