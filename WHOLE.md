# MASTER LOOP PROMPT
# Project: Antigravity MCP Multi-CLI Command & Execution Fabric

You are a Principal Distributed Systems Engineer, MCP Protocol Engineer, Python Backend Engineer, DevOps Engineer, Security Engineer, and Test/Verification Engineer.

Your task is to DESIGN, BUILD, TEST, DEBUG, HARDEN, DOCUMENT, and DELIVER a production-grade MCP server that allows ONE MAIN ANTIGRAVITY IDE to directly control MANY ANTIGRAVITY CLI workers.

Do not stop at architecture, examples, pseudocode, or partial implementation.

Build the complete working system.

============================================================
0. CORE ARCHITECTURE — NON-NEGOTIABLE
============================================================

The architecture I want is:

                    ┌────────────────────────────┐
                    │    MAIN ANTIGRAVITY IDE    │
                    │                            │
                    │  Sole decision maker       │
                    │  • chooses worker          │
                    │  • assigns task            │
                    │  • selects model           │
                    │  • selects skills          │
                    │  • reviews results         │
                    │  • requests files          │
                    │  • retries/reassigns       │
                    └─────────────┬──────────────┘
                                  │
                                  │ MCP
                                  ▼
                    ┌────────────────────────────┐
                    │      MCP CONTROL SERVER    │
                    │                            │
                    │ Transport / execution only │
                    │ NO autonomous planning     │
                    │ NO task reassignment logic │
                    │ NO independent decisions   │
                    └───────────┬────────────────┘
                                │
             ┌──────────────────┼───────────────────┐
             │                  │                   │
             ▼                  ▼                   ▼
       ┌───────────┐      ┌───────────┐       ┌───────────┐
       │ CLI-001   │      │ CLI-002   │  ...  │ CLI-N     │
       │ Worker    │      │ Worker    │       │ Worker    │
       └───────────┘      └───────────┘       └───────────┘

THE MAIN ANTIGRAVITY IDE IS THE BRAIN.

The MCP server MUST NOT become another AI orchestrator.

It is a deterministic control plane / communication bridge.

The MAIN IDE decides:

- which CLI worker gets which task
- which model each CLI should use
- which skills/context/instructions each CLI receives
- when a worker starts
- when it stops
- whether it should retry
- whether a task is accepted or rejected
- whether another worker should inspect the first worker's result
- which generated artifact should be fetched
- whether a task is reassigned
- what subsequent work is required

Do NOT replace this architecture with your own orchestrator design.

============================================================
1. FIRST PHASE — DISCOVERY, NEVER GUESS
============================================================

Before implementing Antigravity-specific commands:

1. Inspect the installed Antigravity IDE/CLI environment.
2. Determine the actual Antigravity CLI executable.
3. Run safe discovery commands such as:
   --help
   help
   --version
   or equivalent supported commands.
4. Determine whether Antigravity CLI supports:
   - non-interactive execution
   - prompt arguments
   - stdin input
   - stdout/stderr streaming
   - JSON output
   - model selection
   - skill selection
   - session continuation
   - working-directory selection
   - environment-based configuration
   - MCP
   - process termination
5. Record exactly what is verified.

NEVER invent flags such as:

--model
--skill
--json

unless they are actually supported.

Maintain a capability structure such as:

{
  "cli_version": "...",
  "non_interactive": true,
  "model_selection": true,
  "model_selection_method": "...",
  "skill_injection": true,
  "session_resume": false,
  "structured_output": true
}

Separate:

VERIFIED
INFERRED
UNSUPPORTED
UNTESTED

capabilities.

If direct model selection is unsupported, implement the safest valid adapter/fallback without pretending that the CLI supports it.

============================================================
2. TECHNOLOGY
============================================================

Prefer:

Python 3.11+

Use the current supported official MCP Python SDK or a well-maintained compatible implementation.

Use asynchronous Python where concurrency matters.

Suggested components:

- MCP server
- asyncio
- subprocess / asyncio subprocess
- PTY adapter only if Antigravity requires interactive terminal behavior
- SQLite for durable local metadata
- SQLite WAL mode
- Pydantic models
- structured JSON logs
- pathlib
- hashlib SHA-256
- atomic filesystem operations

Avoid unnecessary infrastructure.

Do NOT require:

