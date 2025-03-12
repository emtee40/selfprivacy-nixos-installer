{
  pkgs,
  installer,
  ...
} @ args: {
  installation = import ./installation.nix args;
}
