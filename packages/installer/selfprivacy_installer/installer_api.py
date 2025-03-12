from fastapi import FastAPI, Request, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from selfprivacy_installer.network import NetworkConfiguration
from selfprivacy_installer.status import status_message
from selfprivacy_installer.utils import run_cmd
from selfprivacy_installer.installer import installation_task, InstallationManifest

import asyncio
import multiprocessing
import json
import os
import sys



def installer_app(token: str, network_configuration: NetworkConfiguration):
    app = FastAPI()

    installation_status_queue = asyncio.Queue()
    installer_task: asyncio.Task | None = None

    async def log_queue():
        while True:
            status_dict = await installation_status_queue.get()
            if status_dict["type"] == "log":
                print('installation log: ', status_dict["text"], file=sys.stderr)
                await status_message(
                    {"type": "progress", "text": status_dict["text"]}
                )
            if status_dict["type"] == "fatal":
                print('installation error: ', status_dict["text"], file=sys.stderr)
                await status_message({"type": "fatal", "text": status_dict["text"]})

    asyncio.create_task(
        log_queue()
    )

    @app.middleware("http")
    async def add_auth(request: Request, call_next):
        auth_header = request.headers.get("Authorization")
        if not auth_header or auth_header != f"Bearer {token}":
            return JSONResponse(status_code=401, content={"message": "Unauthorized"})
        return await call_next(request)

    @app.get("/v1/manifest")
    async def get_v1_manifest():
        blkid_output = await run_cmd(
            "lsblk -Jbo NAME,PATH,FSAVAIL,FSSIZE,FSTYPE,FSUSED,MOUNTPOINTS,LABEL,UUID,SIZE,MODEL,SERIAL,TYPE,ROTA",
        )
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
                await websocket.send_json(status_dict)
            except WebSocketDisconnect:
                break

    @app.post("/v1/install")
    async def post_v1_install(manifest: InstallationManifest):
        nonlocal installer_task

        if installer_task:
            return JSONResponse(status_code=503, content={"message": "Installation is already in progress..."})
        else:
            installer_task = asyncio.create_task(installation_task(manifest, network_configuration, installation_status_queue))
            return {}

    return app
