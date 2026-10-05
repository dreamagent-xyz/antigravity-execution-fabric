# Troubleshooting

| Code or symptom | Meaning and explicit action |
|---|---|
| `SERVER_ALREADY_RUNNING` | Another STDIO controller owns this database. Close it before reconnecting; do not run two controllers against one store. |
| `CLI_MISSING` | Confirm `ANTIGRAVITY_BINARY` and executable permissions. |
| `UNSUPPORTED_CLI` | Installed help lacks a required verified flag. Inspect capability evidence before modifying the adapter. |
| `MODEL_UNAVAILABLE` | Refresh the catalog and explicitly select an available model. |
| `WORKER_NOT_IDLE` | Start an offline worker or wait/cancel its current task. |
| `PROFILE_UNAVAILABLE` | Configure that exact worker's authenticated account mapping. |
| `ISOLATION_REQUIRED` | Configure the trusted launcher; execution fails closed without it. |
| `EXECUTION_FAILED` | Inspect task errors and bounded logs. Missing files cannot be replaced by the model's description. |
| `TIMEOUT` | The explicit deadline expired, including account-lock wait. The IDE decides whether to retry. |
| Provider quota/authentication failure | Repair the external account or explicitly choose another available model. The bridge does not silently switch accounts/models. |
| `SESSION_NOT_VERIFIED` | Conversation resume has not been confirmed. Submit a new explicit task with the required context as the safe fallback. |
| `INVALID_PATH`, `UNSAFE_FILE` | Export only normalized relative paths and regular files with one link. |
| `SERVER_RESTART` | Interrupted task history was reconciled. Review logs and explicitly decide whether to submit again. |

The server's STDOUT is reserved for MCP JSON-RPC. Do not add shell banners or debug prints to the SSH STDIO startup command. The provider gateway has a private UNIX socket and requires a verified public-host allowlist.

Evidence and credentials stay under the ignored private directory. Back it up with restricted access. Public repository copies must exclude execution logs, state databases, session homes and generated customer outputs.
