import base64
import json

from conftest import FakeAdapter
from mcp import Client

from server.config import Settings
from server.mcp_server import build


def unpack(result):
    if result.structured_content:
        return result.structured_content
    return json.loads(result.content[0].text)


async def test_real_mcp_protocol_with_mock_cli(tmp_path):
    import asyncio
    settings = Settings(root=tmp_path / "mcp")
    server = build(settings, FakeAdapter(settings))
    async with Client(server) as client:
        tools = await client.list_tools()
        assert any(tool.name == "execute_task" for tool in tools.tools)
        await client.call_tool("create_worker", {"worker_id": "mcp-worker"})
        await client.call_tool("start_worker", {"worker_id": "mcp-worker"})
        await client.call_tool("set_worker_model", {"worker_id": "mcp-worker", "model": "fake-model"})
        task = unpack(await client.call_tool("execute_task", {"worker_id": "mcp-worker",
            "task": '{"output":"hello.txt","content":"Hello from Worker 1"}', "expected_outputs": ["hello.txt"]}))
        for _ in range(100):
            status = unpack(await client.call_tool("get_task_status", {"task_id": task["id"]}))
            if status["status"] == "SUCCEEDED":
                break
            await asyncio.sleep(0.02)
        assert status["status"] == "SUCCEEDED"
        response = unpack(await client.call_tool("fetch_task_artifact", {"task_id": task["id"], "relative_path": "hello.txt"}))
        assert base64.b64decode(response["data_base64"]) == b"Hello from Worker 1"
        blocked = unpack(await client.call_tool("fetch_task_artifact", {"task_id": task["id"], "relative_path": "../secret"}))
        assert blocked["error"]["code"] == "INVALID_PATH"
