from enum import STRICT
import ipaddress

from selfprivacy_installer_status.utils import clear_screen, installer_input


def netsetup_device_selection(msg):
    while True:
        print("Select network interface to configure static IP")
        print()
        for interface in msg["interfaces"]:
            print(f"- {interface}")
        interface_from_user = installer_input(
            "\nInterface to configure (type interface name): "
        )
        if interface_from_user in msg["interfaces"]:
            return {"interface": interface_from_user}
        else:
            clear_screen()


def netsetup_configure_device(msg):
    ip = None
    netmask = None
    gateway = None
    while True:
        print(f"Configuring {msg['interface']}")

        print()

        if ip:
            print(f"IP: {ip}")
        if netmask:
            print(f"Network mask: {netmask}")
        if gateway:
            print(f"Gateway: {gateway}")

        if ip is None:
            ip_from_user = installer_input("IP: ")
            try:
                ip = format(ipaddress.IPv4Address(ip_from_user))
            except ipaddress.AddressValueError:
                clear_screen()
                continue

        if netmask is None:
            netmask_from_user = installer_input("Network mask: ")
            try:
                netmask = format(
                    ipaddress.IPv4Network(f"0.0.0.0/{netmask_from_user}", strict=False)
                )
            except ipaddress.NetmaskValueError:
                clear_screen()
                continue

        if gateway is None:
            gateway_from_user = installer_input("Gateway: ")
            try:
                gateway_address = ipaddress.IPv4Address(gateway_from_user)
                if gateway_from_user not in ipaddress.IPv4Network(
                    f"{ip}/{netmask}", strict=False
                ):
                    clear_screen()
                    print("Gateway IP is not in provided network")
                    print()
                    continue
                gateway = format(gateway_address)
            except ipaddress.AddressValueError:
                clear_screen()
                continue

        is_correct = installer_input("Is that information correct (y/n)? ")
        if is_correct == "y" or is_correct == "Y":
            return {"ip": ip, "netmask": netmask, "gateway": gateway}
        else:
            ip = None
            netmask = None
            gateway = None
            clear_screen()
