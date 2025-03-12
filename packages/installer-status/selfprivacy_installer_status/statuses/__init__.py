from selfprivacy_installer_status.statuses.netsetup import (
    netsetup_device_selection,
    netsetup_configure_device,
)
from selfprivacy_installer_status.utils import format_link, installer_input

import qrcode


def preparing(msg):
    print("Preparing for SelfPrivacy installation\n")
    if "text" in msg:
        print(msg["text"])


def ready(msg):
    print("Welcome to SelfPrivacy Installer!\n")
    print("Scan this QR Code with your phone camera to get started")

    install_url = msg["install_url"]

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, border=2)
    qr.add_data(install_url)

    qr.print_ascii()

    print(
        f"If you can't scan QR Code, open this URL via SelfPrivacy app (everything is lowercase):\n\n> {format_link(install_url)}"
    )


def progress(msg):
    print("Installation progress:\n")

    print(msg["text"])


def fatal(msg):
    print("Fatal error:\n\n")

    print(msg["text"])

    print()

    _ = installer_input("Press enter to shutdown...")

    return {}


STATUS_MAP = {
    "preparing": preparing,
    "ready": ready,
    "progress": progress,
    "fatal": fatal,
    "netsetup/device-selection": netsetup_device_selection,
    "netsetup/configure-device": netsetup_configure_device,
}
