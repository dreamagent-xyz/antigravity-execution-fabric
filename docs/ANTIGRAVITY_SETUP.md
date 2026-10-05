# Connect Antigravity

The installed CLI discovery confirmed `agy mcp add`, `--type stdio`, and `--type http`. Flags precede the server name. The documented configuration schema uses `mcpServers`; CLI global configuration resides in `~/.gemini/config/mcp_config.json`, and workspace configuration in `.agents/mcp_config.json`.

For an installation on the same Linux host:

```bash
agy mcp add --type stdio execution-fabric /YOUR/INSTALLATION/.venv/bin/python /YOUR/INSTALLATION/scripts/serve_stdio.py
agy mcp list
```

For an IDE on another machine, configure an SSH alias using a private key stored outside this repository. Verify its host key and test noninteractive authentication first. Example configuration:

```json
{
  "mcpServers": {
    "execution-fabric": {
      "command": "ssh",
      "args": [
        "-T", "-o", "BatchMode=yes", "YOUR_VPS_SSH_ALIAS",
        "/YOUR/INSTALLATION/.venv/bin/python",
        "/YOUR/INSTALLATION/scripts/serve_stdio.py"
      ]
    }
  }
}
```

Use Antigravity's MCP server configuration UI to add this entry. Do not put passwords, private keys, or provider tokens into MCP JSON. The controlling identity has full control of the registered workers, so use a trusted IDE account and a dedicated SSH command restriction where appropriate.

The implementation deployment uses a dedicated SSH key restricted to the fixed STDIO startup command, disabled forwarding/PTY access, and a pinned server host key. Windows OpenSSH was tested with MCP initialization, all 27 tool schemas, and `health_check`. A temporary CLI configuration test also confirmed `mcpServers` parsing through the installed `agy mcp add`; the Windows CLI lists the installed entry as enabled. These checks verify the transport and configuration, not clicks inside an IDE GUI.

The SDK STDIO connection is tested independently of a GUI connection. The actual installed IDE GUI must be available to verify its UI configuration; the final report states whether that step was possible. This project does not enable an HTTP server. SSH supplies encrypted authenticated remote transport.

Primary references: [Antigravity MCP](https://antigravity.google/docs/mcp), [CLI MCP](https://www.antigravity.google/docs/cli/mcp/), [official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).
