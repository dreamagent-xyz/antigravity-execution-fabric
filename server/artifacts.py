import base64
import hashlib
import mimetypes
import os
import uuid
from pathlib import Path

from .errors import FabricError
from .security import relative, safe_file
from .storage import now


class Artifacts:
    def __init__(self, settings, database):
        self.cfg, self.db = settings, database
        self.root = settings.root / "exports"
        self.root.mkdir(mode=0o700, exist_ok=True)

    def capture(self, task, workspace):
        results, errors = [], []
        total_exported = 0
        destination = self.root / task["id"]
        destination.mkdir(mode=0o700, exist_ok=True)
        candidates = []
        for parent, dirs, files in os.walk(workspace, followlinks=False):
            dirs[:] = [name for name in dirs if name not in (".git", ".agents", "node_modules")
                       and not Path(parent, name).is_symlink()]
            for name in files:
                candidates.append(str(Path(parent, name).relative_to(workspace)))
                if len(candidates) > self.cfg.max_artifacts_per_task:
                    raise FabricError("ARTIFACT_COUNT_LIMIT", "Too many exportable files")
        for path in sorted(candidates):
            try:
                relative(path)
                output_name = uuid.uuid4().hex
                output = destination / output_name
                digest = hashlib.sha256()
                with safe_file(workspace, path) as (fd, info):
                    if info.st_size > self.cfg.max_artifact_size:
                        raise FabricError("ARTIFACT_SIZE_LIMIT", "File exceeds the artifact size limit")
                    if total_exported + info.st_size > self.cfg.max_task_export_bytes:
                        raise FabricError("TASK_EXPORT_SIZE_LIMIT", "Task exceeds the aggregate export limit")
                    count = 0
                    try:
                        with output.open("xb") as receiver:
                            while chunk := os.read(fd, self.cfg.max_chunk_size):
                                count += len(chunk)
                                if count > self.cfg.max_artifact_size:
                                    raise FabricError("ARTIFACT_SIZE_LIMIT", "Growing file exceeds limit")
                                if total_exported + count > self.cfg.max_task_export_bytes:
                                    raise FabricError("TASK_EXPORT_SIZE_LIMIT", "Growing exports exceed aggregate limit")
                                digest.update(chunk)
                                receiver.write(chunk)
                            receiver.flush()
                            os.fsync(receiver.fileno())
                        after = os.fstat(fd)
                        if (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns) != (info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns):
                            raise FabricError("ARTIFACT_CHANGED", "File changed while exporting")
                        output.chmod(0o400)
                    except BaseException:
                        output.unlink(missing_ok=True)
                        raise
                item = {"id": "artifact_" + output_name, "task_id": task["id"],
                        "worker_id": task["worker_id"], "relative_path": path,
                        "filename": Path(path).name, "mime_type": mimetypes.guess_type(path)[0]
                        or "application/octet-stream", "size": count, "sha256": digest.hexdigest(),
                        "created_at": now(), "modified_at_ns": info.st_mtime_ns,
                        "blob": output_name}
                results.append(item)
                total_exported += count
            except FabricError as exc:
                errors.append({"path": path, **exc.as_dict()})
        return results, errors

    @staticmethod
    def public(item):
        return {k: v for k, v in item.items() if k != "blob"}

    def metadata(self, artifact_id):
        item = self.db.get("artifacts", artifact_id)
        if not item:
            raise FabricError("ARTIFACT_NOT_FOUND", "Artifact does not exist")
        return self.public(item)

    def fetch(self, artifact_id, offset=0, length=None):
        item = self.db.get("artifacts", artifact_id)
        if not item:
            raise FabricError("ARTIFACT_NOT_FOUND", "Artifact does not exist")
        length = self.cfg.max_chunk_size if length is None else length
        if not isinstance(offset, int) or not isinstance(length, int) or offset < 0 or not 1 <= length <= self.cfg.max_chunk_size:
            raise FabricError("INVALID_CHUNK", "Invalid offset or chunk size")
        if offset > item["size"]:
            raise FabricError("INVALID_CHUNK", "Offset is beyond the artifact")
        with safe_file(self.root / item["task_id"], item["blob"]) as (fd, info):
            if info.st_size != item["size"]:
                raise FabricError("ARTIFACT_CHANGED", "Private export no longer matches its metadata")
            data = os.pread(fd, length, offset)
        return {**self.public(item), "offset": offset, "length": len(data),
                "data_base64": base64.b64encode(data).decode(),
                "chunk_sha256": hashlib.sha256(data).hexdigest(),
                "eof": offset + len(data) == item["size"]}
