#!/usr/bin/env python3
import socket
import asyncio
import random
import string
import typing
from fastapi import FastAPI, Request, HTTPException
import uvicorn
import multiprocessing
import os
import json
import subprocess
from systemd.daemon import listen_fds
from pydantic import BaseModel
from selfprivacy_installer.status import status_worker, status_message
from selfprivacy_installer.network import configure_network
from selfprivacy_installer.ca import generate_cert

class InstallationManifest(BaseModel):
    diskoConfiguration: typing.Any

def fastapi_app(token: str):
    app = FastAPI()

    @app.middleware("http")
    async def add_auth(request: Request, call_next):
        auth_header = request.headers.get("Authorization")
        if not auth_header or auth_header != f"Bearer {token}":
            raise HTTPException(status_code=401, detail="Unauthorized")
        return await call_next(request)

    @app.get("/v1/manifest")
    async def get_v1_manifest():
        blkid_output = subprocess.check_output(
            [
                "blkid",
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

    @app.post("/v1/install")
    async def post_v1_install(manifest: InstallationManifest):
        await status_message({"type": "progress", "text": "Preparing for disk partitioning..."})
        f = open("/run/disko-config.nix", "x")
        f.write(json.dumps(manifest.diskoConfiguration))
        f.close()

        await status_message({"type": "progress", "text": "Applying disko configuration..."})

        disko_format = subprocess.run(["disko", "--mode", "destroy,format,mount", "/etc/sp-installer/apply-disko.nix", "--yes-wipe-all-disks"])
        disko_format.check_returncode() # TODO: Process errors properly

        return {}

    return app


async def run():
    fds = listen_fds()

    sock = socket.fromfd(fds[0], socket.AF_UNIX, socket.SOCK_STREAM)

    asyncio.create_task(status_worker(sock))

    await status_message({"type": "preparing"})

    network_data = await configure_network()

    ip = network_data[1]

    # This token is epheremal and is only used by app to connect to the server. Token contains only lower case symbols to help user write it.
    token = "".join(
        random.choice(string.ascii_lowercase + string.digits) for _ in range(20)
    )

    (cert_path, fingerprint, key_path) = await generate_cert(ip)

    install_url = f"selfprivacy://install-non-managed?ip={ip}&token={token}&fingerprint={fingerprint}"

    app = fastapi_app(token)

    config = uvicorn.Config(
        app, host="0.0.0.0", port=443, ssl_certfile=cert_path, ssl_keyfile=key_path
    )
    server = uvicorn.Server(config)

    await status_message({"type": "ready", "install_url": install_url})

    await server.serve()


asyncio.run(run())
