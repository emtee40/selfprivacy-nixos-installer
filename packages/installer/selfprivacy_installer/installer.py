from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from selfprivacy_installer.network import NetworkConfiguration
from selfprivacy_installer.status import status_message
from pydantic import BaseModel

import asyncio
import typing
import subprocess
import multiprocessing
import json
import shutil
import traceback
import random
import string
import os


def generate_token(length: int):
    return "".join(
        random.choice(string.ascii_lowercase + string.digits) for _ in range(length)
    )


class InstallationUserManifest(BaseModel):
    username: str
    password: str
    sshKeys: list[str]


class InstallationDnsManifest(BaseModel):
    fqdn: str
    provider: str
    token: str
    tokenId: typing.Optional[str]
    useStagingACME: bool


class InstallationManifest(BaseModel):
    diskoConfiguration: typing.Any
    efiPartitionLabel: str
    systemPartitionLabel: str
    volumeLabels: typing.List[str]
    hostname: str
    domain: str
    rootSshKeys: list[str]
    user: InstallationUserManifest
    dns: InstallationDnsManifest


def generate_nix_networking_config(network_configuration: NetworkConfiguration):
    config = ""
    if network_configuration.configured_via_dhcp:
        config += "networking.useDHCP = true;\n"
    else:
        gateway = network_configuration.manual_configuration.gateway
        config += f"""
            services.udev.extraRules = ''
                ATTR{{address}}=="${network_configuration.ether}", NAME="${network_configuration.active_ifname}"`
            '';
            networking = {{
                defaultGateway = "{gateway}";
                dhcpcd.enable = false;
                interfaces."{network_configuration.active_ifname}" = {{
                    ipv4.addresses = [
                        {{
                            address = "{network_configuration.ip}";
                            prefixLength = {network_configuration.network.prefixlen};
                        }}
                    ];
                    ipv4.routes = [
                        {{
                            address = "{gateway}";
                            prefixLength = {network_configuration.network.prefixlen};
                        }}
                    ];
                }};
            }};
        """
    return config


