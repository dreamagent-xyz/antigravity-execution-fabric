import asyncio
import json
import os
import re
import sys

from .errors import FabricError


class AntigravityAdapter:
    def __init__(self, settings):
        self.settings = settings
        self.capabilities = {}
        self.models = set()

    async def discover(self):
        async def run(*args):
            process = await asyncio.create_subprocess_exec(
                str(self.settings.binary), *args, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, env={**os.environ, "NO_COLOR": "1"})
            try:
                output, error_output = await asyncio.wait_for(process.communicate(), 30)
            except TimeoutError:
                process.kill()
                await process.wait()
                raise FabricError("DISCOVERY_TIMEOUT", "CLI capability discovery timed out") from None
            if len(output) + len(error_output) > 256 * 1024 or process.returncode:
                raise FabricError("DISCOVERY_FAILED", "CLI discovery returned invalid output")
            return (output + error_output).decode(errors="replace")
        try:
            version, help_text, models = await asyncio.gather(run("--version"), run("--help"), run("models"))
        except OSError as exc:
            raise FabricError("CLI_MISSING", "Configured CLI cannot be executed") from exc
        required = ["--model", "--output-format", "--input-format", "--mode", "--sandbox"]
        if not all(flag in help_text for flag in required):
            raise FabricError("UNSUPPORTED_CLI", "Installed CLI lacks required verified flags")
        self.models = {line.split("\t")[0].strip() for line in models.splitlines()
                       if re.fullmatch(r"[a-zA-Z0-9._-]+\t.+", line)}
        self.capabilities = {
            "cli_version": version.strip(), "non_interactive": "VERIFIED_HELP",
            "model_selection": "VERIFIED_HELP", "model_selection_method": "--model",
            "structured_output": "VERIFIED_HELP", "skill_injection": "PROMPT_CONTEXT",
            "session_resume": "VERIFIED_HELP" if "--conversation" in help_text else "UNSUPPORTED",
            "models": sorted(self.models), "help": help_text,
        }
        return self.capabilities

    def validate_model(self, model):
        if model not in self.models:
            raise FabricError("MODEL_UNAVAILABLE", "Model is absent from the discovered CLI catalog")

    def command(self, task, workspace, worker):
        if not self.settings.launcher:
            raise FabricError("ISOLATION_REQUIRED", "Configure the trusted isolated launcher before execution")
        account = self.settings.accounts.get(worker["profile"])
        if not account:
            raise FabricError("PROFILE_UNAVAILABLE", "Worker profile is not configured")
        command = [sys.executable, str(self.settings.launcher), "--account", account,
                "--workspace", str(workspace), "--home", str(workspace.parent / "session-home"),
                "--binary", str(self.settings.binary), "--model", task["requested_model"],
                "--gateway", str(self.settings.root / "provider.sock"),
                "--timeout", str(task["timeout"])]
        if task.get("resume_session_id"):
            command += ["--conversation", task["resume_session_id"]]
        return command

    def input(self, instruction):
        return (json.dumps({"type": "user", "message": {"role": "user", "content": instruction}})
                + "\n").encode()
