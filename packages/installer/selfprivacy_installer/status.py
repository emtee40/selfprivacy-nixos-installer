import socket
import asyncio
import json

status_queue = asyncio.Queue()


async def status_worker(sock: socket.socket):
    async def handle_connection(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ):
        while True:
            task = await status_queue.get()
            writer.write((json.dumps(task["message"]) + "\n").encode())
            if "response" in task:
                response = json.loads((await reader.readline()).decode())
                await task["response"].put(response)
            status_queue.task_done()

    server = await asyncio.start_unix_server(handle_connection, sock=sock)

    async with server:
        await server.serve_forever()


async def status_message(message: dict):
    await status_queue.put({"message": message})


async def status_question(message: dict):
    response_queue = asyncio.Queue(maxsize=1)
    await status_queue.put({"message": message, "response": response_queue})
    return await response_queue.get()
