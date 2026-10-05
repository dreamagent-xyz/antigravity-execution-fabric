import os

import pytest

from server.errors import FabricError
from server.models import transition
from server.security import identifier, redact, relative, safe_file


@pytest.mark.parametrize("path", ["../secret", "/etc/shadow", "x/../../y", "a\\b", "a\0b",
                                  "a//b", "a/./b", "C:/secret", "\uff0e\uff0e/x", ""])
def test_reject_unsafe_paths(path):
    with pytest.raises(FabricError):
        relative(path)


@pytest.mark.parametrize("value", ["../worker", "worker; touch /tmp/owned", "", "a" * 65])
def test_reject_malformed_ids(value):
    with pytest.raises(FabricError):
        identifier(value)


def test_links_rejected(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    external = tmp_path / "secret"
    external.write_text("private")
    (root / "symlink").symlink_to(external)
    os.link(external, root / "hardlink")
    for name in ("symlink", "hardlink"):
        with pytest.raises(FabricError):
            with safe_file(root, name):
                pass


def test_state_machine():
    transition("QUEUED", "STARTING")
    transition("RUNNING", "SUCCEEDED")
    with pytest.raises(FabricError):
        transition("SUCCEEDED", "RUNNING")


def test_secret_redaction():
    result = redact('Authorization: Bearer private-value\npassword=secret-value api_key=private-key')
    assert "private-value" not in result
    assert "secret-value" not in result
    assert "private-key" not in result


async def test_artifact_limits_and_cross_worker(fabric):
    from conftest import worker
    from test_execution import finish
    worker(fabric)
    worker(fabric, "worker-2")
    fabric.cfg.max_artifact_size = 3
    task = await fabric.execute_task({"worker_id": "worker-1", "task": '{"output":"large.txt","content":"too large"}'})
    result = await finish(fabric, task)
    assert result["status"] == "FAILED"
    assert result["artifact_errors"][0]["error"]["code"] == "ARTIFACT_SIZE_LIMIT"
    with pytest.raises(FabricError):
        fabric.list_worker_artifacts("worker-2", task["id"])
