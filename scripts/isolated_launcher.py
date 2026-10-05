"""Trusted Linux launcher. Runs inside a fresh network namespace before dropping privileges."""
import argparse
import fcntl
import json
import os
import pwd
import select
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX) as upstream:
            upstream.connect(self.server.gateway)
            peers = [upstream, self.request]
            while True:
                ready, _, _ = select.select(peers, [], [], 900)
                if not ready:
                    return
                for source in ready:
                    data = source.recv(65536)
                    if not data:
                        return
                    (self.request if source is upstream else upstream).sendall(data)


class RelayServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True


def launch(args):
    if os.geteuid() != 0:
        raise RuntimeError("Trusted launcher must start as root")
    if os.readlink("/proc/self/ns/net") == os.readlink("/proc/1/ns/net"):
        command = ["/usr/bin/unshare", "--net", "--mount", "--propagation", "private", sys.executable, str(Path(__file__).absolute()),
                   *sys.argv[1:]]
        os.execv(command[0], command)
    subprocess.run(["/usr/sbin/ip", "link", "set", "lo", "up"], check=True)
    line = sys.stdin.buffer.readline(512 * 1024 + 1)
    if len(line) > 512 * 1024:
        raise RuntimeError("Prompt envelope exceeds limit")
    instruction = json.loads(line)["message"]["content"]
    if not isinstance(instruction, str) or len(instruction.encode()) > 120000:
        raise RuntimeError("Prompt exceeds safe argument size")
    account = pwd.getpwnam(args.account)
    if account.pw_uid == 0:
        raise RuntimeError("Worker accounts must be non-root")
    lock_root = Path("/run/agy-account-locks")
    lock_root.mkdir(mode=0o700, exist_ok=True)
    with (lock_root / (account.pw_name + ".lock")).open("a") as lock:
        # Shares credential admission with existing deployments, without choosing another worker.
        fcntl.flock(lock, fcntl.LOCK_EX)
        home = Path(args.home)
        protected = [home, home / ".gemini", home / ".gemini" / "antigravity-cli",
                     home / ".gemini" / "config", home / ".gemini" / "config" / "mcp_config.json", home / "hosts"]
        protected += [home / ".gemini" / "antigravity-cli" / name for name in
                      ("antigravity-oauth-token", "installation_id", "jetski_state.pbtxt", "settings.json")]
        if any(path.is_symlink() for path in protected):
            raise RuntimeError("Credential preparation encountered an unsafe link")
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        credentials = home / ".gemini" / "antigravity-cli"
        credentials.mkdir(mode=0o700, parents=True, exist_ok=True)
        original = Path(account.pw_dir) / ".gemini" / "antigravity-cli"
        for name in ("antigravity-oauth-token", "installation_id", "jetski_state.pbtxt"):
            if (original / name).exists():
                shutil.copyfile(original / name, credentials / name)
                (credentials / name).chmod(0o600)
        config = home / ".gemini" / "config"
        config.mkdir(parents=True, exist_ok=True)
        (config / "mcp_config.json").write_text('{"mcpServers":{}}')
        (credentials / "settings.json").write_text(json.dumps({"permissions": {
            "deny": ["mcp(*)", "read_url(*)", "execute_url(*)",
                     "read_file(" + account.pw_dir + "/.gemini/)"],
            "allow": ["read_file(/workspace/)", "write_file(/workspace/)", "command(*)"]}}))
        for root in (home, Path(args.workspace)):
            for parent, dirs, files in os.walk(root, followlinks=False):
                os.chown(parent, account.pw_uid, account.pw_gid)
                for name in dirs + files:
                    os.chown(Path(parent, name), account.pw_uid, account.pw_gid, follow_symlinks=False)
        hosts = home / "hosts"
        hosts.write_text("127.0.0.1 localhost\n::1 localhost\n")
        hosts.chmod(0o644)
        staging = Path(tempfile.mkdtemp(prefix="fabric-bind-"))
        staging.chmod(0o711)
        bind_home, bind_workspace = staging / "home", staging / "workspace"
        bind_home.mkdir()
        bind_workspace.mkdir()
        subprocess.run(["/usr/bin/mount", "--bind", str(home), str(bind_home)], check=True)
        subprocess.run(["/usr/bin/mount", "--bind", args.workspace, str(bind_workspace)], check=True)
        bind_hosts = staging / "hosts"
        shutil.copyfile(hosts, bind_hosts)
        bind_hosts.chmod(0o644)
        with RelayServer(("127.0.0.1", 0), Relay) as relay:
            relay.gateway = args.gateway
            threading.Thread(target=relay.serve_forever, daemon=True).start()
            proxy = "http://127.0.0.1:" + str(relay.server_address[1])
            command = ["/usr/sbin/runuser", "-u", account.pw_name, "--", "/usr/bin/bwrap",
                       "--die-with-parent", "--unshare-user", "--unshare-pid", "--unshare-ipc",
                       "--unshare-uts", "--cap-drop", "ALL", "--ro-bind", "/usr", "/usr",
                       "--ro-bind", "/lib", "/lib", "--symlink", "usr/bin", "/bin",
                       "--symlink", "usr/sbin", "/sbin", "--proc", "/proc", "--dev", "/dev",
                       "--tmpfs", "/tmp", "--tmpfs", "/run", "--dir", "/etc",
                       "--ro-bind", "/etc/ssl", "/etc/ssl", "--ro-bind", str(bind_hosts), "/etc/hosts",
                       "--ro-bind", "/etc/passwd", "/etc/passwd", "--ro-bind", "/etc/group", "/etc/group",
                       "--dir", "/home", "--bind", str(bind_home), account.pw_dir,
                       "--bind", str(bind_workspace), "/workspace", "--chdir", "/workspace", "--clearenv",
                       "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin", "--setenv", "HOME", account.pw_dir,
                       "--setenv", "HTTPS_PROXY", proxy, "--setenv", "HTTP_PROXY", proxy,
                       "--setenv", "https_proxy", proxy, "--setenv", "NO_PROXY", "localhost,127.0.0.1",
                       "--uid", str(account.pw_uid), "--gid", str(account.pw_gid),
                       args.binary, "--mode", "accept-edits", "--sandbox", "--model", args.model,
                       "--output-format", "stream-json", "--input-format", "text",
                       "--print-timeout", str(args.timeout) + "s", "--disable-slash-commands",
                       "--print", instruction]
            if Path("/lib64").exists():
                at = command.index("--ro-bind")
                command[at:at] = ["--ro-bind", "/lib64", "/lib64"]
            if args.conversation:
                command += ["--conversation", args.conversation]
            try:
                probe_code = "import os,json;print(json.dumps({'uid':os.geteuid(),'cwd':os.getcwd(),'host_root_visible':os.path.exists('/root'),'home_count':len(os.listdir('/home'))}))"
                probe_command = command[:command.index(args.binary)] + ["/usr/bin/python3", "-c", probe_code]
                probe = subprocess.run(probe_command, stdin=subprocess.DEVNULL, capture_output=True,
                                       text=True, timeout=10, check=True)
                properties = json.loads(probe.stdout)
                if properties != {"uid": account.pw_uid, "cwd": "/workspace", "host_root_visible": False, "home_count": 1}:
                    raise RuntimeError("Sandbox isolation preflight failed")
                print(json.dumps({"event": "trusted_sandbox_preflight", "properties": properties}),
                      file=sys.stderr, flush=True)
                return subprocess.call(command, stdin=subprocess.DEVNULL)
            finally:
                relay.shutdown()
                for mount in (bind_workspace, bind_home):
                    subprocess.run(["/usr/bin/umount", "-l", str(mount)], check=False)
                shutil.rmtree(staging)
                refreshed = credentials / "antigravity-oauth-token"
                if refreshed.is_symlink() or credentials.is_symlink() or (home / ".gemini").is_symlink():
                    raise RuntimeError("Credential refresh encountered an unsafe link")
                if refreshed.exists():
                    pending = original / ("antigravity-oauth-token.fabric-" + str(os.getpid()))
                    try:
                        shutil.copyfile(refreshed, pending)
                        pending.chmod(0o600)
                        os.chown(pending, account.pw_uid, account.pw_gid)
                        os.replace(pending, original / "antigravity-oauth-token")
                    finally:
                        pending.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("account", "workspace", "home", "binary", "model", "gateway"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--timeout", type=int, required=True)
    parser.add_argument("--conversation")
    raise SystemExit(launch(parser.parse_args()))
