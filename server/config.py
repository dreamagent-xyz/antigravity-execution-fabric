import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    root: Path
    binary: Path = Path("/usr/local/bin/agy")
    max_workers: int = Field(default=10, ge=1, le=100)
    default_timeout: int = Field(default=600, ge=1, le=86400)
    max_artifact_size: int = Field(default=64 * 1024**2, ge=1)
    max_chunk_size: int = Field(default=256 * 1024, ge=1, le=1024**2)
    max_artifacts_per_task: int = Field(default=200, ge=1, le=10000)
    max_task_export_bytes: int = Field(default=128 * 1024**2, ge=1)
    max_log_bytes: int = Field(default=1024**2, ge=4096)
    grace_seconds: float = Field(default=3, gt=0, le=30)
    launcher: Path | None = None
    accounts: dict[str, str] = Field(default_factory=dict)

    @classmethod
    def from_env(cls):
        import json
        return cls(
            root=Path(os.environ.get("FABRIC_ROOT", "./private")).absolute(),
            binary=Path(os.environ.get("ANTIGRAVITY_BINARY", "/usr/local/bin/agy")),
            launcher=Path(os.environ["FABRIC_LAUNCHER"]) if "FABRIC_LAUNCHER" in os.environ else None,
            accounts=json.loads(os.environ.get("FABRIC_ACCOUNTS", "{}")),
            **{name: os.environ[env] for name, env in {
                "max_workers": "MAX_WORKERS", "default_timeout": "DEFAULT_TIMEOUT",
                "max_artifact_size": "MAX_ARTIFACT_SIZE", "max_chunk_size": "MAX_CHUNK_SIZE",
                "max_artifacts_per_task": "MAX_ARTIFACTS_PER_TASK",
            }.items() if env in os.environ},
        )
