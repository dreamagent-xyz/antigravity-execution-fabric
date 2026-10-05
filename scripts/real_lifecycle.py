"""Harmless real CLI cancellation and deadline checks through STDIO MCP."""
import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters


def unpack(result):
    return result.structured_content or json.loads(result.content[0].text)


async def main():
    root = Path(__file__).resolve().parent.parent
    async with Client(StdioServerParameters(command=sys.executable,
            args=[str(root / "scripts" / "serve_stdio.py")], cwd=root), mode="legacy", cache=None) as client:
        async def call(name, **arguments):
            return unpack(await client.call_tool(name, arguments))

        name = "real-worker-3"
        await call("start_worker", worker_id=name)
        await call("set_worker_model", worker_id=name, model="gemini-3.8-flash-low")
        task = await call("execute_task", worker_id=name,
            task="Use a sandbox command to wait for 60 seconds, then create delayed.txt containing done.",
            expected_outputs=["delayed.txt"], timeout=120)
        result = None
        for _ in range(40):
            result = await call("get_task_result", task_id=task["id"])
            if result.get("model_verified") or result["status"] in ("FAILED", "SUCCEEDED"):
                break
            await asyncio.sleep(0.5)
        cancelled = await call("cancel_task", task_id=task["id"])
        timed = await call("execute_task", worker_id=name, task="Wait for 60 seconds.", timeout=1)
        for _ in range(20):
            timeout_result = await call("get_task_result", task_id=timed["id"])
            if timeout_result["status"] in ("TIMED_OUT", "FAILED", "CANCELLED", "SUCCEEDED"):
                break
            await asyncio.sleep(0.3)
        evidence = {"model_observed_before_cancellation": result.get("effective_model"),
            "model_verified": result.get("model_verified"), "cancelled": cancelled,
            "deadline": timeout_result, "health_after": await call("health_check")}
        (root / "private" / "real-lifecycle.json").write_text(json.dumps(evidence, indent=2))
        print(json.dumps({"cancel_status": cancelled["status"], "deadline_status": timeout_result["status"],
                          "third_model_verified": result.get("model_verified"), "healthy": evidence["health_after"].get("healthy")}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
