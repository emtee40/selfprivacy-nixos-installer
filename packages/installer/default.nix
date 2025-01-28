{
  pythonPackages,
  rev ? "local",
}:
pythonPackages.buildPythonPackage {
  pname = "selfprivacy-installer";
  version = rev;
  src = builtins.filterSource (p: t: t != "symlink") ./.;
  propagatedBuildInputs = with pythonPackages; [
    websockets
    systemd
    netifaces
    aiohttp
    fastapi
    pydantic
    uvicorn
    websockets
  ];
  pythonImportsCheck = ["selfprivacy_installer"];
  doCheck = false;
  meta = {
    description = ''
      SelfPrivacy Installer Status Daemon
    '';
  };
}
