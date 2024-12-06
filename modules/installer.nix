{
  pkgs,
  self,
  inputs,
  ...
}: {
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
    path = [pkgs.mkcert pkgs.openssl];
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

  environment.etc."sp-installer/nixos-template".source = inputs.selfprivacy-nixos-template;

  # pre-cache base selfprivacy system in installer /nix/store to speed-up installation.
  system.extraDependencies = let
    systemTemplate = inputs.selfprivacy-nixos-template.nixosConfigurations.default;
  in [
    systemTemplate.config.system.build.toplevel
  ];
}
