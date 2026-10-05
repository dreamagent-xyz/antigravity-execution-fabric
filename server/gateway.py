"""Provider-only TLS CONNECT gateway for network-isolated CLI workers."""
import ipaddress
import json
import os
import select
import socket
import socketserver
import sys
from pathlib import Path


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(10)
        try:
            first = self.rfile.readline(4097)
            if len(first) > 4096:
                raise ValueError("Oversized request")
            method, authority, version = first.decode("ascii").strip().split(" ")
            host, port = authority.rsplit(":", 1)
            if method != "CONNECT" or version != "HTTP/1.1" or port != "443" or host not in self.server.hosts:
                raise ValueError("Provider not authorized")
            print(json.dumps({"event": "provider_connect", "host": host}), file=sys.stderr, flush=True)
            count = 0
            while True:
                line = self.rfile.readline(4097)
                count += len(line)
                if not line or count > 16384:
                    raise ValueError("Invalid headers")
                if line in (b"\r\n", b"\n"):
                    break
            addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            if not addresses or any(not ipaddress.ip_address(entry[4][0]).is_global for entry in addresses):
                raise ValueError("Provider resolved to a nonpublic address")
            address = next((entry[4] for entry in addresses if entry[0] == socket.AF_INET), addresses[0][4])
            with socket.create_connection((address[0], 443), timeout=20) as upstream:
                self.wfile.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                self.wfile.flush()
                peers = [self.connection, upstream]
                while True:
                    ready, _, _ = select.select(peers, [], [], 900)
                    if not ready:
                        return
                    for source in ready:
                        data = source.recv(65536)
                        if not data:
                            return
                        (upstream if source is self.connection else self.connection).sendall(data)
        except (ValueError, OSError) as exc:
            print(json.dumps({"event": "provider_connection_failed", "reason": type(exc).__name__}), file=sys.stderr, flush=True)
            try:
                self.wfile.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
            except OSError:
                pass


class Gateway(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


if __name__ == "__main__":
    root = Path(os.environ.get("FABRIC_ROOT", "./private")).absolute()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / "provider.sock"
    hosts = json.loads(os.environ.get("FABRIC_PROVIDER_HOSTS", "[]"))
    if not hosts:
        raise SystemExit("Configure an explicit provider hostname allowlist")
    path.unlink(missing_ok=True)
    with Gateway(str(path), Handler) as gateway:
        path.chmod(0o600)
        gateway.hosts = set(hosts)
        gateway.serve_forever()
