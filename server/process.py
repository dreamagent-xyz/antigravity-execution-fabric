import asyncio
import os
import signal
from pathlib import Path


def identity(pid):
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return {"pid": pid, "start_ticks": fields[19],
                "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                "pgid": os.getpgid(pid)}
    except (OSError, IndexError):
        return None


def signal_owned(saved, sig):
    if saved and identity(saved["pid"]) == saved and saved["pgid"] == saved["pid"]:
        os.killpg(saved["pid"], sig)
        return True
    return False


async def terminate(process, saved, grace):
    if process.returncode is not None:
        return
    signal_owned(saved, signal.SIGTERM)
    try:
        await asyncio.wait_for(process.wait(), grace)
    except TimeoutError:
        signal_owned(saved, signal.SIGKILL)
        await asyncio.wait_for(process.wait(), grace + 2)
