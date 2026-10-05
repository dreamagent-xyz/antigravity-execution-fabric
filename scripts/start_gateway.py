import json
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
config_path = root / "private" / "deployment.json"
if config_path.exists():
    cfg = json.loads(config_path.read_text())
    os.environ["FABRIC_ROOT"] = cfg["FABRIC_ROOT"]
    hosts = cfg["FABRIC_PROVIDER_HOSTS"]
    os.environ["FABRIC_PROVIDER_HOSTS"] = hosts if isinstance(hosts, str) else json.dumps(hosts)
os.chdir(root)
os.execv(sys.executable, [sys.executable, "-m", "server.gateway"])
