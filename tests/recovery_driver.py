"""Crash-test controller process; not a production orchestrator."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from conftest import FakeAdapter, worker  # noqa: E402

from server.config import Settings  # noqa: E402
from server.manager import Fabric  # noqa: E402


async def main():
    settings = Settings(root=Path(sys.argv[1]), grace_seconds=0.1)
    fabric = Fabric(settings, FakeAdapter(settings))
    await fabric.initialize()
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": "hang"})
    while fabric.get_task_status(task["id"])["status"] != "RUNNING":
        await asyncio.sleep(0.01)
    print(json.dumps(fabric.require("tasks", task["id"])), flush=True)
    await asyncio.sleep(120)


if __name__ == "__main__":
    asyncio.run(main())