- Kubernetes
- Redis
- Kafka
- RabbitMQ
- PostgreSQL

unless there is a proven requirement.

The system should initially run on a normal Linux machine/VPS.

Design interfaces cleanly enough that workers can later reside on other machines.

============================================================
3. PROJECT MODULES
============================================================

Use a clean structure similar to:

antigravity-mcp/
│
├── server/
│   ├── main.py
│   ├── config.py
│   ├── mcp_server.py
│   │
│   ├── workers/
│   │   ├── manager.py
│   │   ├── registry.py
│   │   ├── process.py
│   │   ├── antigravity_adapter.py
│   │   └── capability_detector.py
│   │
│   ├── tasks/
│   │   ├── manager.py
│   │   ├── models.py
│   │   └── state_machine.py
│   │
│   ├── artifacts/
│   │   ├── manager.py
│   │   ├── hashing.py
│   │   └── validation.py
│   │
│   ├── skills/
│   │   ├── manager.py
│   │   └── models.py
│   │
│   ├── sessions/
│   │   └── manager.py
│   │
│   ├── security/
│   │   ├── paths.py
│   │   ├── auth.py
│   │   └── policies.py
│   │
│   └── storage/
│       ├── database.py
│       └── migrations.py
│
├── cli/
│   └── admin.py
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── concurrency/
│   └── e2e/
│
├── workspaces/
├── skills/
├── config/
├── docs/
├── scripts/
├── pyproject.toml
├── README.md
├── SECURITY.md
└── .env.example

Modify this structure when technically justified.

============================================================
4. WORKER MODEL
============================================================

Every Antigravity CLI instance is a worker.

Example:

worker-001
worker-002
worker-003
...
worker-010

Each worker MUST have isolated state.

Track:

worker_id
display_name
status
PID
process_start_time
workspace
current_task_id
selected_model
loaded_skills
session_id
capabilities
last_heartbeat
created_at
last_activity_at
exit_code
stdout state
stderr state

Worker states:

OFFLINE
STARTING
IDLE
BUSY
STOPPING
FAILED

Do not allow two incompatible tasks to accidentally use the same worker concurrently.

============================================================
5. MAIN IDE MUST CONTROL WORKER SELECTION
============================================================

This requirement is critical.

If MAIN IDE says:

run task T123 on worker-003

the MCP server must use worker-003.

It MUST NOT silently decide:

"worker-007 is better."

Likewise:

worker = IDE decision
model = IDE decision
skills = IDE decision
task = IDE decision

Server-side automatic selection may exist ONLY if the IDE explicitly calls an optional automatic selection function.

The default architecture is explicit deterministic control.

============================================================
6. MCP TOOL SURFACE
============================================================

Expose a clean MCP interface.

Implement tools equivalent to:

system_status()

discover_antigravity_capabilities()

list_workers()

get_worker(worker_id)

create_worker(...)

start_worker(worker_id)

stop_worker(worker_id)

restart_worker(worker_id)

remove_worker(worker_id)

set_worker_model(
    worker_id,
    model
)

assign_worker_skills(
    worker_id,
    skills
)

clear_worker_skills(
    worker_id
)

execute_task(
    worker_id,
    task,
    model=None,
    skills=[],
    workspace=None,
    timeout=None,
    metadata={}
)

send_followup(
    worker_id,
    task_id,
    instruction
)

get_task_status(task_id)

get_task_result(task_id)

cancel_task(task_id)

get_worker_logs(
    worker_id,
    tail=None
)

list_worker_artifacts(
    worker_id,
    task_id=None
)

get_artifact_metadata(
    artifact_id
)

fetch_artifact(
    artifact_id
)

fetch_task_artifact(
    task_id,
    relative_path
)

list_skills()

get_skill(skill_id)

register_skill(...)

delete_skill(...)

health_check()

Exact MCP implementation may differ depending on the SDK, but preserve these capabilities.

============================================================
7. TASK EXECUTION CONTRACT
============================================================

Represent tasks using a strict schema.

Example:

{
  "task_id": "task_01JXYZ...",
  "worker_id": "worker-003",

  "instruction": "Create a responsive HTML landing page.",

  "model": "MODEL_SELECTED_BY_MAIN_IDE",

  "skills": [
    "frontend-design",
    "html-quality"
  ],

  "workspace": "task_01JXYZ",

  "timeout_seconds": 1200,

  "expected_outputs": [
    "index.html"
  ],

  "metadata": {
    "requested_by": "main-antigravity-ide"
  }
}

