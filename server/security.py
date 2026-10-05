import os
import re
import stat
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from .errors import FabricError


def identifier(value: str):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", value):
        raise FabricError("INVALID_ID", "Use 1–64 ASCII letters, digits, underscores or hyphens")
    return value


def relative(value: str):
    if (not value or len(value) > 512 or unicodedata.normalize("NFKC", value) != value
            or any(ord(c) < 32 for c in value) or "\\" in value or ":" in value
            or value.startswith("/") or any(p in ("", ".", "..") for p in value.split("/"))):
        raise FabricError("INVALID_PATH", "Only normalized relative file paths are accepted")
    return value.split("/")


@contextmanager
def safe_file(root: Path, path: str):
    """Open each component by directory FD, reject links, never reopen by pathname."""
    parts = relative(path)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    file_fd = None
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        info = os.fstat(file_fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise FabricError("UNSAFE_FILE", "Artifact must be a regular file with one link")
        yield file_fd, info
    except OSError as exc:
        raise FabricError("ARTIFACT_UNAVAILABLE", "File missing, inaccessible, or contains a link") from exc
    finally:
        if file_fd is not None:
            os.close(file_fd)
        os.close(fd)


def redact(text: str):
    text = re.sub(r'(?i)("(?:password|access_token|refresh_token|api[_-]?key|authorization|token)"\s*:\s*")(?:\\.|[^"\\])*"',
                  r'\1[REDACTED]"', text)
    text = re.sub(r"(?i)(authorization\s*[:=]\s*)([^\r\n]+)", r"\1[REDACTED]", text)
    text = re.sub(r'(?i)((?:password|access_token|refresh_token|api[_-]?key|token)\s*["\s:=]+)[^\s",}]+',
                  r"\1[REDACTED]", text)
    text = re.sub(r"\b(?:ghp_|github_pat_|sk-)[A-Za-z0-9_-]{10,}", "[REDACTED]", text)
    return text
