{
  pkgs,
  self,
  inputs,
  lib,
  ...
}: {
  nix.settings.experimental-features = ["nix-command" "flakes"];

  networking.firewall.allowedTCPPorts = [ 443 ];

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
      pkgs.git
      pkgs.mkcert
      pkgs.openssl
      pkgs.util-linux
      pkgs.nixos-install-tools
      inputs.disko.packages.${pkgs.system}.disko
    ];
    environment.CAROOT = "/run/sp-ca";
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
    "sp-installer/nixos-release".source = pkgs.writeText "nixos-release" lib.trivial.release;
    "sp-installer/system".source = pkgs.writeText "nix-system" pkgs.system;
    "sp-installer/apply-disko.nix".source = pkgs.writeText "apply-disko" ''
      {
        disko = builtins.fromJSON (builtins.readFile /run/disko-config.json);
      }
    '';
  };

  # pre-cache base selfprivacy system in installer /nix/store to speed-up installation.
  system.extraDependencies = let
    systemTemplate = inputs.selfprivacy-nixos-template.nixosConfigurations.default;
  in [
    systemTemplate.config.system.build.toplevel
  ];
}
