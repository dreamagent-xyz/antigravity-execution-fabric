import sys
from pathlib import Path

import pytest_asyncio

from server.adapter import AntigravityAdapter
from server.config import Settings
from server.manager import Fabric


class FakeAdapter(AntigravityAdapter):
    async def discover(self):
        self.models = {"fake-model", "second-model"}
        self.capabilities = {"cli_version": "FAKE", "models": sorted(self.models)}
        return self.capabilities

    def command(self, task, workspace, worker):
        return [sys.executable, str(Path(__file__).parent / "fake_cli.py")]


@pytest_asyncio.fixture
async def fabric(tmp_path):
    settings = Settings(root=tmp_path / "private", default_timeout=5, grace_seconds=0.1)
    controller = Fabric(settings, FakeAdapter(settings))
    await controller.initialize()
    yield controller
    await controller.close()


def worker(fabric, name="worker-1"):
    fabric.create_worker(name)
    fabric.start_worker(name)
    fabric.set_worker_model(name, "fake-model")
