{ inputs, ... }: { 
  hardwareConfiguration,
  deployment,
  userdata,
}: let
  defaultUserData = builtins.fromJSON (builtins.readFile "${inputs.selfprivacy-nixos-template}/userdata.json");

  nixosConfigurations = 
    inputs.selfprivacy-nixos-config.outputs.nixosConfigurations-fun {
      hardware-configuration = hardwareConfiguration;
      deployment = deployment;
      userdata = defaultUserData // userdata;
      top-level-flake = inputs.selfprivacy-nixos-template;
      sp-modules-flake = "${inputs.selfprivacy-nixos-template}/sp-modules";
    };
in nixosConfigurations.default
