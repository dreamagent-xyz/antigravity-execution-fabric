# Final verification report

Date: 2026-10-05. Linux VPS Python 3.14.4, Antigravity CLI 1.2.16, official MCP Python SDK 2.3.0, Pydantic 2.13.5. Windows CLI configuration was inspected with version 1.2.17.

The repository contains a runnable deterministic execution bridge. The main IDE chooses every worker, model, skill, task, review, follow-up and retry. **42 automated tests passed. Ten real CLI workers also passed exact-content, worker-mapping and SHA-256 verification through STDIO MCP.**

## Feature verification

| Feature | Status | Evidence |
|---|---|---|
| Explicit IDE-controlled architecture | VERIFIED | `test_worker_output_cannot_orchestrate`, `test_ten_workers_concurrently`; no runtime planner or reassignment routine |
| Installed CLI discovery | VERIFIED | Actual `--version`, `--help`, `models`, and `mcp add --help` commands |
| MCP tool schemas and protocol | VERIFIED | `test_real_mcp_protocol_with_mock_cli`; real STDIO E2E; Windows SSH initialization and 27 listed tools |
| Client configuration parsing | VERIFIED | Installed CLI `mcp add --type stdio` in an isolated temporary home; `mcpServers` schema confirmed |
| Windows client registration | VERIFIED | Windows CLI `mcp list` reports `execution-fabric` enabled; existing config preserved |
| Worker creation and lifecycle | VERIFIED | Ten real account profiles; `test_explicit_worker_lifecycle`, `test_removal_releases_profile_but_preserves_history` |
| Task admission and state transitions | VERIFIED | `test_state_machine`, `test_busy_worker_rejects_second_task`, real task records |
| Actual CLI execution | VERIFIED | Ten concurrent file tasks all SUCCEEDED with independently retrieved exact bytes |
| Explicit model selection | VERIFIED | CLI initialization matched `gemini-3.8-flash-high` and `gemini-3.8-flash-medium` on completed tasks; `gemini-3.8-flash-low` observed before an explicit cancellation |
| Invalid model rejection | VERIFIED | `test_models_skills_and_profile_boundaries`; catalog validation precedes launch |
| Versioned skill injection | VERIFIED | Ten explicit skill assignments and checksums; real context-only challenge produced the marker supplied solely by its assigned skill |
| Session continuation | VERIFIED | Real `--conversation` follow-up emitted the same conversation ID; updated bytes and SHA-256 passed |
| Ten-worker concurrency | VERIFIED | `test_ten_workers_concurrently` and ten simultaneously submitted real CLI tasks |
| Cancellation | VERIFIED | `test_cancel_one_does_not_cancel_other`, `test_immediate_cancel_before_process_start`, real CLI task CANCELLED |
| Hard deadline | VERIFIED | `test_timeout`; real CLI task TIMED_OUT at its explicit deadline |
| Artifact discovery and task ownership | VERIFIED | Actual exported file metadata; incorrect worker/task pairing rejected |
| Text and binary transfer | VERIFIED | Real file fetches; `test_chunked_binary_integrity` transfers 256 KiB in verified 8 KiB chunks |
| SHA-256 integrity | VERIFIED | All ten real files, real follow-up, per-chunk and whole binary-file hashes |
| Immutable exports | VERIFIED | `test_export_snapshot_does_not_follow_source_changes` |
| Size and count bounds | VERIFIED | File, aggregate export and transfer limits exercised; bounded candidate enumeration in source |
| Path and link defenses | VERIFIED | `test_reject_unsafe_paths`, `test_reject_malformed_ids`, `test_links_rejected`, descriptor-based opens |
| Worker workspace isolation | VERIFIED | Real sandbox preflight executes before the CLI; non-root UID, only its own home, `/workspace` cwd and hidden host `/root`; independent real task probe also passed |
| Untrusted output boundary | VERIFIED | No worker output is interpreted as orchestration instructions; malicious-output test creates no additional worker/task |
| SQLite persistence and owner lock | VERIFIED | `test_server_owner_lock`, `test_restart_preserves_finished_artifacts`, integrity checks after real execution |
| Running-task crash recovery | VERIFIED | `test_real_controller_crash_recovers_running_process`: controller killed during real mock-process execution, restart reconciles state and terminates the recorded process |
| PID reuse safety | VERIFIED | `test_recovery_marks_interrupted_task_and_ignores_stale_pid` preserves an unrelated process |
| Missing CLI diagnostics | VERIFIED | `test_missing_cli_keeps_diagnostics_available` preserves MCP diagnostics and reports unhealthy CLI state |
| Secret-pattern redaction | VERIFIED | Plain and JSON credential-field tests, including values with spaces; private logs never included in the public repository |
| Lint and automated regression | VERIFIED | Ruff passes; `pytest -q`: 42 passed |
| Main IDE GUI interaction | BLOCKED | No running Antigravity GUI or native-app control surface was available in this session. Its configuration and authenticated transport were verified independently. |
| Public HTTP MCP mode | UNSUPPORTED | This release supports STDIO and authenticated SSH STDIO. No public unauthenticated MCP listener exists. |
| Multiple remote worker machines | UNSUPPORTED | Local worker adapter only; future adapters can implement the same boundary. |

## Measured evidence

[Sanitized real verification evidence](docs/evidence/real-verification.json) records the ten task IDs, selected/effective models, skill checksums, durations and byte/hash checks. It also records the skill challenge, session follow-up, isolation properties, alternate-model selection, cancellation and deadline results. Raw CLI logs, OAuth credentials, private workspace paths and account mappings stay on the VPS and are excluded from Git.

![One recorded ten-worker verification run](docs/images/worker-durations.svg)

The chart shows one test run's wall-clock duration, including startup, provider execution and export. It is not a throughput guarantee or general benchmark.

## GUI blocker and safest fallback

**Blocker:** Interactive Antigravity IDE GUI verification was unavailable. **Evidence:** process inspection found no running Antigravity GUI, and the available computer-control surface does not support native applications. **Attempts:** verified the official configuration schema, tested it with the installed CLI, installed the Windows entry, confirmed the entry is enabled, pinned the VPS SSH host key, and completed a Windows SSH MCP handshake, tool listing and health check. **Why it cannot be completed here:** those checks do not establish a GUI refresh or a GUI-originated task. **Safest fallback:** use the installed configuration when the IDE is opened; the underlying authenticated MCP connection already works. No GUI success is fabricated.

## Operational limits

- One trusted controller owns a database at a time. A second controller fails closed; reconnecting requires releasing the first.
- Disconnect cancels active work. Reconnect reconciles history and leaves workers OFFLINE until the IDE explicitly starts them.
- Follow-ups use a new task workspace seeded from immutable prior exports while continuing the same observed CLI conversation.
- Required artifacts and CLI completion are execution evidence. The IDE must still review quality and decide acceptance.
- Provider quotas, authentication, outages and safety decisions remain external constraints. The bridge reports failures and does not silently switch models, rewrite safeguards or retry.
- Provider-only networking intentionally excludes arbitrary package downloads, browser destinations and internet research. Configure broader connectivity only through a separately reviewed policy.
- Recognized secret patterns are redacted; arbitrary semantic secrets cannot be guaranteed absent. This is a trusted-owner deployment, not a multi-tenant service or protection against an intentionally credential-stealing task from its owner.
- The suite exercises failure paths but is not an exhaustive filesystem-exhaustion, long-duration load or penetration test. Static type checking is not configured; strict request schemas and executed tests are used.
- The tests required by the supplied project prompt are included. Credentials, deployment-specific addresses, private keys, customer outputs, state databases and raw runtime logs are excluded.
