"""Opt-in real provider E2E, explicit harmless file tasks through the STDIO MCP transport."""
import asyncio
import base64
import hashlib
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters


def unpack(result):
    return result.structured_content or json.loads(result.content[0].text)


async def main():
    root = Path(__file__).resolve().parent.parent
    evidence = {"transport": "real stdio", "tasks": []}
    async with Client(StdioServerParameters(command=sys.executable,
            args=[str(root / "scripts" / "serve_stdio.py")], cwd=root), mode="legacy", cache=None) as client:
        status = unpack(await client.call_tool("system_status"))
        evidence["capabilities"] = status["capabilities"]
        model = sys.argv[1]
        count = int(sys.argv[2]) if len(sys.argv) > 2 else 1
        tools = await client.list_tools()
        evidence["tools"] = [tool.name for tool in tools.tools]
        async def submit(number):
            name = f"real-worker-{number}"
            await client.call_tool("create_worker", {"worker_id": name, "profile": f"profile-{number}"})
            await client.call_tool("start_worker", {"worker_id": name})
            selected = unpack(await client.call_tool("set_worker_model", {"worker_id": name, "model": model}))
            if selected.get("error"):
                return selected
            registered = unpack(await client.call_tool("register_skill", {"specification": {"skill_id": f"exact-text-{number}",
                "version": "1", "name": "Exact text output", "instructions": "Validate file contents as raw bytes. Native write tools may add a trailing newline: remove it using a sandbox command if necessary. Do not claim exact content until checking actual bytes."}}))
            if registered.get("error"):
                if registered["error"]["code"] != "SKILL_EXISTS":
                    return registered
                catalog = unpack(await client.call_tool("list_skills"))
                catalog = catalog.get("result", []) if isinstance(catalog, dict) else catalog
                skill_id = next(skill["id"] for skill in catalog
                                if skill["skill_id"] == f"exact-text-{number}" and skill["version"] == "1")
            else:
                skill_id = registered["id"]
            await client.call_tool("assign_worker_skills", {"worker_id": name, "skills": [skill_id]})
            output = "hello.txt" if number == 1 else f"worker-{number}.txt"
            content = f"Hello from Worker {number}"
            task = unpack(await client.call_tool("execute_task", {"worker_id": name,
                "task": f"Create /workspace/{output} containing exactly the following text, with no trailing newline: {content}. Use the native file-writing tool. Verify the actual raw bytes and byte count ({len(content.encode())} bytes). If the tool adds a newline, remove it using a sandbox terminal command. Do not only describe the file. Finish after checking it.",
                "expected_outputs": [output], "timeout": 180}))
            if task.get("error"):
                return task
            for _ in range(200):
                result = unpack(await client.call_tool("get_task_result", {"task_id": task["id"]}))
                if result["status"] in ("SUCCEEDED", "FAILED", "TIMED_OUT", "CANCELLED"):
                    break
                await asyncio.sleep(1)
            if result["status"] == "SUCCEEDED":
                fetched = unpack(await client.call_tool("fetch_task_artifact", {"task_id": task["id"], "relative_path": output}))
                data = base64.b64decode(fetched["data_base64"])
                result["content_verified"] = data == content.encode()
                result["hash_verified"] = hashlib.sha256(data).hexdigest() == fetched["sha256"]
                result["worker_verified"] = fetched["worker_id"] == name
            result["logs"] = unpack(await client.call_tool("get_worker_logs", {"worker_id": name, "tail": 30}))
            return result
        evidence["tasks"] = await asyncio.gather(*(submit(number + 1) for number in range(count)))
        evidence["health"] = unpack(await client.call_tool("health_check"))
    target = root / "private" / "real-e2e.json"
    target.write_text(json.dumps(evidence, indent=2))
    print(json.dumps({"evidence_file": str(target), "outcomes": [
        {key: task.get(key) for key in ("id", "worker_id", "status", "error", "content_verified", "hash_verified")}
        for task in evidence["tasks"]]}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
