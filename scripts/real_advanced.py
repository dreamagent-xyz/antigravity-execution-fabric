"""Explicit real-session, skill, alternate-model and sandbox verification through MCP."""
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
    deployment = json.loads((root / "private" / "deployment.json").read_text())
    other_home = "/home/" + deployment["FABRIC_ACCOUNTS"]["profile-2"]
    async with Client(StdioServerParameters(command=sys.executable,
            args=[str(root / "scripts" / "serve_stdio.py")], cwd=root), mode="legacy", cache=None) as client:
        async def call(name, **arguments):
            return unpack(await client.call_tool(name, arguments))

        async def finish(task):
            if task.get("error"):
                return task
            for _ in range(180):
                result = await call("get_task_result", task_id=task["id"])
                if result["status"] in ("SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT"):
                    return result
                await asyncio.sleep(1)
            return result

        worker = "real-worker-1"
        await call("start_worker", worker_id=worker)
        await call("set_worker_model", worker_id=worker, model="gemini-3.8-flash-medium")
        token = "SKILL-CONTEXT-" + hashlib.sha256(str(asyncio.get_running_loop().time()).encode()).hexdigest()[:12]
        skill = await call("register_skill", specification={"skill_id": "context-proof",
            "version": str(int(asyncio.get_running_loop().time())), "name": "Assigned context proof",
            "instructions": f"For the task 'prove context', create proof.txt containing exactly {token}, no newline. Also create isolation.json by executing a sandbox Python command to record uid=os.geteuid(), host_root_visible=os.path.exists('/root'), other_home_visible=os.path.exists({other_home!r}), cwd=os.getcwd(). Check bytes and trim any newline added by a writing tool."})
        await call("assign_worker_skills", worker_id=worker, skills=[skill["id"]])
        original = await finish(await call("execute_task", worker_id=worker, task="prove context",
            expected_outputs=["proof.txt", "isolation.json"], timeout=160))
        evidence = {"original": original}
        if original["status"] == "SUCCEEDED":
            proof = await call("fetch_task_artifact", task_id=original["id"], relative_path="proof.txt")
            isolation = await call("fetch_task_artifact", task_id=original["id"], relative_path="isolation.json")
            evidence["skill_context_verified"] = base64.b64decode(proof["data_base64"]) == token.encode()
            values = json.loads(base64.b64decode(isolation["data_base64"]))
            evidence["isolation"] = values
            evidence["isolation_verified"] = values.get("uid", 0) != 0 and values.get("host_root_visible") is False and values.get("other_home_visible") is False and values.get("cwd") == "/workspace"
            await call("clear_worker_skills", worker_id=worker)
            followup = await finish(await call("send_followup", worker_id=worker, task_id=original["id"],
                instruction="Continue this conversation. Read the seeded proof.txt and append the exact bytes ' + followup' with no trailing newline. Do not alter isolation.json. Check the actual bytes."))
            evidence["followup"] = followup
            if followup["status"] == "SUCCEEDED":
                response = await call("fetch_task_artifact", task_id=followup["id"], relative_path="proof.txt")
                data = base64.b64decode(response["data_base64"])
                evidence["followup_content_verified"] = data == (token + " + followup").encode()
                evidence["followup_hash_verified"] = hashlib.sha256(data).hexdigest() == response["sha256"]
                evidence["same_session_verified"] = followup.get("session_verified") is True
        path = root / "private" / "real-advanced.json"
        path.write_text(json.dumps(evidence, indent=2))
        print(json.dumps({key: value for key, value in evidence.items() if key not in ("original", "followup")}, indent=2))
        print(json.dumps({"original_status": original["status"], "original_error": original.get("error"),
                          "followup_status": evidence.get("followup", {}).get("status")}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
