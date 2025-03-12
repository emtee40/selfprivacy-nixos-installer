import random
import sys
import string
import asyncio
import typing


def generate_token(length: int):
    return "".join(
        random.choice(string.ascii_lowercase + string.digits) for _ in range(length)
    )

async def run_exec(cmd: typing.List[str]) -> str:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=sys.stderr
    )

    stdout, _ = await proc.communicate()

    if proc.returncode != 0:
        raise Exception(f"'{cmd}' exited with {proc.returncode}")

    return stdout.decode()

async def run_cmd(cmd: str) -> str:
    proc = await asyncio.create_subprocess_shell(
        cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=sys.stderr
    )

    stdout, _ = await proc.communicate()

    if proc.returncode != 0:
        raise Exception(f"'{cmd}' exited with {proc.returncode}")

    return stdout.decode()
