#!/usr/bin/env python3

from selfprivacy_installer.installer_api import installer_app
from selfprivacy_installer.utils import generate_token
from selfprivacy_installer.status import status_worker, status_message
from selfprivacy_installer.network import configure_network
from selfprivacy_installer.ca import generate_cert_for_ip

import socket
import sys
import asyncio
import uvicorn

from systemd.daemon import listen_fds


async def run():
    fds = listen_fds()

    sock = socket.fromfd(fds[0], socket.AF_UNIX, socket.SOCK_STREAM)

    asyncio.create_task(status_worker(sock))

    await status_message({"type": "preparing"})

    network_configuration = await configure_network()

    ip = network_configuration.ip

    # This token is epheremal and is only used by app to connect to the server. Token contains only lower case symbols to help user write it.
    token = generate_token(20)

    (cert_path, fingerprint, key_path) = await generate_cert_for_ip(ip)

    install_url = f"selfprivacy://install-non-managed?ip={ip}&token={token}&fingerprint={fingerprint}"

    print("=== selfprivacy installer ===")
    print("networking configuration:", network_configuration)
    print("install url:", install_url)

    sys.stdout.flush()

    app = installer_app(token, network_configuration)

    config = uvicorn.Config(
        app, host="0.0.0.0", port=443, ssl_certfile=cert_path, ssl_keyfile=key_path
    )
    server = uvicorn.Server(config)

    await status_message({"type": "ready", "install_url": install_url})

    await server.serve()


asyncio.run(run())