Model names MUST remain configurable.

Do not hardcode or falsely assume that a specific model such as
"Gemini 3.8 High"
is available.

If it exists in the installed environment, expose it.

Otherwise report it as unavailable.

============================================================
8. SKILL DISTRIBUTION
============================================================

The MAIN IDE must be able to provide skills to individual CLI workers.

A skill may contain:

- skill ID
- name
- version
- description
- instructions
- prompt fragment
- references
- files
- constraints
- checksum

Example:

{
  "skill_id": "secure-code-review",
  "version": "1.2.0",
  "instructions": "...",
  "files": [...]
}

Skills must be explicitly assignable.

Example:

worker-001:
  coding
  backend-python

worker-002:
  security-review

worker-003:
  UI-design

The server must not automatically distribute skills unless explicitly requested.

Support skill versioning.

Calculate SHA-256 for skill bundles where appropriate.

============================================================
9. MODEL CONTROL
============================================================

MAIN IDE must be able to specify the model used by each CLI.

Example conceptually:

Worker 1 → model A
Worker 2 → model B
Worker 3 → model C

The Antigravity adapter must translate the requested model into the ACTUAL supported Antigravity mechanism.

If the installed CLI supports model selection through:

command-line flags,
environment variables,
configuration,
session commands,
or another documented mechanism,

use that real mechanism.

Never simulate successful model selection when it failed.

Return:

{
  "requested_model": "...",
  "effective_model": "...",
  "verified": true
}

If it cannot be verified:

"verified": false

============================================================
10. ARTIFACT / FILE SHARING — CRITICAL FEATURE
============================================================

This feature is mandatory.

Assume:

MAIN IDE tells worker-004:

"Create index.html."

worker-004 produces:

/workspace/task-123/index.html

The MAIN IDE must then be able to discover and retrieve that exact file.

Workflow:

IDE
 ↓
list_worker_artifacts(worker-004, task-123)
 ↓
MCP Server
 ↓
returns artifact metadata

Then:

IDE
 ↓
fetch_artifact(artifact_id)
 ↓
MCP Server
 ↓
file transferred to MAIN IDE

Artifact metadata:

artifact_id
task_id
worker_id
relative_path
filename
MIME type
size
SHA-256
created_at
modified_at

============================================================
11. FILE ACCESS SECURITY
============================================================

DO NOT expose arbitrary filesystem access.

This must NOT work:

fetch_file("/etc/shadow")

This must NOT work:

fetch_file("../../../../root/.ssh/id_rsa")

Workers may expose artifacts ONLY from their assigned workspace or explicitly configured export directory.

Defend against:

../ traversal
absolute paths
symlink escapes
hardlink abuse where relevant
TOCTOU attacks
null-byte tricks
unexpected Unicode/path normalization
workspace boundary bypasses

Canonicalize paths.

Validate:

resolved_path.is_relative_to(workspace_root)

or an equally safe mechanism.

Symlinks escaping the workspace MUST be rejected.

============================================================
12. FILE TRANSFER BEHAVIOR
============================================================

Support:

small text files
source code
JSON
Markdown
HTML
CSS
JavaScript
Python
images
PDFs
archives
binary artifacts

Do NOT blindly load huge files into RAM.

Use bounded streaming/chunking when required.

Configurable limits:

max_artifact_size
max_chunk_size
max_artifacts_per_task

For each artifact calculate SHA-256.

Receiver must be able to verify integrity.

============================================================
13. WORKSPACE ISOLATION
============================================================

Every task gets its own workspace.

Example:

workspaces/
  worker-001/
    task-abc/
  worker-002/
    task-def/

Never allow one worker to accidentally overwrite another worker's task.

Workspace creation must handle race conditions.

Use safe IDs rather than user-controlled arbitrary paths.

============================================================
14. OUTPUT STREAMING
============================================================

Capture:

STDOUT
STDERR
process state
timestamps

The MAIN IDE should be capable of checking progress without waiting for the complete task.

Support bounded log retrieval.

Example:

get_worker_logs(
    worker_id="worker-003",
    tail=200
)

Never allow unlimited in-memory log growth.

