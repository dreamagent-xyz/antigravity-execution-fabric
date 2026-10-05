"""Fixed command for local or SSH STDIO; loads private deployment config, never user task arguments."""
import json
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
configuration = root / "private" / "deployment.json"
if configuration.exists():
    data = json.loads(configuration.read_text())
    for key, value in data.items():
        if key not in ("FABRIC_ROOT", "ANTIGRAVITY_BINARY", "FABRIC_LAUNCHER", "FABRIC_ACCOUNTS", "FABRIC_PROVIDER_HOSTS"):
            raise SystemExit("Unrecognized deployment configuration key")
        os.environ[key] = value if isinstance(value, str) else json.dumps(value)
os.chdir(root)
os.execv(sys.executable, [sys.executable, "-m", "server.main"])
