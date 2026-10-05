import asyncio
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

from conftest import FakeAdapter, worker

from server.config import Settings
from server.manager import Fabric


async def test_recovery_marks_interrupted_task_and_ignores_stale_pid(tmp_path):
    settings = Settings(root=tmp_path / "recovery", grace_seconds=0.1)
    first = Fabric(settings, FakeAdapter(settings))
    await first.initialize()
    worker(first)
    unrelated = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(30)"], start_new_session=True)
    try:
        task = {"id": "task-interrupted", "worker_id": "worker-1", "status": "RUNNING",
                "process_identity": {"pid": unrelated.pid, "start_ticks": "stale", "boot_id": "wrong",
                                     "pgid": unrelated.pid}}
        first.db.put("tasks", task)
        await first.close()
        recovered = Fabric(settings, FakeAdapter(settings))
        await recovered.initialize()
        try:
            assert recovered.require("tasks", "task-interrupted")["status"] == "FAILED"
            assert unrelated.poll() is None
            assert recovered.health_check()["healthy"]
        finally:
            await recovered.close()
    finally:
        os.killpg(unrelated.pid, signal.SIGTERM)
        unrelated.wait(timeout=3)


async def test_immediate_cancel_before_process_start(fabric):
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": "hang"})
    await fabric.cancel_task(task["id"])
    assert fabric.get_task_status(task["id"])["status"] == "CANCELLED"
    assert fabric.require("workers", "worker-1")["status"] == "IDLE"


async def test_cancel_one_does_not_cancel_other(fabric):
    worker(fabric)
    worker(fabric, "worker-2")
    first = await fabric.execute_task({"worker_id": "worker-1", "task": "hang"})
    second = await fabric.execute_task({"worker_id": "worker-2", "task": "hang"})
    await asyncio.sleep(0.1)
    await fabric.cancel_task(first["id"])
    assert fabric.get_task_status(second["id"])["status"] == "RUNNING"
    await fabric.cancel_task(second["id"])


async def test_real_controller_crash_recovers_running_process(tmp_path):
    root = tmp_path / "crash"
    driver = await asyncio.create_subprocess_exec(sys.executable, str(Path(__file__).parent / "recovery_driver.py"),
        str(root), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    record = json.loads(await asyncio.wait_for(driver.stdout.readline(), 5))
    driver.kill()
    await driver.wait()
    settings = Settings(root=root, grace_seconds=0.1)
    recovered = Fabric(settings, FakeAdapter(settings))
    await recovered.initialize()
    try:
        assert recovered.require("tasks", record["id"])["status"] == "FAILED"
        assert recovered.require("workers", "worker-1")["status"] == "OFFLINE"
        status = Path(f'/proc/{record["process_identity"]["pid"]}/stat')
        assert not status.exists() or status.read_text().rsplit(")", 1)[1].split()[0] == "Z"
        assert recovered.health_check()["healthy"]
    finally:
        await recovered.close()
