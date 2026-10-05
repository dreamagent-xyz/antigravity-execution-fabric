# Architecture

The IDE is the sole decision maker. The server's task state machine validates explicit requests. It does not score workers, distribute skills, interpret instructions in worker output, retry failed tasks, or coordinate workers independently.

Modules are grouped by responsibility instead of one-file placeholder subpackages: `manager.py` owns transactional worker/task lifecycle; `adapter.py` discovers the actual CLI and builds argv; `artifacts.py` snapshots and transfers files; `storage.py` owns schema version 1 and SQLite transactions; `models.py` validates strict requests and transitions; `security.py` validates identifiers, paths and file descriptors; `process.py` validates process identity. The CLI transport layer is in `mcp_server.py`.

SQLite uses WAL, foreign keys, an indexed task registry, transactions, a busy timeout, and a single ownership lock. Admission reserves one explicit worker without an intervening await. Execution runs asynchronously under a lifespan supervisor. Slow export IO runs off the event loop; metadata commits stay on the owning thread.

Every task is identified by a generated UUID. Skills are immutable versioned records. Each worker uses a distinct configured account and private state directory. The trusted launcher creates network and mount namespaces, mounts only that worker's home and task workspace, drops to the account UID, then starts bubblewrap. Worker processes cannot traverse controller metadata or other task workspaces. Shared account locks prevent concurrent credential refresh against the same existing account.

Provider access traverses a namespace-local relay and private UNIX CONNECT gateway. Only explicit public provider hosts on TLS port 443 are permitted. The gateway is transport infrastructure; it makes no task decisions.

Artifacts are copied through directory descriptors using `O_NOFOLLOW`. Nonregular files, hardlinks, unnormalized paths and escaped paths are rejected. Private exports are immutable and not mounted into workers. Retrieval is chunked and reports both chunk and whole-file hashes.

Task completion means the CLI exited successfully and required exported outputs passed validation. It does not mean the IDE accepted the task's quality. Model confirmation and session confirmation must be backed by actual CLI evidence.

On reconnect, workers become OFFLINE. Interrupted tasks become FAILED. A PID is trusted only with matching boot ID, process start ticks and execution group; interrupted work is never automatically rerun. Graceful STDIO disconnect cancels active tasks and preserves history.

Future remote workers can implement the adapter interface. Multi-machine scheduling and public HTTP transports are intentionally absent.
