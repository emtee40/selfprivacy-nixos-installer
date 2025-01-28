{...}: {
  users.users.root.initialPassword = "selfprivacy";
  users.users.installer = {
    isNormalUser = true;
    description = "SelfPrivacy installer";
    extraGroups = ["wheel"];
  };
}
