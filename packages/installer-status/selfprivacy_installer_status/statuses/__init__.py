from selfprivacy_installer_status.statuses.netsetup import (
    netsetup_device_selection,
    netsetup_configure_device,
)

import qrcode
import pty


def preparing(msg):
    print("Preparing for SelfPrivacy installation\n")
    if "text" in msg:
        print(msg["text"])


def debug(msg):
    print(msg)
    pty.spawn("/bin/sh")


def ready(msg):
    print("Welcome to SelfPrivacy Installer!\n")
    print("Scan this QR Code with your phone camera to get started\n")

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, border=2)
    qr.add_data(msg["install_url"])

    qr.print_ascii()

    print(
        f"If you can't scan QR Code, open this URL via SelfPrivacy app (everything is lowercase):\n{msg["install_url"]}"
    )


STATUS_MAP = {
    "preparing": preparing,
    "ready": ready,
    "debug": debug,
    "netsetup/device-selection": netsetup_device_selection,
    "netsetup/configure-device": netsetup_configure_device,
}