def installer_app(token: str, network_configuration: NetworkConfiguration):
    app = FastAPI()

    installation_status_queue = asyncio.Queue()

    @app.middleware("http")
    async def add_auth(request: Request, call_next):
        auth_header = request.headers.get("Authorization")
        if not auth_header or auth_header != f"Bearer {token}":
            return JSONResponse(status_code=401, content={"message": "Unauthorized"})
        return await call_next(request)

    @app.get("/v1/manifest")
    async def get_v1_manifest():
        blkid_output = subprocess.check_output(
            [
                "lsblk",
                "-Jbo",
                "NAME,PATH,FSAVAIL,FSSIZE,FSTYPE,FSUSED,MOUNTPOINTS,LABEL,UUID,SIZE,MODEL,SERIAL,TYPE,ROTA",
            ]
        ).decode("utf-8")
        blkid_json = json.loads(blkid_output)
        return {
            "installer": {"version": "dev"},
            "hardware": {
                "cpu_cores": multiprocessing.cpu_count(),
                "memory_bytes": os.sysconf("SC_PAGE_SIZE")
                * os.sysconf("SC_PHYS_PAGES"),
                "blockdevices": blkid_json["blockdevices"],
            },
        }

    @app.websocket("/v1/status")
    async def ws_v1_status(websocket: WebSocket):
        while True:
            try:
                status_dict = await installation_status_queue.get()
                if status_dict["type"] == "log":
                    await status_message(
                        {"type": "progress", "text": status_dict["text"]}
                    )
                if status_dict["type"] == "fatal":
                    await status_message({"type": "fatal", "text": status_dict["text"]})
                await websocket.send_json(status_dict)
            except WebSocketDisconnect:
                break

    @app.post("/v1/install")
    async def post_v1_install(manifest: InstallationManifest):
        try:
            await installation_status_queue.put(
                {"type": "log", "text": "Generating hardware configuration..."}
            )

            hardware_config = (
                subprocess.check_output(
                    [
                        "nixos-generate-config",
                        "--no-filesystems",
                        "--show-hardware-config",
                    ]
                )
                .decode("utf-8")
                .strip()
            )

            await installation_status_queue.put(
                {"type": "log", "text": "Preparing disk configuration..."}
            )

            with open("/run/disko-config.json", "x") as disko_config:
                disko_config.write(json.dumps(manifest.diskoConfiguration))

            await installation_status_queue.put(
                {"type": "log", "text": "Applying disk configuration..."}
            )

            os.makedirs("/mnt")

            disko_format = subprocess.run(
                [
                    "disko",
                    "--mode",
                    "destroy,format,mount",
                    "/etc/sp-installer/apply-disko.nix",
                    "--yes-wipe-all-disks",
                ]
            )
            disko_format.check_returncode()  # TODO: Process errors properly

            os.makedirs("/mnt/etc/")

            await installation_status_queue.put(
                {"type": "log", "text": "Copying system configuration..."}
            )

            shutil.copytree("/etc/sp-installer/nixos-template", "/mnt/etc/nixos")

            await installation_status_queue.put(
                {"type": "log", "text": "Generating system metadata..."}
            )

            hashed_password = subprocess.check_output(
                ["mkpasswd", "-m", "sha-512", manifest.user.password]
            ).decode("utf-8")

            with open(
                "/mnt/etc/nixos/hardware-configuration.nix", "w"
            ) as hardware_config_file:
                hardware_config_file.write(hardware_config)

            userdata = {
                "ssh": {"rootKeys": manifest.rootSshKeys},
                "dns": {
                    "provider": manifest.dns.provider,
                    "useStagingACME": manifest.dns.useStagingACME,
                },
                "server": {
                    "provider": "OTHER",
                },
                "domain": manifest.domain,
                "hostname": manifest.hostname,
                "username": manifest.user.username,
                "hashedMasterPassword": hashed_password,
                "modules": {},
                "volumes": [
                    {
                        "device": f"/dev/disk/by-partlabel/{manifest.systemPartitionLabel}",
                        "mountPoint": "/volumes/system",
                        "fsType": "ext4",
                    }
                ],
            }

            for volumeLabel in manifest.volumeLabels:
                userdata["volumes"].append(
                    {
                        "device": f"/dev/disk/by-partlabel/{volumeLabel}",
                        "mountPoint": f"/volumes/{volumeLabel}",
                        "fsType": "ext4",
                    }
                )

            with open("/mnt/etc/nixos/userdata.json", "w") as userdata_file:
                userdata_file.write(json.dumps(userdata))

            api_token = generate_token(
                64
            )  # TODO: Make it as secure as token generated by the app.
            # LEGACY stuff, probably should be removed.
            db_pass = generate_token(64)

            secrets = {
                "api": {
                    "token": api_token,
                    "skippedMigrations": [
                        "migrate_to_selfprivacy_channel",
                        "mount_volume",
                    ],
                },
                "databasePassword": db_pass,  # only used in pleroma which is half broken, LEGACY
                "dns": {
                    "apiKey": manifest.dns.token,
                },
                "modules": {
                    "nextcloud": {
                        "adminPassword": manifest.user.password,
                        "databasePassword": db_pass,  # does nothing, LEGACY
                    }
                },
            }

            os.makedirs("/mnt/etc/selfprivacy")

            with open("/mnt/etc/selfprivacy/secrets.json", "w") as secrets_file:
                secrets_file.write(json.dumps(secrets))

            nixos_release = Path("/etc/sp-installer/nixos-release").read_text("utf-8")
            system = Path("/etc/sp-installer/system").read_text("utf-8")

            deployment_config = """
            { lib, ... }: {
                # The content below is static and belongs to this deployment only!
                # Do not copy this configuration file to another NixOS installation!
            """
            deployment_config += f'system.stateVersion = "{nixos_release}";\n'

            deployment_config += generate_nix_networking_config(network_configuration)

            deployment_config += f"""
                boot.loader.systemd-boot = {{
                    enable = true;
                    memtest86.enable = true;
                }};
                fileSystems."/boot" = {{ device = "/dev/disk/by-partlabel/{manifest.efiPartitionLabel}"; fsType = "vfat"; }};
                fileSystems."/" = {{ device = "/dev/disk/by-partlabel/{manifest.systemPartitionLabel}"; fsType = "ext4"; }};
                nixpkgs.hostPlatform = "{system}";
            """

            deployment_config += "}"

            with open("/mnt/etc/nixos/deployment.nix", "w") as deployment_file:
                deployment_file.write(deployment_config)

            os.system("nixos-install --flake /mnt/etc/nixos#default")
        except Exception:
            trace = (
                traceback.format_exc()
            )  # formats current exception to a string with trace to allow easier debugging
            await installation_status_queue.put({"type": "fatal", "text": trace})

    return app