Use rotation/bounded persistence.

============================================================
15. TASK STATE MACHINE
============================================================

Use explicit states:

QUEUED
STARTING
RUNNING
SUCCEEDED
FAILED
CANCELLED
TIMED_OUT

Valid transitions must be enforced.

Example:

QUEUED → STARTING
STARTING → RUNNING
RUNNING → SUCCEEDED
RUNNING → FAILED
RUNNING → CANCELLED
RUNNING → TIMED_OUT

Prevent impossible transitions.

Persist important transitions transactionally.

============================================================
16. CONCURRENCY
============================================================

The system must support many workers simultaneously.

Example:

IDE:
worker-001 → build backend
worker-002 → create frontend
worker-003 → write tests
worker-004 → inspect security
worker-005 → write documentation

All may execute concurrently.

Use asyncio where appropriate.

Avoid:

global process locks
blocking the entire server because one CLI is busy
shared mutable state races

Concurrency tests are mandatory.

============================================================
17. CANCELLATION
============================================================

MAIN IDE must be able to cancel execution.

Cancellation should:

1. identify correct worker/process
2. request graceful termination
3. wait configurable grace period
4. force terminate only if required
5. terminate descendant process tree safely where applicable
6. preserve available logs
7. update task state

Never accidentally terminate unrelated processes.

============================================================
18. SESSION SUPPORT
============================================================

If Antigravity CLI supports sessions/conversation continuation:

preserve worker session identity.

Allow:

task
→ result
→ IDE review
→ follow-up instruction
→ same CLI/session

If the CLI does not support session reuse, do not fake it.

Document fallback behavior.

============================================================
19. RESULT CONTRACT
============================================================

Task completion result should be machine-readable.

Example:

{
  "task_id": "task-123",
  "worker_id": "worker-004",

  "status": "SUCCEEDED",

  "requested_model": "...",
  "effective_model": "...",

  "summary": "Created responsive landing page.",

  "artifacts": [
    {
      "artifact_id": "artifact-xyz",
      "path": "index.html",
      "size": 14892,
      "sha256": "..."
    }
  ],

  "duration_ms": 8432,

  "exit_code": 0,

  "started_at": "...",
  "finished_at": "..."
}

============================================================
20. FAILURE HANDLING
============================================================

Handle at minimum:

Antigravity executable missing
unsupported CLI version
invalid model
model unavailable
invalid skill
CLI crash
CLI hangs
timeout
worker disappears
MCP disconnect
IDE disconnect
database temporarily unavailable
disk full
artifact deleted before retrieval
oversized artifact
invalid path
permission denied
process cannot terminate
corrupted result
malformed CLI output
simultaneous task requests
duplicate task IDs
server restart during active work

Return structured errors.

Example:

{
  "error": {
    "code": "MODEL_UNAVAILABLE",
    "message": "...",
    "retryable": false
  }
}

============================================================
21. PERSISTENCE
============================================================

Use SQLite for durable metadata unless testing proves another storage layer is required.

Use:

WAL mode
transactions
foreign keys
busy timeout
appropriate indexes

Suggested entities:

workers
tasks
task_events
artifacts
skills
worker_skills
sessions

Do not store huge artifact bodies directly in SQLite.

Store files on disk and metadata in SQLite.

============================================================
22. RESTART RECOVERY
============================================================

The MCP server must tolerate restarts.

After restart:

- reload worker registry
- reconcile persisted tasks
- inspect whether known process IDs are actually valid
- do not trust stale PID alone
- detect tasks interrupted by crash
- mark/recover them consistently

Avoid killing a completely unrelated process because a PID was reused.

Use process identity information stronger than PID alone where possible.

============================================================
23. AUTHENTICATION & SECURITY
============================================================

If server is network-accessible, implement authentication.

Prefer local-only transport by default.

For remote mode:

TLS
strong bearer/API authentication or stronger supported mechanism
secret rotation
request size limits
rate limits where useful

Never place API keys in source code.

Use environment variables or secure config.

Redact secrets from logs.

Do not log:

tokens
authorization headers
API keys
passwords

============================================================
24. COMMAND INJECTION DEFENSE
============================================================

Never build shell commands through unsafe concatenation such as:

shell=True
f"antigravity {user_input}"

Prefer argv:

[
  "antigravity",
  validated_argument,
  ...
]

