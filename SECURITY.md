# Security

The controlling IDE is trusted and privileged. Workers and their output are untrusted. Only explicit MCP calls can change worker assignments, models, skills or task state. Worker prose is never executed as control instructions.

The supported deployment uses local STDIO or authenticated SSH STDIO. No network-accessible MCP HTTP endpoint is enabled. A future HTTP deployment must add TLS, authentication, input/rate limits and audited authorization before exposing it.

Root is required only for trusted namespace and credential preparation. Bubblewrap workers run under their own configured account UID, with capabilities dropped, separate process/network/mount isolation, a generated task workspace and private home. The controller database, exports, host SSH files and other workers' directories are not mounted. A provider-only UNIX gateway mediates outgoing model requests. Worker shell commands may execute inside that sandbox; arbitrary internet research/build downloads are not enabled in this release. The CLI has access to its own provider credentials to authenticate, so prompts must come from the trusted IDE owner. This release does not claim protection against an intentionally credential-stealing task submitted by that owner.

Artifact lookup never accepts absolute paths. It rejects traversal, NUL/control characters, backslashes, compatibility-normalization changes, symlinks and multiply linked files. Directory-FD opens prevent parent-path swaps. Export copies are hashed and immutable. Configurable chunk/file/count bounds prevent unbounded file transfer allocation.

Logs are bounded and redact recognized credential patterns. Avoid putting secrets into task instructions or generated artifacts; semantic secrets without recognizable patterns cannot be reliably redacted. Logs, session state, artifacts and deployment configuration remain private and are excluded from Git.

Process cancellation validates PID, boot ID, start ticks and process group. Recovery never trusts PID alone and never retries work. There is one controller owner per database.

Do not grant untrusted users write permission to the project source, launcher, profile mapping, provider allowlist or private directory. The initial deployment is for one trusted IDE owner, not a shared multi-tenant service. Security test coverage is recorded in the verification report; it is not a comprehensive penetration-test assurance.
