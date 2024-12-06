from selfprivacy_installer.status import status_question, status_message
import netifaces
import aiohttp
import os
import asyncio


async def configure_network() -> tuple[str, str]:  # device name, ip address
    device = None

    def get_interfaces():
        return list(filter(lambda x: x != "lo", netifaces.interfaces()))

    def get_first_if_with_ip():
        interfaces = get_interfaces()
        for interface in interfaces:
            addresses = netifaces.ifaddresses(interface)
            if netifaces.AF_INET in addresses:
                nonlocal device
                device = (interface, addresses[netifaces.AF_INET][0]["addr"])
                break

    for i in range(1, 61):
        if len(get_interfaces()) != 0:
            break
        await status_message(
            {"type": "preparing", "text": f"Waiting for network devices ({i}s/60s)"}
        )
        await asyncio.sleep(1)

    if len(get_interfaces()) == 0:
        await status_message(
            {
                "type": "preparing",
                "text": "Cannot find any network devices, shutting down in 10 seconds...",
            }
        )
        await asyncio.sleep(10)
        os.system("systemctl poweroff")

    for i in range(1, 16):
        get_first_if_with_ip()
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

        config = await status_question(
            {"type": "netsetup/configure-device", "interface": interface_to_configure}
        )

        os.system(
            f"ip address add {config['ip_addr']}/{config['netmask']} broadcast + dev {interface_to_configure}"
        )
        os.system(f"route add default gw {config['gateway']} {interface_to_configure}")

        device = (str(interface_to_configure), str(config["ip_addr"]))

    # Now network should be UP. Let's check that by requesting selfprivacy.org

    timeout = 0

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
                async with session.get("https://selfprivacy.org") as resp:
                    await status_message(
                        {"type": "preparing", "text": "Network connection established"}
                    )
                    break
            except:
                if attempt == 4:
                    await status_message(
                        {
                            "type": "preparing",
                            "text": "Failed to fetch selfprivacy.org, shutting down in 10 seconds...",
                        }
                    )
                    await asyncio.sleep(10)
                    os.system("systemctl poweroff")
                else:
                    if attempt == 0:
                        timeout = 5
                    else:
                        timeout *= 2

    return device
