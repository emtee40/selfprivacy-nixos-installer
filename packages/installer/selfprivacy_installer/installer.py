import asyncio
from pydantic import BaseModel
import typing
import json
import os
import sys
import shutil
import traceback

from typing import Optional

from selfprivacy_installer.network import NetworkConfiguration
from selfprivacy_installer.utils import run_cmd, run_exec, generate_token

class InstallationUserManifest(BaseModel):
    username: str
    password: Optional[str] = None
    hashedPassword: Optional[str] = None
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
    timezone: str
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

async def installation_task(manifest: InstallationManifest, network_cfg: NetworkConfiguration, status_queue: asyncio.Queue[dict]):
    try:
        await status_queue.put(
            {"type": "log", "text": "Generating hardware configuration..."}
        )

        hardware_config = (
            await run_exec(
                [
                    "nixos-generate-config",
                    "--no-filesystems",
                    "--show-hardware-config",
                ]
            )
        ).strip()

        await status_queue.put(
            {"type": "log", "text": "Preparing disk configuration..."}
        )

        with open("/run/disko-config.json", "x") as disko_config:
            disko_config.write(json.dumps(manifest.diskoConfiguration))

        await status_queue.put(
            {"type": "log", "text": "Applying disk configuration..."}
        )

        os.makedirs("/mnt")

        await run_exec(
            [
                "disko",
                "--mode",
                "destroy,format,mount",
                "/etc/sp-installer/apply-disko.nix",
                "--yes-wipe-all-disks"
            ]
        )

        os.makedirs("/mnt/etc/")

        await status_queue.put(
            {"type": "log", "text": "Copying system configuration..."}
        )

        await asyncio.get_running_loop().run_in_executor(
            None,
            lambda: shutil.copytree("/etc/sp-installer/nixos-template", "/mnt/etc/nixos")
        )

        await status_queue.put(
            {"type": "log", "text": "Generating system metadata..."}
        )

        hashed_password = ""

        if manifest.user.hashedPassword:
            hashed_password = manifest.user.hashedPassword
        else:
            hashed_password = (await run_exec(
                ["mkpasswd", "-m", "sha-512", manifest.user.password]
            )).strip()

        with open(
            "/mnt/etc/nixos/hardware-configuration.nix", "w"
        ) as hardware_config_file:
            hardware_config_file.write(hardware_config)

        userdata = {}

        with open(
            "/mnt/etc/nixos/userdata.json"
        ) as og_userdata:
            userdata = json.loads(og_userdata.read())

        userdata.update({
            "ssh": {"rootKeys": manifest.rootSshKeys},
            "dns": {
                "provider": manifest.dns.provider,
                "useStagingACME": manifest.dns.useStagingACME,
            },
            "server": {
                "provider": "OTHER",
            },
            "timezone": manifest.timezone,
            "domain": manifest.domain,
            "hostname": manifest.hostname,
            "username": manifest.user.username,
            "hashedMasterPassword": hashed_password,
            "volumes": [
                {
                    "device": f"/dev/disk/by-partlabel/{manifest.systemPartitionLabel}",
                    "mountPoint": "/volumes/system",
                    "fsType": "ext4",
                }
            ],
        })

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

        nixos_release = os.environ.get("SELFPRIVACY_NIXOS_RELEASE")
        system = os.environ.get("SELFPRIVACY_SYSTEM")

        deployment_config = """
        { lib, ... }: {
            # The content below is static and belongs to this deployment only!
            # Do not copy this configuration file to another NixOS installation!
        """
        deployment_config += f'system.stateVersion = "{nixos_release}";\n'

        deployment_config += generate_nix_networking_config(network_cfg)

        if "TEST" in os.environ:
            deployment_config += """
            environment.etc.\"selfprivacy/nixos-config-source\".enable = false;
            system.activationScripts.selfprivacy-nixos-config-source =
              lib.mkForce {text = "";};
            """

        deployment_config += f"""
            boot.loader.grub.enable = false;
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

        with open(os.environ["SELFPRIVACY_CLOSURE_PATHS"]) as file:
            paths = [line.rstrip() for line in file]
            for n, path in enumerate(paths):
                await status_queue.put(
                    {"type": "log", "text": f"Copying system paths ({n}/{len(paths)})...\n\n{path}"}
                )
                await run_cmd("nix copy --no-check-sigs --to /mnt " + path)

        await status_queue.put(
            {"type": "log", "text": "Building system configuration..."}
        )

        await run_cmd("nix build /mnt/etc/nixos#nixosConfigurations.default.config.system.build.toplevel --store /mnt -Lv")

        await status_queue.put(
            {"type": "log", "text": "Installing the bootloader..."}
        )

        await run_cmd("nixos-install --flake /mnt/etc/nixos#default")

        await status_queue.put(
            {"type": "log", "text": "Installation finished."}
        )

        # Reboot?
    except Exception:
        trace = (
            traceback.format_exc()
        )  # formats current exception to a string with trace to allow easier debugging
        await status_queue.put({"type": "fatal", "text": trace})

