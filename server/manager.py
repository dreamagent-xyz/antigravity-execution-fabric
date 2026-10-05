import asyncio
import fcntl
import hashlib
import json
import os
import re
import signal
import uuid

from .adapter import AntigravityAdapter
from .artifacts import Artifacts
from .errors import FabricError
from .models import TERMINAL, Skill, TaskRequest, transition
from .process import identity, signal_owned, terminate
from .security import identifier, redact, relative, safe_file
from .storage import Database, now


class Fabric:
    def __init__(self, settings, adapter=None):
        self.cfg = settings
        settings.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        settings.root.chmod(0o700)
        self.owner = (settings.root / "owner.lock").open("a")
        try:
            fcntl.flock(self.owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.owner.close()
            raise FabricError("SERVER_ALREADY_RUNNING", "Only one controller may own this state store") from None
        self.db = Database(settings.root / "fabric.sqlite3")
        self.adapter = adapter or AntigravityAdapter(settings)
        self.artifacts = Artifacts(settings, self.db)
        self.runners, self.processes = {}, {}
        self.admission = asyncio.Queue()
        self.supervisor = None
        self.log_root = settings.root / "logs"
        self.log_root.mkdir(mode=0o700, exist_ok=True)

    async def initialize(self):
        try:
            await self.adapter.discover()
        except FabricError as exc:
            self.adapter.capabilities = {"status": "BLOCKED", **exc.as_dict()}
        for task in self.db.interrupted_tasks():
            if task["status"] not in TERMINAL:
                saved = task.get("process_identity")
                if saved and signal_owned(saved, signal.SIGTERM):
                    await asyncio.sleep(self.cfg.grace_seconds)
                    signal_owned(saved, signal.SIGKILL)
                self.change(task, "FAILED", error={"code": "SERVER_RESTART", "message": "Execution interrupted; IDE must decide whether to retry"}, finished_at=now())
        for worker in self.db.all("workers"):
            worker.update(status="OFFLINE", current_task_id=None, pid=None, process_identity=None)
            self.db.put("workers", worker)
        # Spawn long-lived execution tasks from the lifespan context, never an MCP request cancel scope.
        self.supervisor = asyncio.create_task(self.dispatch())

    async def dispatch(self):
        while True:
            task, worker, workspace, instruction, ready = await self.admission.get()
            self.runners[task["id"]] = asyncio.create_task(self.run(task, worker, workspace, instruction))
            if not ready.cancelled():
                ready.set_result(None)

    async def close(self):
        for task_id in list(self.runners):
            await self.cancel_task(task_id)
        if self.supervisor:
            self.supervisor.cancel()
            await asyncio.gather(self.supervisor, return_exceptions=True)
        self.db.conn.close()
        self.owner.close()

    def require(self, table, key):
        identifier(key)
        value = self.db.get(table, key)
        if not value:
            raise FabricError("NOT_FOUND", f"No such {table.rstrip('s')}")
        return value

    def idle(self, worker_id):
        worker = self.require("workers", worker_id)
        if worker["status"] != "IDLE":
            raise FabricError("WORKER_NOT_IDLE", "Explicitly start an offline worker; wait for a busy worker")
        return worker

    def create_worker(self, worker_id, display_name="", profile=""):
        identifier(worker_id)
        identifier(profile or worker_id)
        if self.db.get("workers", worker_id):
            raise FabricError("WORKER_EXISTS", "Worker ID is already registered")
        if len(self.db.active_workers()) >= self.cfg.max_workers:
            raise FabricError("WORKER_LIMIT", "Configured worker limit reached")
        if any(w["profile"] == (profile or worker_id) for w in self.db.active_workers()):
            raise FabricError("PROFILE_IN_USE", "Each registered worker must use a distinct account profile")
        worker = {"id": worker_id, "display_name": display_name[:128], "profile": profile or worker_id,
                  "status": "OFFLINE", "pid": None, "process_start_time": None,
                  "process_identity": None, "workspace": worker_id, "current_task_id": None,
                  "selected_model": None, "loaded_skills": [], "session_id": None,
                  "capabilities": self.adapter.capabilities, "last_heartbeat": now(),
                  "created_at": now(), "last_activity_at": now(), "exit_code": None,
                  "stdout_state": "empty", "stderr_state": "empty"}
        self.db.put("workers", worker)
        return worker

    def start_worker(self, worker_id):
        worker = self.require("workers", worker_id)
        if worker.get("archived"):
            raise FabricError("WORKER_REMOVED", "Worker was removed; its immutable history remains available")
        if worker["status"] not in ("OFFLINE", "FAILED"):
            raise FabricError("WORKER_STATE", "Worker is already started")
        worker.update(status="STARTING")
        self.db.put("workers", worker)
        worker.update(status="IDLE", last_activity_at=now(), last_heartbeat=now())
        self.db.put("workers", worker)
        return worker

    async def stop_worker(self, worker_id):
        worker = self.require("workers", worker_id)
        worker.update(status="STOPPING")
        self.db.put("workers", worker)
        if worker["current_task_id"]:
            await self.cancel_task(worker["current_task_id"])
        worker = self.require("workers", worker_id)
        worker.update(status="OFFLINE", pid=None, current_task_id=None, last_activity_at=now())
        self.db.put("workers", worker)
        return worker

    async def restart_worker(self, worker_id):
        await self.stop_worker(worker_id)
        return self.start_worker(worker_id)

    def remove_worker(self, worker_id):
        worker = self.require("workers", worker_id)
        if worker["status"] != "OFFLINE":
            raise FabricError("WORKER_STATE", "Stop the worker before removing it")
        if self.db.conn.execute("SELECT 1 FROM tasks WHERE worker_id=? LIMIT 1", (worker_id,)).fetchone():
            worker.update(archived=True, last_activity_at=now())
            self.db.put("workers", worker)
            return {"removed": worker_id, "history_preserved": True}
        self.db.conn.execute("DELETE FROM workers WHERE id=?", (worker_id,))
        return {"removed": worker_id}

    def set_worker_model(self, worker_id, model):
        worker = self.idle(worker_id)
        self.adapter.validate_model(model)
        worker["selected_model"] = model
        self.db.put("workers", worker)
        return {"requested_model": model, "effective_model": None, "verified": False,
                "selection": "configured; execution verification is reported per task"}

    def register_skill(self, specification):
        skill = Skill.model_validate(specification)
        identifier(skill.skill_id)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,39}", skill.version):
            raise FabricError("INVALID_SKILL_VERSION", "Use a bounded printable version such as 1.2.0")
        if len(json.dumps(specification)) > 256 * 1024:
            raise FabricError("SKILL_SIZE_LIMIT", "Skill bundle exceeds 256 KiB")
        for path in skill.files:
            relative(path)
        key = "skill_" + hashlib.sha256(json.dumps([skill.skill_id, skill.version]).encode()).hexdigest()[:32]
        if self.db.conn.execute("SELECT 1 FROM skills WHERE json_extract(data,'$.skill_id')=? "
                                "AND json_extract(data,'$.version')=? LIMIT 1",
                                (skill.skill_id, skill.version)).fetchone():
            raise FabricError("SKILL_EXISTS", "Skill versions are immutable")
        body = skill.model_dump()
        body.update(id=key, sha256=hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest())
        self.db.put("skills", body)
        return body

    def assign_worker_skills(self, worker_id, skills):
        worker = self.idle(worker_id)
        if len(skills) > 32 or len(set(skills)) != len(skills):
            raise FabricError("INVALID_SKILLS", "Use at most 32 distinct versioned skill IDs")
        for skill in skills:
            self.require("skills", skill)
        worker["loaded_skills"] = skills
        self.db.put("workers", worker)
        return worker

    def delete_skill(self, skill_id):
        self.require("skills", skill_id)
        if any(skill_id in worker["loaded_skills"] for worker in self.db.active_workers()):
            raise FabricError("SKILL_IN_USE", "Clear explicit assignments before deleting a skill")
        self.db.conn.execute("DELETE FROM skills WHERE id=?", (skill_id,))
        return {"deleted": skill_id}

    def change(self, task, status, **updates):
        transition(task["status"], status)
        task.update(status=status, **updates)
        with self.db.transaction():
            self.db.put("tasks", task)
            self.db.event(task["id"], status, {"worker_id": task["worker_id"]})

    async def execute_task(self, request, followup=None):
        request = TaskRequest.model_validate(request)
        worker = self.idle(request.worker_id)
        if request.workspace is not None:
            raise FabricError("WORKSPACE_SERVER_ASSIGNED", "Each task receives a generated private workspace")
        model = request.model or worker["selected_model"]
        self.adapter.validate_model(model)
        skills = worker["loaded_skills"] if request.skills is None else request.skills
        bundles = [self.require("skills", skill) for skill in skills]
        if len(json.dumps(request.metadata)) > 8192:
            raise FabricError("METADATA_SIZE_LIMIT", "Metadata exceeds 8 KiB")
        for path in request.expected_outputs:
            relative(path)
        task_id = "task_" + uuid.uuid4().hex
        workspace = self.cfg.root / "workspaces" / worker["id"] / task_id
        workspace.mkdir(mode=0o700, parents=True, exist_ok=False)
        task = {"id": task_id, "worker_id": worker["id"], "status": "QUEUED",
                "instruction": request.task, "requested_model": model, "effective_model": None,
                "model_verified": False, "skill_ids": skills, "skill_checksums": [b["sha256"] for b in bundles],
                "workspace": task_id, "timeout": request.timeout or self.cfg.default_timeout,
                "metadata": request.metadata, "expected_outputs": request.expected_outputs,
                "created_at": now(), "started_at": None, "finished_at": None,
                "exit_code": None, "duration_ms": None, "summary": "", "artifacts": [],
                "error": None, "process_identity": None, "session_id": None}
        if followup:
            task.update(parent_task_id=followup["id"], resume_session_id=followup["session_id"],
                        session_verified=False, seed_artifacts=self.db.task_artifacts(followup["id"]))
        instruction = request.task
        if bundles:
            instruction = "EXPLICIT IDE-ASSIGNED TASK CONTEXT:\n" + json.dumps(bundles) + "\nTASK:\n" + instruction
            skill_root = workspace / ".agents" / "skills"
            for bundle in bundles:
                directory = skill_root / bundle["id"]
                directory.mkdir(mode=0o700, parents=True)
                (directory / "SKILL.md").write_text(bundle["instructions"], encoding="utf-8")
                for path, content in bundle["files"].items():
                    target = directory.joinpath(*relative(path))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8")
        if len(instruction.encode()) > 120000:
            raise FabricError("PROMPT_SIZE_LIMIT", "Combined task and explicitly assigned skill context exceeds 120000 bytes")
        # No await between checking IDLE and atomically reserving this explicit worker.
        with self.db.transaction():
            self.db.put("tasks", task)
            worker.update(status="BUSY", current_task_id=task_id, last_activity_at=now())
            self.db.put("workers", worker)
            self.db.event(task_id, "QUEUED", {"worker_id": worker["id"]})
        ready = asyncio.get_running_loop().create_future()
        self.admission.put_nowait((task, worker, workspace, instruction, ready))
        await ready
        return self.get_task_status(task_id)

    async def run(self, task, worker, workspace, instruction):
        started = asyncio.get_running_loop().time()
        process = None
        worker_failed = False
        pumps = []
        try:
            self.change(task, "STARTING", started_at=now())
            if task.get("parent_task_id"):
                await asyncio.to_thread(self.seed_followup, task, workspace)
            command = self.adapter.command(task, workspace, worker)
            process = await asyncio.create_subprocess_exec(
                *command, cwd=workspace, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                start_new_session=True, env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"})
            self.processes[task["id"]] = process
            saved = identity(process.pid)
            if saved is None:
                raise FabricError("PROCESS_IDENTITY_FAILED", "Cannot establish process identity")
            self.change(task, "RUNNING", process_identity=saved)
            worker.update(pid=process.pid, process_identity=saved,
                          process_start_time=saved["start_ticks"], last_heartbeat=now())
            self.db.put("workers", worker)
            pumps = [asyncio.create_task(self.capture(stream, task, worker, name))
                     for stream, name in ((process.stdout, "stdout"), (process.stderr, "stderr"))]
            process.stdin.write(self.adapter.input(instruction))
            await process.stdin.drain()
            process.stdin.close()
            await asyncio.wait_for(process.wait(), task["timeout"])
            await asyncio.gather(*pumps)
            exported, errors = await asyncio.to_thread(self.artifacts.capture, task, workspace)
            for artifact in exported:
                self.db.put("artifacts", artifact)
            exported = [self.artifacts.public(item) for item in exported]
            task.update(artifacts=exported, artifact_errors=errors, exit_code=process.returncode)
            missing = sorted(set(task["expected_outputs"]) - {a["relative_path"] for a in exported})
            status = "SUCCEEDED" if process.returncode == 0 and not missing and not errors and not task.get("cli_error") and task.get("cli_terminal") and (task["effective_model"] in (None, task["requested_model"])) else "FAILED"
            error = None if status == "SUCCEEDED" else {"code": "EXECUTION_FAILED", "message": "CLI exited unsuccessfully or required artifacts failed validation", "missing_outputs": missing}
            if task["effective_model"] not in (None, task["requested_model"]):
                error = {"code": "MODEL_MISMATCH", "message": "CLI reported a different effective model"}
            elif process.returncode == 0 and not task.get("cli_terminal"):
                error = {"code": "INVALID_CLI_RESULT", "message": "CLI exited without a valid terminal result"}
            self.change(task, status, error=error, finished_at=now())
        except asyncio.CancelledError:
            if process:
                await terminate(process, task.get("process_identity"), self.cfg.grace_seconds)
            self.change(task, "CANCELLED", finished_at=now())
        except TimeoutError:
            if process:
                await terminate(process, task.get("process_identity"), self.cfg.grace_seconds)
            self.change(task, "TIMED_OUT", finished_at=now(), error={"code": "TIMEOUT", "message": "Explicit task deadline exceeded"})
        except Exception as exc:  # Process boundary must record all failures and release its reservation.
            worker_failed = process is None
            if process:
                await terminate(process, task.get("process_identity"), self.cfg.grace_seconds)
            error = exc.as_dict()["error"] if isinstance(exc, FabricError) else {"code": type(exc).__name__, "message": "Execution failed; see bounded diagnostics"}
            self.change(task, "FAILED", finished_at=now(), error=error)
        finally:
            for pump in pumps:
                if not pump.done():
                    pump.cancel()
            await asyncio.gather(*pumps, return_exceptions=True)
            task.update(duration_ms=round((asyncio.get_running_loop().time() - started) * 1000))
            self.db.put("tasks", task)
            worker.update(status="FAILED" if worker_failed else "IDLE", pid=None, process_identity=None, current_task_id=None,
                          exit_code=process.returncode if process else None, last_heartbeat=now(), last_activity_at=now(),
                          session_id=task.get("session_id"))
            self.db.put("workers", worker)
            self.runners.pop(task["id"], None)
            self.processes.pop(task["id"], None)

    async def capture(self, stream, task, worker, name):
        pending = b""
        while chunk := await stream.read(4096):
            pending += chunk
            while b"\n" in pending or len(pending) > 65536:
                if b"\n" in pending:
                    line, pending = pending.split(b"\n", 1)
                else:
                    line, pending = pending[:65536], pending[65536:]
                self.log(task, name, line.decode(errors="replace"))
            worker.update(last_heartbeat=now(), **{name + "_state": "streaming"})
            self.db.put("workers", worker)
        if pending:
            self.log(task, name, pending.decode(errors="replace"))

    def log(self, task, stream, text):
        record = json.dumps({"timestamp": now(), "event": "cli_output", "stream": stream,
                             "worker_id": task["worker_id"], "task_id": task["id"],
                             "text": redact(text)[:8192]}, ensure_ascii=True) + "\n"
        path = self.log_root / (task["worker_id"] + ".jsonl")
        if path.exists() and path.stat().st_size + len(record) > self.cfg.max_log_bytes:
            os.replace(path, path.with_suffix(".previous"))
        with path.open("a", encoding="utf-8") as output:
            output.write(record)
        # Only typed provider fields can supply observational metadata, never commands.
        try:
            event = json.loads(text)
            if event.get("event") == "init" and isinstance(event.get("init"), dict):
                model = event["init"].get("model")
                if isinstance(model, str):
                    task["effective_model"] = model
                    task["model_verified"] = model == task["requested_model"]
                session = event.get("conversation_id")
                if isinstance(session, str) and len(session) <= 64:
                    identifier(session)
                    task["session_id"] = session
                    if task.get("resume_session_id"):
                        task["session_verified"] = session == task["resume_session_id"]
                self.db.put("tasks", task)
            if event.get("event") == "result" and isinstance(event.get("result"), dict):
                result = event["result"]
                task["cli_terminal"] = result.get("status") in ("SUCCESS", "ERROR", "CANCELLED", "TIMEOUT")
                task["summary"] = redact(str(result.get("response", "")))[:8192]
                task["cli_error"] = result.get("status") != "SUCCESS"
                task["cli_result"] = {"status": result.get("status"), "error": redact(str(result.get("error", "")))[:2048]}
            if event.get("type") == "result":
                task["cli_terminal"] = True
                task["summary"] = redact(str(event.get("result", "")))[:8192]
                if event.get("is_error"):
                    task["cli_error"] = True
        except (ValueError, AttributeError, FabricError):
            pass

    def get_task_status(self, task_id):
        task = self.require("tasks", task_id)
        return {key: task[key] for key in ("id", "worker_id", "status", "created_at", "started_at", "finished_at", "error")}

    def get_task_result(self, task_id):
        task = self.require("tasks", task_id)
        return {key: value for key, value in task.items() if key not in ("instruction", "process_identity", "seed_artifacts")}

    async def cancel_task(self, task_id):
        task = self.require("tasks", task_id)
        runner = self.runners.get(task_id)
        if runner and not runner.done():
            runner.cancel()
            try:
                await runner
            except asyncio.CancelledError:
                task = self.require("tasks", task_id)
                if task["status"] not in TERMINAL:
                    self.change(task, "CANCELLED", finished_at=now())
                worker = self.require("workers", task["worker_id"])
                worker.update(status="IDLE", current_task_id=None)
                self.db.put("workers", worker)
                self.runners.pop(task_id, None)
        elif task["status"] not in TERMINAL:
            self.change(task, "CANCELLED", finished_at=now())
        return self.get_task_status(task_id)

    async def send_followup(self, worker_id, task_id, instruction):
        task = self.require("tasks", task_id)
        self.idle(worker_id)
        if task["worker_id"] != worker_id or task["status"] not in TERMINAL:
            raise FabricError("INVALID_FOLLOWUP", "Follow-up must address this worker's completed task")
        if not task.get("session_id") or self.adapter.capabilities.get("session_resume") == "UNSUPPORTED":
            raise FabricError("SESSION_NOT_VERIFIED", "No verified CLI session identity; explicitly submit a new task with context")
        return await self.execute_task({"worker_id": worker_id, "task": instruction,
                                       "expected_outputs": task["expected_outputs"]}, followup=task)

    def seed_followup(self, task, workspace):
        for item in task.get("seed_artifacts", []):
            target = workspace.joinpath(*relative(item["relative_path"]))
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with safe_file(self.artifacts.root / item["task_id"], item["blob"]) as (fd, _), target.open("xb") as output:
                while data := os.read(fd, self.cfg.max_chunk_size):
                    digest.update(data)
                    output.write(data)
            if digest.hexdigest() != item["sha256"]:
                raise FabricError("ARTIFACT_CHANGED", "Follow-up seed integrity check failed")

    def get_worker_logs(self, worker_id, tail=200):
        self.require("workers", worker_id)
        if not 1 <= tail <= 1000:
            raise FabricError("INVALID_TAIL", "Tail must be between 1 and 1000")
        path = self.log_root / (worker_id + ".jsonl")
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()[-tail:]]

    def list_worker_artifacts(self, worker_id, task_id=None, offset=0, limit=200):
        self.require("workers", worker_id)
        if task_id and self.require("tasks", task_id)["worker_id"] != worker_id:
            raise FabricError("WORKER_TASK_MISMATCH", "Task belongs to another worker")
        if not 0 <= offset <= 100000000 or not 1 <= limit <= 200:
            raise FabricError("INVALID_PAGE", "Use a nonnegative offset and limit between 1 and 200")
        return [self.artifacts.public(a) for a in self.db.worker_artifacts(worker_id, task_id, offset, limit)]

    def fetch_task_artifact(self, task_id, relative_path, offset=0, length=None):
        self.require("tasks", task_id)
        relative(relative_path)
        item = self.db.artifact_by_path(task_id, relative_path)
        if item:
            return self.artifacts.fetch(item["id"], offset, length)
        raise FabricError("ARTIFACT_NOT_FOUND", "No exported artifact matches this task and path")

    def system_status(self):
        return {"architecture": "explicit IDE control", "transport": "stdio only",
                "workers": self.db.active_workers(), "active_tasks": len(self.runners),
                "max_workers": self.cfg.max_workers, "capabilities": self.adapter.capabilities}

    def health_check(self):
        database_ok = self.db.conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        cli_ok = self.adapter.capabilities.get("status") != "BLOCKED"
        return {"healthy": database_ok and cli_ok, "database_healthy": database_ok, "cli_healthy": cli_ok,
                "active_tasks": len(self.runners), "timestamp": now()}
