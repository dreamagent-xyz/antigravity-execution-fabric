import base64
import hashlib

import pytest
from conftest import worker
from test_execution import finish

from server.errors import FabricError


async def test_chunked_binary_integrity(fabric):
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": "{}"})
    await finish(fabric, task)
    saved = fabric.require("tasks", task["id"])
    workspace = fabric.cfg.root / "workspaces" / "worker-1" / task["id"]
    data = bytes(range(256)) * 1024
    (workspace / "binary.bin").write_bytes(data)
    items, errors = fabric.artifacts.capture(saved, workspace)
    assert not errors
    for item in items:
        fabric.db.put("artifacts", item)
    item = items[0]
    chunks = []
    offset = 0
    while True:
        result = fabric.artifacts.fetch(item["id"], offset, 8192)
        chunk = base64.b64decode(result["data_base64"])
        assert hashlib.sha256(chunk).hexdigest() == result["chunk_sha256"]
        chunks.append(chunk)
        offset += len(chunk)
        if result["eof"]:
            break
    received = b"".join(chunks)
    assert received == data
    assert hashlib.sha256(received).hexdigest() == item["sha256"]
    with pytest.raises(FabricError):
        fabric.artifacts.fetch(item["id"], length=fabric.cfg.max_chunk_size + 1)
    with pytest.raises(FabricError):
        fabric.artifacts.fetch(item["id"], offset=len(data) + 1)


async def test_export_snapshot_does_not_follow_source_changes(fabric):
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": '{"output":"file.txt","content":"original"}'})
    result = await finish(fabric, task)
    workspace = fabric.cfg.root / "workspaces" / "worker-1" / task["id"]
    (workspace / "file.txt").write_text("changed")
    item = result["artifacts"][0]
    assert base64.b64decode(fabric.artifacts.fetch(item["id"])["data_base64"]) == b"original"


async def test_aggregate_export_limit(fabric):
    worker(fabric)
    fabric.cfg.max_task_export_bytes = 3
    task = await fabric.execute_task({"worker_id": "worker-1", "task": '{"output":"large.txt","content":"1234"}'})
    result = await finish(fabric, task)
    assert result["status"] == "FAILED"
    assert result["artifact_errors"][0]["error"]["code"] == "TASK_EXPORT_SIZE_LIMIT"


async def test_artifact_count_limit(fabric):
    worker(fabric)
    fabric.cfg.max_artifacts_per_task = 1
    task = await fabric.execute_task({"worker_id": "worker-1", "task": '{"files":{"a.txt":"a","b.txt":"b"}}'})
    result = await finish(fabric, task)
    assert result["status"] == "FAILED"
    assert result["error"]["code"] == "ARTIFACT_COUNT_LIMIT"
