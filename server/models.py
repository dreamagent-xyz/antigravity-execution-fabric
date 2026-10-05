from pydantic import BaseModel, ConfigDict, Field

from .errors import FabricError

TERMINAL = {"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT"}
TRANSITIONS = {
    "QUEUED": {"STARTING", "CANCELLED", "FAILED"},
    "STARTING": {"RUNNING", "FAILED", "CANCELLED", "TIMED_OUT"},
    "RUNNING": TERMINAL,
}


def transition(old, new):
    if new not in TRANSITIONS.get(old, set()):
        raise FabricError("INVALID_TRANSITION", f"Cannot move from {old} to {new}")


class TaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    worker_id: str = Field(min_length=1, max_length=64)
    task: str = Field(min_length=1, max_length=65536)
    model: str | None = Field(default=None, max_length=128)
    skills: list[str] | None = Field(default=None, max_length=32)
    workspace: str | None = None
    timeout: int | None = Field(default=None, ge=1, le=86400)
    metadata: dict = Field(default_factory=dict)
    expected_outputs: list[str] = Field(default_factory=list, max_length=200)


class Skill(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    skill_id: str
    version: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2048)
    instructions: str = Field(min_length=1, max_length=65536)
    constraints: list[str] = Field(default_factory=list, max_length=100)
    references: list[str] = Field(default_factory=list, max_length=100)
    files: dict[str, str] = Field(default_factory=dict)
