#!/usr/bin/env python3
import json
import asyncio
import signal

from selfprivacy_installer_status.statuses import STATUS_MAP
from selfprivacy_installer_status.utils import clear_screen, hide_echo


async def main():
    socket_path = "/run/sp-installer.sock"

    hide_echo()

    try:
        reader, writer = await asyncio.open_unix_connection(socket_path)

        while True:
            message = json.loads((await reader.readline()).decode())
            handler = STATUS_MAP[message["type"]]
            clear_screen()
            resp = handler(message)
            if resp:
                resp_json = (json.dumps(resp) + "\n").encode()
                writer.write(resp_json)

    except ConnectionRefusedError:
        print(f"Couldn't connect to {socket_path}")
        return


signal.signal(signal.SIGINT, lambda a, b: None)

asyncio.run(main())
