{
  gtk4,
  libadwaita,
  pythonPackages,
  rev ? "local",
}:
pythonPackages.buildPythonPackage rec {
  pname = "selfprivacy-installer-status";
  version = rev;
  src = builtins.filterSource (p: t: t != "symlink") ./.;
  propagatedBuildInputs = with pythonPackages; [
    setuptools
    websockets
    qrcode
  ];
  pythonImportsCheck = ["selfprivacy_installer_status"];
  doCheck = false;
  meta = {
    description = ''
      SelfPrivacy Installer Status Daemon
    '';
  };
}