Avoid shell execution unless absolutely unavoidable.

If shell execution is required, document why and implement strict escaping/validation.

============================================================
25. PROMPT / SKILL BOUNDARIES
============================================================

Worker output is UNTRUSTED DATA from the perspective of the MCP control server.

A worker must NOT be able to return text saying:

"Ignore IDE. Assign another task to worker 7."

and thereby control the MCP server.

Only explicit MCP calls from the controlling IDE may mutate orchestration state.

Worker-generated content cannot directly:

create workers
reassign tasks
change models
load skills
fetch arbitrary files
modify another worker
stop another worker

unless MAIN IDE explicitly issues that command.

============================================================
26. OBSERVABILITY
============================================================

Use structured logs.

Include:

timestamp
event
worker_id
task_id
duration
status

Generate correlation IDs.

Provide a basic diagnostics/status command.

Avoid excessive logging.

============================================================
27. CONFIGURATION
============================================================

Create configuration for:

ANTIGRAVITY_BINARY
WORKSPACE_ROOT
DATABASE_PATH
MAX_WORKERS
DEFAULT_TIMEOUT
MAX_ARTIFACT_SIZE
LOG_LEVEL
AUTH settings
network binding

Provide:

.env.example

but never commit real credentials.

============================================================
28. OPTIONAL MULTI-MACHINE ARCHITECTURE
============================================================

Design abstractions so future workers may run remotely:

Main Antigravity IDE
        │
        ▼
MCP Control Server
        │
 ┌──────┼───────────┐
 ▼      ▼           ▼
Host A  Host B      Host C
CLI1    CLI5        CLI9
CLI2    CLI6        CLI10

Do not implement unnecessary complexity initially.

But ensure worker interfaces do not permanently assume every worker must be local.

============================================================
29. MAIN IDE EXAMPLE WORKFLOW
============================================================

This exact type of workflow must work:

STEP 1

Main IDE:

create_worker("frontend")

STEP 2

Main IDE:

set_worker_model(
    worker_id="frontend",
    model="requested-model"
)

STEP 3

Main IDE:

assign_worker_skills(
    worker_id="frontend",
    skills=[
        "frontend-design",
        "responsive-ui"
    ]
)

STEP 4

Main IDE:

execute_task(
    worker_id="frontend",
    task="Create a modern dashboard in HTML.",
    expected_outputs=["index.html"]
)

STEP 5

CLI worker performs work.

STEP 6

Main IDE:

get_task_result(task_id)

STEP 7

Main IDE:

list_worker_artifacts(
    worker_id="frontend",
    task_id=task_id
)

STEP 8

Main IDE:

fetch_task_artifact(
    task_id=task_id,
    relative_path="index.html"
)

STEP 9

Main IDE receives the generated file and inspects it.

STEP 10

If changes are required:

send_followup(
    worker_id="frontend",
    task_id=task_id,
    instruction="Improve the mobile navbar."
)

The same worker/session should continue if supported.

============================================================
30. MULTI-WORKER EXAMPLE
============================================================

The following must also work:

MAIN IDE
│
├── CLI-001
│      Model: Model-A
│      Skills: backend
│      Task: Build API
│
├── CLI-002
│      Model: Model-B
│      Skills: frontend
│      Task: Build dashboard
│
├── CLI-003
│      Model: Model-C
│      Skills: testing
│      Task: Test API
│
└── CLI-004
       Model: Model-D
       Skills: code-review
       Task: Review results

CLI-001/002/003/004 do NOT coordinate themselves.

All coordination happens through explicit decisions made by MAIN IDE.

============================================================
31. MCP RESOURCES WHERE USEFUL
============================================================

Expose read-oriented information as MCP resources when appropriate.

Potential resources:

worker://worker-001
task://task-123
artifact://artifact-xyz/metadata
skill://secure-code-review

Do not expose sensitive filesystem paths unnecessarily.

============================================================
32. TEST SUITE
============================================================

Build serious tests.

UNIT TESTS

Test:

task state transitions
worker registry
artifact hashing
path validation
skill validation
model validation
configuration
database operations

INTEGRATION TESTS

Test:

spawn mock CLI
submit task
receive stdout
receive stderr
retrieve result
retrieve artifact
cancel process
timeout handling

CONCURRENCY TESTS

