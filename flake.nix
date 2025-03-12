{
  description = "SelfPrivacy Installer";

  inputs = {
    selfprivacy-nixos-template = {
      url = "git+https://git.selfprivacy.org/nhnn/selfprivacy-nixos-template.git?ref=nhnn/use-call-flake";
    };
    selfprivacy-nixos-config.follows = "selfprivacy-nixos-template/selfprivacy-nixos-config";
    disko.url = "github:nix-community/disko";
    disko.inputs.nixpkgs.follows = "selfprivacy-nixos-config/nixpkgs";
    nixpkgs.follows = "selfprivacy-nixos-config/nixpkgs";
    nixpkgs-tests.url = "github:nixos/nixpkgs/nixos-unstable";
    call-flake.follows = "selfprivacy-nixos-config/call-flake";
  };

  outputs = inputs @ {
    self,
    nixpkgs,
    ...
  }: let
    system = "x86_64-linux";
    pkgs = nixpkgs.legacyPackages.${system};
    pythonPackages = pkgs.python312Packages;

    python = pythonPackages.python;
    python-env =
      python.withPackages (ps:
        self.packages.x86_64-linux.installer-status.propagatedBuildInputs ++ self.packages.x86_64-linux.installer.propagatedBuildInputs);
  in {
    nixosConfigurations.default = nixpkgs.lib.nixosSystem {
      system = "x86_64-linux";
      modules = [
        {
          _module.args = {
            inherit inputs;
            self = inputs.self;
          };
        }
        ./modules/default.nix
      ];
    };
    checks.x86_64-linux = import ./tests {
      inherit pkgs inputs;
      installer = self.nixosConfigurations.default;
    };
    packages.x86_64-linux = {
      installer-status = pkgs.callPackage ./packages/installer-status/default.nix {
        inherit pythonPackages;
        rev = self.shortRev or self.dirtyShortRev or "dirty";
      };
      installer = pkgs.callPackage ./packages/installer/default.nix {
        inherit pythonPackages;
        rev = self.shortRev or self.dirtyShortRev or "dirty";
      };
      vm = self.nixosConfigurations.default.config.system.build.vm;
      iso = self.nixosConfigurations.default.config.system.build.isoImage;
    };
    devShells.x86_64-linux.default = pkgs.mkShell {
      buildInputs = [python-env];
    };
  };
}
