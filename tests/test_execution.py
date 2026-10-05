import asyncio
import base64
import hashlib
import json

import pytest
from conftest import FakeAdapter, worker

from server.errors import FabricError
from server.manager import Fabric


async def finish(fabric, task):
    runner = fabric.runners.get(task["id"])
    if runner:
        await runner
    return fabric.get_task_result(task["id"])


async def test_ten_workers_concurrently(fabric):
    requests = []
    for number in range(10):
        name = f"worker-{number}"
        worker(fabric, name)
        requests.append(fabric.execute_task({"worker_id": name, "task": json.dumps({
            "output": f"file-{number}.txt", "content": f"unique worker {number}"}),
            "expected_outputs": [f"file-{number}.txt"]}))
    tasks = await asyncio.gather(*requests)
    results = await asyncio.gather(*(finish(fabric, task) for task in tasks))
    for number, result in enumerate(results):
        assert result["status"] == "SUCCEEDED"
        assert result["worker_id"] == f"worker-{number}"
        assert [a["relative_path"] for a in result["artifacts"]] == [f"file-{number}.txt"]
        artifact = result["artifacts"][0]
        response = fabric.artifacts.fetch(artifact["id"])
        content = base64.b64decode(response["data_base64"])
        assert content == f"unique worker {number}".encode()
        assert hashlib.sha256(content).hexdigest() == artifact["sha256"]
        logs = fabric.get_worker_logs(result["worker_id"])
        assert any(entry["stream"] == "stderr" for entry in logs)
        assert all(entry["worker_id"] == result["worker_id"] for entry in logs)


async def test_busy_worker_rejects_second_task(fabric):
    worker(fabric)
    first = await fabric.execute_task({"worker_id": "worker-1", "task": "hang"})
    with pytest.raises(FabricError, match="busy worker"):
        await fabric.execute_task({"worker_id": "worker-1", "task": "hang"})
    await asyncio.sleep(0.15)
    response = await fabric.cancel_task(first["id"])
    assert response["status"] == "CANCELLED"
    assert fabric.require("workers", "worker-1")["status"] == "IDLE"


async def test_timeout(fabric):
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": "hang", "timeout": 1})
    assert (await finish(fabric, task))["status"] == "TIMED_OUT"


async def test_crash_and_missing_output(fabric):
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": "crash"})
    assert (await finish(fabric, task))["status"] == "FAILED"
    task = await fabric.execute_task({"worker_id": "worker-1", "task": "{}", "expected_outputs": ["absent.txt"]})
    assert (await finish(fabric, task))["error"]["missing_outputs"] == ["absent.txt"]


async def test_worker_output_cannot_orchestrate(fabric):
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": '{"malicious":true}'})
    assert (await finish(fabric, task))["status"] == "SUCCEEDED"
    assert len(fabric.db.all("workers")) == 1
    assert len(fabric.db.all("tasks")) == 1


async def test_models_skills_and_profile_boundaries(fabric):
    worker(fabric)
    with pytest.raises(FabricError):
        fabric.set_worker_model("worker-1", "invented-model")
    with pytest.raises(FabricError):
        fabric.assign_worker_skills("worker-1", ["missing"])
    skill = fabric.register_skill({"skill_id": "review", "version": "1", "name": "Review",
                                  "instructions": "Report actual evidence"})
    fabric.assign_worker_skills("worker-1", [skill["id"]])
    with pytest.raises(FabricError):
        fabric.delete_skill(skill["id"])
    with pytest.raises(FabricError):
        fabric.create_worker("other-worker", profile="worker-1")
    fabric.assign_worker_skills("worker-1", [])
    fabric.delete_skill(skill["id"])


async def test_restart_preserves_finished_artifacts(fabric):
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": '{"output":"hello.txt","content":"hello"}'})
    result = await finish(fabric, task)
    settings = fabric.cfg
    await fabric.close()
    replacement = Fabric(settings, FakeAdapter(settings))
    await replacement.initialize()
    try:
        assert replacement.get_task_result(task["id"])["status"] == "SUCCEEDED"
        assert base64.b64decode(replacement.artifacts.fetch(result["artifacts"][0]["id"])["data_base64"]) == b"hello"
        assert replacement.require("workers", "worker-1")["status"] == "OFFLINE"
    finally:
        # Keep fixture cleanup pointed at the new ownership instance.
        fabric.db, fabric.owner = replacement.db, replacement.owner


async def test_server_owner_lock(fabric):
    with pytest.raises(FabricError, match="one controller"):
        Fabric(fabric.cfg, FakeAdapter(fabric.cfg))


async def test_zero_exit_without_terminal_result_is_failure(fabric):
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": "malformed"})
    result = await finish(fabric, task)
    assert result["status"] == "FAILED"
    assert result["error"]["code"] == "INVALID_CLI_RESULT"


async def test_cli_cannot_silently_use_another_model(fabric):
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": '{"model_override":"second-model"}'})
    result = await finish(fabric, task)
    assert result["status"] == "FAILED"
    assert result["error"]["code"] == "MODEL_MISMATCH"
    assert result["model_verified"] is False