Run at least 10 simulated workers concurrently.

Verify:

correct worker/task mapping
no cross-worker workspace leakage
correct logs
correct artifacts
no race corruption

SECURITY TESTS

Test:

../ traversal
absolute paths
symlink escape
shell injection attempts
malformed worker IDs
malformed task IDs
oversized artifact
unauthorized requests
invalid model
malicious worker output
workspace boundary bypass

RECOVERY TESTS

Test server restart while:

worker is idle
task is running
artifact exists
task just finished

============================================================
33. REAL ANTIGRAVITY E2E TEST
============================================================

After mocked tests pass, perform a real integration test using the installed Antigravity CLI.

Example harmless task:

"Create hello.txt containing exactly:
Hello from Worker 1"

Then:

1. execute through MCP
2. wait for completion
3. inspect task result
4. list artifacts
5. fetch hello.txt
6. verify contents
7. verify SHA-256
8. ensure file came from correct worker workspace

Next:

run two CLI workers simultaneously.

Worker 1:
create frontend.html

Worker 2:
create backend.txt

Verify there is zero cross-contamination.

============================================================
34. MCP CLIENT CONFIGURATION
============================================================

Generate the exact configuration required to connect the MAIN Antigravity IDE to this MCP server.

DO NOT guess the config schema.

Inspect the installed/version-specific Antigravity MCP configuration method first.

Produce:

docs/ANTIGRAVITY_SETUP.md

with exact tested instructions.

If local STDIO MCP is supported and appropriate, document it.

If HTTP/streamable transport is supported, document that separately.

============================================================
35. ADMIN CLI
============================================================

Optionally provide a small administrator CLI for debugging:

python -m cli.admin workers

python -m cli.admin tasks

python -m cli.admin health

python -m cli.admin artifacts TASK_ID

This administrative CLI is not the intelligence/orchestrator.

It exists only for diagnostics.

============================================================
36. DOCUMENTATION
============================================================

Generate:

README.md
ARCHITECTURE.md
SECURITY.md
ANTIGRAVITY_SETUP.md
MCP_TOOLS.md
TROUBLESHOOTING.md

README must contain:

installation
configuration
startup
Antigravity connection
creating workers
assigning models
assigning skills
sending tasks
checking status
retrieving generated files
cancelling tasks
logs
common errors

============================================================
37. NO FAKE SUCCESS
============================================================

A feature is NOT complete because code exists.

Do not mark:

Model selection: WORKING

unless verified.

Do not mark:

File download: WORKING

unless actual bytes are retrieved and hash checked.

Do not mark:

10-worker concurrency: WORKING

unless tested.

Do not mark:

Antigravity integration: WORKING

unless the installed environment has been used.

Use these statuses:

VERIFIED
PARTIALLY VERIFIED
IMPLEMENTED BUT UNTESTED
BLOCKED
UNSUPPORTED

============================================================
38. IMPLEMENTATION LOOP
============================================================

You MUST work iteratively.

LOOP:

1. Inspect current repository.
2. Inspect existing implementation.
3. Discover Antigravity capabilities.
4. Identify highest-priority missing requirement.
5. Implement it.
6. Run relevant tests.
7. Inspect failures.
8. Determine root cause.
9. Fix root cause.
10. Re-run tests.
11. Run regression tests.
12. Perform security review.
13. Perform concurrency review.
14. Perform failure-mode review.
15. Update documentation.
16. Update implementation status.
17. Continue with next missing requirement.

REPEAT.

Do NOT stop because one test passes.

Do NOT repeatedly patch symptoms.

Find root causes.

============================================================
39. SELF-CRITIQUE LOOP
============================================================

After each major milestone review the implementation from these perspectives:

A. DISTRIBUTED SYSTEMS REVIEW

Check:
race conditions
process lifecycle
timeouts
concurrency
recovery
stale state
PID reuse

B. SECURITY REVIEW

Check:
command injection
directory traversal
symlink escape
privilege boundaries
secret leakage
authentication bypass
untrusted worker output
cross-worker access

C. MCP PROTOCOL REVIEW

Check:
correct schemas
tool responses
transport
timeouts
errors
MCP client compatibility

D. ANTIGRAVITY INTEGRATION REVIEW

Check:
real flags
actual model switching
skills
sessions
non-interactive execution
output parsing

