import os
from selfprivacy_installer.status import status_question


async def fatal(message: str):
    await status_question(
        {
            "type": "fatal",
            "text": message,
        }
    )
    os.system("systemctl poweroff")
