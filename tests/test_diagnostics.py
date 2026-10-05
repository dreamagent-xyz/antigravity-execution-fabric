import pytest
from conftest import FakeAdapter, worker

from server.config import Settings
from server.errors import FabricError
from server.manager import Fabric
from server.security import redact


class MissingAdapter(FakeAdapter):
    async def discover(self):
        raise FabricError("CLI_MISSING", "Configured executable is absent")


async def test_missing_cli_keeps_diagnostics_available(tmp_path):
    settings = Settings(root=tmp_path / "missing")
    fabric = Fabric(settings, MissingAdapter(settings))
    await fabric.initialize()
    try:
        assert fabric.system_status()["capabilities"]["error"]["code"] == "CLI_MISSING"
        assert fabric.health_check()["database_healthy"]
        assert not fabric.health_check()["healthy"]
    finally:
        await fabric.close()


async def test_explicit_worker_lifecycle(fabric):
    worker(fabric)
    fabric.assign_worker_skills("worker-1", [])
    assert (await fabric.stop_worker("worker-1"))["status"] == "OFFLINE"
    assert (await fabric.restart_worker("worker-1"))["status"] == "IDLE"
    await fabric.stop_worker("worker-1")
    fabric.remove_worker("worker-1")
    with pytest.raises(FabricError):
        fabric.require("workers", "worker-1")


def test_json_secrets_with_spaces_are_redacted():
    text = redact('{"authorization":"Bearer private value", "password":"several secret words"}')
    assert "private" not in text
    assert "several" not in text
    assert "words" not in text


async def test_removal_releases_profile_but_preserves_history(fabric):
    from test_execution import finish
    worker(fabric)
    task = await fabric.execute_task({"worker_id": "worker-1", "task": "{}"})
    await finish(fabric, task)
    await fabric.stop_worker("worker-1")
    assert fabric.remove_worker("worker-1")["history_preserved"]
    assert fabric.db.active_workers() == []
    fabric.create_worker("new-worker", profile="worker-1")
    assert fabric.get_task_result(task["id"])["worker_id"] == "worker-1"
    with pytest.raises(FabricError):
        fabric.start_worker("worker-1")


async def test_semantic_skill_versions_are_immutable_and_unambiguous(fabric):
    first = fabric.register_skill({"skill_id": "review", "version": "1.2.0", "name": "Review",
                                   "instructions": "First version"})
    second = fabric.register_skill({"skill_id": "review", "version": "1.2.1", "name": "Review",
                                    "instructions": "Second version"})
    assert first["id"] != second["id"]
    with pytest.raises(FabricError):
        fabric.register_skill({"skill_id": "review", "version": "1.2.0", "name": "Review",
                               "instructions": "Replace immutable instructions"})
    assert fabric.require("skills", first["id"])["instructions"] == "First version"