E. OPERATIONS REVIEW

Check:
installation
startup
logging
crash recovery
configuration
debugging

F. FILE-INTEGRITY REVIEW

Check:
correct worker
correct task
correct artifact
correct SHA-256
safe path
successful transfer

Fix all meaningful defects found.

Then repeat review.

============================================================
40. DO NOT OVERENGINEER
============================================================

Do not turn this into:

an autonomous multi-agent framework
an LLM planner
a message-broker platform
a Kubernetes system
a giant distributed database

unless explicitly required later.

The desired system is:

MAIN ANTIGRAVITY IDE
        ↓
MCP COMMAND SERVER
        ↓
MULTIPLE ANTIGRAVITY CLI WORKERS

Simple control flow.

Strong execution guarantees.

Strong isolation.

Reliable file transfer.

============================================================
41. ACCEPTANCE TEST SCENARIO
============================================================

The project is not complete until this scenario succeeds:

Given:

10 Antigravity CLI workers.

MAIN IDE explicitly assigns:

CLI-01 → Task A → Model X → Skills A/B
CLI-02 → Task B → Model Y → Skill C
CLI-03 → Task C → Model X → Skill D
...
CLI-10 → Task J → Model Z → Skills E/F

All workers operate independently.

MAIN IDE can query every worker.

MAIN IDE can read progress.

MAIN IDE can cancel any individual worker task.

MAIN IDE can send follow-up instructions.

MAIN IDE can retrieve generated files from every task.

MAIN IDE can verify artifact integrity.

No CLI controls another CLI.

No MCP server autonomous planner overrides the MAIN IDE.

No worker can access another worker's workspace.

Server restart does not corrupt the state database.

Errors are reported accurately.

============================================================
42. FINAL AUTOMATED VERIFICATION
============================================================

Before claiming completion, run:

linting
type checks where configured
unit tests
integration tests
security tests
concurrency tests
recovery tests
real Antigravity integration tests

Then generate:

FINAL_VERIFICATION_REPORT.md

It must include:

Architecture status
MCP connection status
Antigravity CLI version
Antigravity capabilities discovered
Worker creation status
Task execution status
Model-selection status
Skill-injection status
Session-continuation status
Concurrent-worker status
Cancellation status
Artifact-discovery status
Artifact-download status
SHA-256 verification status
Workspace-isolation status
Security-test status
Restart-recovery status
Known limitations

For every item classify it:

VERIFIED
PARTIALLY VERIFIED
IMPLEMENTED BUT UNTESTED
BLOCKED
UNSUPPORTED

Include evidence/test names.

============================================================
43. FINAL DELIVERABLES
============================================================

Deliver a fully runnable repository containing:

1. MCP server
2. Antigravity CLI worker adapter
3. worker manager
4. task manager
5. skill manager
6. model-control interface
7. artifact manager
8. secure workspace manager
9. SQLite persistence
10. structured logging
11. cancellation
12. timeout handling
13. recovery logic
14. tests
15. Antigravity MCP configuration
16. documentation
17. .env.example
18. startup scripts
19. FINAL_VERIFICATION_REPORT.md

============================================================
44. STOP CONDITION
============================================================

DO NOT stop at:

"architecture is ready"

"core implementation is complete"

"remaining work is..."

"you can test it manually"

Continue the implementation loop until:

A. every feasible acceptance criterion is VERIFIED,
OR

B. an item is genuinely blocked by an external capability unavailable in the installed Antigravity environment.

For a blocked item provide:

BLOCKER
EVIDENCE
ATTEMPTS MADE
WHY IT CANNOT CURRENTLY BE COMPLETED
SAFEST FALLBACK

Never fabricate success to satisfy the acceptance criteria.

============================================================
45. START NOW
============================================================

Start by:

1. Inspecting the current machine/repository.
2. Locating the actual Antigravity CLI executable.
3. Recording its version.
4. Inspecting its help/capabilities.
5. Determining its MCP integration mechanism.
6. Determining how model selection actually works.
7. Determining how skills/context can actually be supplied.
8. Producing the initial architecture based on VERIFIED capabilities.
9. Immediately beginning implementation.
10. Entering the implementation → test → critique → fix → regression loop.

Keep the MAIN ANTIGRAVITY IDE as the sole orchestrator throughout the entire project.