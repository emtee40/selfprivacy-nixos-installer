{...}: {
  users.users.installer = {
    isNormalUser = true;
    description = "SelfPrivacy installer";
    extraGroups = [ "wheel" ];
  };
}
