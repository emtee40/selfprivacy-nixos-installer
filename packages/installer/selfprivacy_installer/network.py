from selfprivacy_installer.status import status_question, status_message
from selfprivacy_installer.error import fatal

import netifaces
import aiohttp
import os
import asyncio

from ipaddress import IPv4Address, IPv4Network
from dataclasses import dataclass


@dataclass
class NetworkManualConfiguration:
    gateway: IPv4Address


@dataclass
class NetworkConfiguration:
    active_ifname: str
    ip: IPv4Address
    network: IPv4Network
    ether: str
    configured_via_dhcp: bool
    manual_configuration: NetworkManualConfiguration | None


async def configure_network() -> NetworkConfiguration:
    device: NetworkConfiguration | None = None

    def get_interfaces():
        return list(filter(lambda x: x != "lo", netifaces.interfaces()))

    def get_first_iface_with_ip():
        interfaces = get_interfaces()
        for interface in interfaces:
            addresses = netifaces.ifaddresses(interface)
            if netifaces.AF_INET in addresses and netifaces.AF_LINK in addresses:
                af_inet = addresses[netifaces.AF_INET][0]
                ip = af_inet["addr"]
                netmask = af_inet["netmask"]
                network = IPv4Network(f"{ip}/{netmask}", strict=False)

                nonlocal device
                device = NetworkConfiguration(
                    active_ifname=interface,
                    ip=IPv4Address(ip),
                    network=network,
                    ether=addresses[netifaces.AF_LINK][0]["addr"],
                    configured_via_dhcp=True,
                    manual_configuration=None,
                )

                break

    for i in range(1, 61):
        if len(get_interfaces()) != 0:
            break
        await status_message(
            {"type": "preparing", "text": f"Waiting for network devices ({i}s/60s)"}
        )
        await asyncio.sleep(1)

    if len(get_interfaces()) == 0:
        await fatal(
            "Cannot find any network devices",
        )

    for i in range(1, 16):
        get_first_iface_with_ip()
        if device != None:
            break
        await status_message(
            {"type": "preparing", "text": f"Waiting for response from DHCP ({i}s/15s)"}
        )
        await asyncio.sleep(1)

    if device is None:
        os.system("systemctl stop dhcpcd")  # disable dhcpcd, just in case

        interfaces = get_interfaces()
        interface_to_configure: str | None = None

        if len(interfaces) == 1:
            interface_to_configure = interfaces[0]
        else:
            interface_to_configure = (
                await status_question(
                    {
                        "type": "netsetup/device-selection",
                        "interfaces": get_interfaces(),
                    }
                )
            )["interface"]

        interface_to_configure = str(interface_to_configure)

        interface_addresses = netifaces.ifaddresses(interface_to_configure)
        if not netifaces.AF_LINK in interface_addresses:
            await fatal(
                f"Network interface {interface_to_configure} doesn't have MAC address assigned"
            )
        ether_address = interface_addresses[netifaces.AF_LINK][0]["addr"]

        config = await status_question(
            {"type": "netsetup/configure-device", "interface": interface_to_configure}
        )

        ip = IPv4Address(config["ip"])
        gateway = IPv4Address(config["gateway"])
        network = IPv4Network(f"{ip}/{config['netmask']}", strict=False)

        assert ip in network
        assert gateway in network

        os.system(
            f"ip address add {ip}/{network.prefixlen} broadcast + dev {interface_to_configure}"
        )
        os.system(f"route add default gw {gateway} {interface_to_configure}")

        device = NetworkConfiguration(
            active_ifname=interface_to_configure,
            ip=ip,
            network=network,
            ether=ether_address,
            configured_via_dhcp=False,
            manual_configuration=NetworkManualConfiguration(gateway=gateway),
        )

    # Now network should be UP. Let's check that by requesting cache.nixos.org

    timeout = 0

    # We don't have internet in NixOS tests, but we have all required paths in installation closure.
    if "TEST" in os.environ:
        return device

    for attempt in range(5):
        await status_message(
            {
                "type": "preparing",
                "text": f"Verifying network connectivity... (attempt {attempt + 1})",
            }
        )
        await asyncio.sleep(timeout)
        # aiohttp says that we shouldn't create session per request, but in this case it is better to do so, to avoid unnecessary caching because network connection can be not yet established
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=60)
        ) as session:
            try:
                async with session.get("https://cache.nixos.org") as _:
                    await status_message(
                        {"type": "preparing", "text": "Network connection established"}
                    )
                    break
            except:
                if attempt == 4:
                    await fatal(
                        "Failed to estabilish network connection. SelfPrivacy installer cannot access https://cache.nixos.org."
                    )
                else:
                    if attempt == 0:
                        timeout = 5
                    else:
                        timeout *= 2

    return device
