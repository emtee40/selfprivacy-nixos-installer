from ipaddress import IPv4Address
import subprocess
import os


async def generate_cert_for_ip(ip: IPv4Address):
    os.system(
        f"mkcert -cert-file /run/sp-ca/cert.crt -key-file /run/sp-ca/key.pem {ip}"
    )
    fingerprint = (
        subprocess.check_output(
            [
                "openssl",
                "x509",
                "-noout",
                "-fingerprint",
                "-sha256",
                "-inform",
                "pem",
                "-in",
                "/run/sp-ca/cert.crt",
            ]
        )
        .decode("utf-8")
        .split("=")[1]
        .replace(":", "")
        .lower()
        .strip()
    )
    return ("/run/sp-ca/cert.crt", fingerprint, "/run/sp-ca/key.pem")
