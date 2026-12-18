# IncidentIQ: Learn the Project from A to Z

Welcome. This guide teaches the IncidentIQ project in plain language. You do not need to understand every file before you can run it. Read one section at a time, try the small exercises, and return to the function catalog when a name is unfamiliar.

## 1. What IncidentIQ does

IncidentIQ is a practice incident-response system. It can create a small failure in a payment-service simulator, collect evidence, compare that evidence with old runbooks and incidents, prepare a report, and pause for a person to approve or reject a proposed action. Its only built-in repair changes the local demo release. It does not repair a real payment service.

The simplest mental picture is:

```mermaid
flowchart LR
  U[You in the dashboard] --> API[FastAPI web API]
  API --> DB[Incident record and audit history]
  API --> G[LangGraph investigation]
  G --> P[Choose specialist tasks]
  P --> S[Logs, database, Git, monitoring]
  G --> K[Search runbooks and old incidents]
  S --> R[Evidence-based report]
  K --> R
  R --> H[Wait for a human decision]
  H -->|Approved| A[Allowed local demo action]
  A --> V[Check health and roll back if needed]
```

The main investigation can use local Python tools without an LLM key. You can optionally run Google ADK specialists, ask the LiteLLM assistant questions, use remote A2A agents, export traces to Langfuse, or connect a GitHub repository. The final report builder correlates returned evidence with code; an LLM does not get permission to execute repairs.

## 2. A few words you will see often

| Word | Beginner meaning |
| --- | --- |
| API | A set of URLs that another program can call. The dashboard calls the API. |
| Endpoint | One API address, such as `POST /incidents`. |
| Request and response | The question sent to an endpoint and the data it sends back. |
| JSON | A common text format for structured data, similar to a form with named fields. |
| Validation | Checking that incoming data has allowed names, types, and sizes before using it. |
| Database session | A temporary connection used to read or change database rows. |
| Connection pool | A small group of reusable database connections. A pool can run out if every connection is busy. |
| Log | A timestamped record of something the service did. |
| Request ID | A label used to find all log records for one web request. |
| Tool | A named, limited function an agent may call to collect evidence. In this project the investigation tools are read-only. |
| LLM | A language model. It can understand and write text, but its answers still need evidence checks. |
| Function calling | A model asks the application to run a named tool with structured arguments. The application validates the arguments and runs the tool. |
| MCP | Model Context Protocol: a standard way for an AI client to discover and call tools exposed by a server. |
| A2A | Agent-to-Agent: a protocol for one separately running agent to ask another agent to do a task. |
| RAG | Retrieval-Augmented Generation: find relevant documents, then give their content to an answer or analysis step. |
| Embedding | A list of numbers representing text so similar text can be found by meaning. |
| Vector database | A database designed to search those number lists. This project uses Qdrant. |
| LangGraph | A library for expressing a workflow as named steps and transitions. It can save its place and pause for approval. |
| Checkpoint | A saved copy of a workflow's progress, so it can resume after a pause or restart. |
| SSE | Server-Sent Events: a web connection that lets the server send progress updates to the dashboard. |
| Idempotency key | A request label that helps ensure retrying one repair request does not perform the repair twice. |
| Prometheus | A service that stores numeric time-series measurements, such as request latency. |
| JWT | A signed login token the browser sends with protected API requests. |
| Docker Compose | A way to start the API, database, cache, vector database, and monitoring services together. |

## 3. The folders and files

### Main Python application

| File | What it does |
| --- | --- |
| [`main.py`](../main.py) | Creates the FastAPI application, adds middleware and routes, simulates payments, serves health and database endpoints, and serves the built dashboard. Start the API from here. |
| [`database.py`](../database.py) | Reads database settings, builds the PostgreSQL connection pool, creates a small demo table, opens and closes sessions, and reports pool health. |
| [`incident_simulator.py`](../incident_simulator.py) | Provides controlled demo failures such as payment overload, a slow query, a faulty release, and an artificial dependency timeout. |
| [`logging_config.py`](../logging_config.py) | Produces JSON logs, attaches request/correlation IDs, masks common secrets, and rotates log files. |
| [`metrics.py`](../metrics.py) | Defines Prometheus counters, gauges, and histograms for HTTP requests, simulations, and database-pool use. |
| [`investigation_tools.py`](../investigation_tools.py) | Implements the framework-independent, validated, read-only evidence tools used by the workflow, MCP, ADK, and LLM assistant. |
| [`planning.py`](../planning.py) | Produces a validated list of specialist tasks. It uses simple local rules by default and can optionally ask an LLM. |
| [`workflow.py`](../workflow.py) | Defines the LangGraph investigation: specialist evidence, historical search, root-cause report, decision step, and human approval pause. |
| [`decision_agent.py`](../decision_agent.py) | Scores the risk of proposed actions and states that human review is required. It does not execute an action. |
| [`incident_api.py`](../incident_api.py) | Implements incident creation, background investigation, progress streaming, approval/rejection, reports, and the remediation request route. |
| [`incident_store.py`](../incident_store.py) | Saves incidents, audit events, workflow data, and remediation idempotency records in SQLite. |
| [`remediation.py`](../remediation.py) | Contains the fixed local action allowlist, before/after health checks, and rollback behavior. |
| [`security.py`](../security.py) | Handles optional JWT authentication, passwords, user roles, and a small per-process request limiter. |
| [`auth_api.py`](../auth_api.py) | Provides the `/auth/token` login endpoint used by the dashboard. |
| [`ai_api.py`](../ai_api.py) | Provides endpoints for the LLM assistant and direct ADK specialist runs. |
| [`llm_assistant.py`](../llm_assistant.py) | Runs a read-only tool-calling conversation through LiteLLM, with limits, retries, fallback models, and usage estimates. |
| [`incident_simulator.py`](../incident_simulator.py) | Also has a command-line mode for listing or running simulator scenarios against a running API. |
| [`cache.py`](../cache.py) | Caches JSON values in Redis when available, otherwise uses a small in-process cache. Embeddings use this cache. |
| [`resilience.py`](../resilience.py) | Provides bounded retries and a circuit breaker for calls that can fail or time out. |
| [`observability.py`](../observability.py) | Records local traces and optionally exports spans to Langfuse. Trace records are designed to omit prompts and incident text. |
| [`evaluation.py`](../evaluation.py) | Scores investigation reports against a labeled dataset and can optionally ask a second LLM to judge evidence support. |
| [`platform_api.py`](../platform_api.py) | Exposes knowledge ingestion/search, evaluation, and observability endpoints. |
| [`mcp_client.py`](../mcp_client.py) | Example MCP client that discovers a server's tools/resources/prompts and can call one tool. |
| [`a2a_server.py`](../a2a_server.py) | Starts one independent read-only specialist agent as an A2A server. |
| [`adk_agents.py`](../adk_agents.py) | Builds Google ADK log, database, GitHub, and monitoring agents and their MCP tool connections. |
| [`verify_fix.py`](../verify_fix.py) | Small check that creates concurrent payment requests and verifies the in-memory pool recovers. |
| [`verify_db_pool.py`](../verify_db_pool.py) | Manual check for a real PostgreSQL connection, a committed probe, pool exhaustion, and recovery. |
| [`setup_local_postgres.sql`](../setup_local_postgres.sql) | SQL commands for preparing a local PostgreSQL user/database for the earlier database-pooling lessons. Review the file before running it. |

### Knowledge, examples, and tests

| File or folder | What it does |
| --- | --- |
| [`knowledge_base.py`](../knowledge_base.py) | Loads documents, removes common secrets, splits text into chunks, creates embeddings, writes to Qdrant, and returns hybrid search results with citations. |
| [`knowledge/runbooks/`](../knowledge/runbooks/) | Three example runbooks: payment latency, database-pool exhaustion, and deployment regression. They are sample knowledge for retrieval. |
| [`evaluation.py`](../evaluation.py) | Evaluation code; see above. |
| [`evaluation/dataset.json`](../evaluation/dataset.json) | Small labeled examples with expected causes, agents, and citations. The evaluator compares actual reports with these labels. |
| [`test_lab.py`](../test_lab.py) | Tests the original payment simulator, request logging, ID propagation, sensitive-data masking, and log rotation. |
| [`test_database.py`](../test_database.py) | Optional real-PostgreSQL pool test. It is skipped when a database is not configured. |
| [`test_phase_5_7.py`](../test_phase_5_7.py) | Tests incident APIs, evaluation API, RAG redaction/chunking, and the ADK dispatch boundary. |
| [`Architecture/mermaid-diagram.png`](../Architecture/mermaid-diagram.png) | A rendered architecture picture included with the project. The editable text diagram is in `docs/ARCHITECTURE.md`. |

### MCP servers

| File | What it does |
| --- | --- |
| [`mcp_servers/__init__.py`](../mcp_servers/__init__.py) | Marks `mcp_servers` as a Python package so Python can run its modules. |
| [`mcp_servers/common.py`](../mcp_servers/common.py) | Shared command-line launcher; selects STDIO or Streamable HTTP transport. |
| [`mcp_servers/logs.py`](../mcp_servers/logs.py) | Exposes log search and error counts as MCP tools, plus a recent-error resource and log-analysis prompt. |
| [`mcp_servers/database.py`](../mcp_servers/database.py) | Exposes database metrics and slow queries as MCP tools, plus a pool resource and database-analysis prompt. |
| [`mcp_servers/monitoring.py`](../mcp_servers/monitoring.py) | Exposes service health and latency measurements as MCP tools, plus a latency resource and monitoring prompt. |

### Frontend

| File | What it does |
| --- | --- |
| [`frontend/src/App.tsx`](../frontend/src/App.tsx) | Main React dashboard: login, incident list and detail, live progress, evidence/report display, approval, remediation, and observability. |
| [`frontend/src/main.tsx`](../frontend/src/main.tsx) | Finds the HTML root element and starts the React app. |
| [`frontend/src/styles.css`](../frontend/src/styles.css) | Colors, layout, buttons, forms, tables, responsive behavior, and dashboard styling. |
| [`frontend/index.html`](../frontend/index.html) | Browser page into which the React app is mounted. |
| [`frontend/package.json`](../frontend/package.json) | Frontend package list and scripts such as `npm run dev` and `npm run build`. |
| [`frontend/tsconfig.json`](../frontend/tsconfig.json) | TypeScript compiler settings. TypeScript checks types before the production build. |
| [`frontend/vite.config.ts`](../frontend/vite.config.ts) | Vite development server settings, including API proxying to FastAPI. |

### Runtime, monitoring, and delivery files

| File | What it does |
| --- | --- |
| [`.env.example`](../.env.example) | Example environment-variable names. Copy it only if you do not already have a `.env`; never commit real keys/passwords. |
| [`.gitignore`](../.gitignore) | Keeps local secrets, virtual environments, logs, build output, and runtime data out of Git. |
| [`.dockerignore`](../.dockerignore) | Keeps local secrets, Git data, caches, and other unneeded files out of Docker build context. |
| [`requirements.txt`](../requirements.txt) | Python libraries for the API, database, AI/agent frameworks, MCP/A2A, RAG, and monitoring. |
| [`Dockerfile`](../Dockerfile) | Builds the React UI in a Node stage, installs Python dependencies, and packages the API plus static UI. |
| [`compose.yaml`](../compose.yaml) | Starts the API, PostgreSQL, Redis, Qdrant, Prometheus, Grafana, and optional Caddy together. |
| [`monitoring/prometheus.yml`](../monitoring/prometheus.yml) | Tells Prometheus where to scrape application metrics. |
| [`monitoring/grafana/provisioning/datasources/prometheus.yml`](../monitoring/grafana/provisioning/datasources/prometheus.yml) | Connects Grafana to Prometheus automatically. |
| [`monitoring/grafana/provisioning/dashboards/dashboards.yml`](../monitoring/grafana/provisioning/dashboards/dashboards.yml) | Tells Grafana where to load the included dashboard. |
| [`monitoring/grafana/dashboards/incidentiq-health.json`](../monitoring/grafana/dashboards/incidentiq-health.json) | Dashboard panels for request rate, errors, latency, and database pool behavior. |
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | GitHub Actions workflow that installs Python dependencies, runs tests, builds React, builds Docker, and publishes an image on main/master pushes. |
| [`.github/workflows/deploy-aws.yml`](../.github/workflows/deploy-aws.yml) | Manually started GitHub Actions workflow that asks AWS Systems Manager to update the configured EC2 host. |
| [`deploy/aws/README.md`](../deploy/aws/README.md) | Human-readable AWS setup steps and cost/security notes. |
| [`deploy/aws/Caddyfile`](../deploy/aws/Caddyfile) | Reverse-proxy configuration for sending HTTPS web traffic to the API container. |
| [`deploy/aws/terraform/main.tf`](../deploy/aws/terraform/main.tf) | Terraform description of the EC2 host, role, network rules, and instance profile. It describes infrastructure; it does not create it until applied. |
| [`deploy/aws/terraform/variables.tf`](../deploy/aws/terraform/variables.tf) | Inputs such as region, VPC, subnet, repository, and host size. |
| [`deploy/aws/terraform/terraform.tfvars.example`](../deploy/aws/terraform/terraform.tfvars.example) | Example values for Terraform inputs; replace them locally before planning. |
| [`deploy/aws/terraform/user_data.sh.tftpl`](../deploy/aws/terraform/user_data.sh.tftpl) | First-boot script that installs Docker and clones the configured repository on EC2. |
| [`README.md`](../README.md) | Main project overview and the earlier day-by-day learning plan. |
| [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) | System diagram, request lifecycle, and where each kind of data is stored. |
| [`docs/LEARNING_GUIDE.md`](LEARNING_GUIDE.md) | Hands-on guide for Days 21–30. This `Learn.md` expands that guide into a file/function tutor. |
| [`docs/INTERVIEW_PREP.md`](INTERVIEW_PREP.md) | Portfolio summary and questions you can practice answering. |
| [`docs/Learn.md`](Learn.md) | This beginner-friendly map of the files, functions, request flow, and study exercises. |

Some folders such as `logs/`, `state/`, `frontend/dist/`, and `__pycache__/` are generated while the project runs or builds. They are data/output, not source code to study first. Your `.env` is local settings and may contain secrets; keep it private.

## 4. How the code is divided

Think of the project as five layers:

1. **The demo service** in `main.py`, `database.py`, and `incident_simulator.py` creates measurable success/failure examples.
2. **The evidence tools** in `investigation_tools.py` read logs, PostgreSQL, GitHub/local Git, and Prometheus. Tools validate their input and return a consistent `{ok, tool, data, error}` result.
3. **The agent workflow** in `planning.py`, `adk_agents.py`, and `workflow.py` chooses specialists, gathers evidence, retrieves old knowledge, and prepares a report.
4. **The application layer** in `incident_api.py`, `incident_store.py`, `security.py`, and `platform_api.py` accepts requests, saves progress, controls access, and streams updates.
5. **The user/runtime layer** in `frontend/`, `compose.yaml`, `Dockerfile`, and `monitoring/` displays the work and runs the supporting services.

Important distinction: the tools that read evidence are deliberately separate from the remediation action. A report may recommend an action, but it cannot execute it. A human approval and a second explicit action request are required.

## 5. Function-by-function tutor

An underscore at the start of a function name (for example `_split_text`) usually means “internal helper.” It is still useful to learn, but other files should generally use the public function without the underscore. `async def` means the function can wait for network/database work without blocking the whole web server. A class groups related data and behavior.

### `main.py` — the web application and payment example

- `Payment` checks the order ID and positive integer amount on a payment request.
- `PoolHoldRequest` checks how long the database-pool demonstration may hold a connection.
- `ProbeRequest` checks the label of a sample database row.
- `DemoPool.acquire()` reserves one of two in-memory payment slots, or returns `False` if both are busy. `DemoPool.release()` frees a slot.
- `request_logging_middleware()` runs around each HTTP request. It creates or accepts request/correlation IDs, measures duration, logs the result, and adds the IDs to response headers.
- `health()` answers “is the process up?” without checking dependencies.
- `readiness()` reports process readiness and which cache mode is active.
- `database_health_endpoint()` runs a small database health query and returns pool details.
- `hold_database_connection()` deliberately keeps a PostgreSQL connection busy for a short time. It demonstrates pool saturation; it is not an ordinary payment path.
- `create_database_probe()` inserts a sample row and logs its ID.
- `list_database_probes()` reads recent sample rows.
- `pay()` validates a payment, reserves a demo slot, sleeps briefly to make concurrency visible, and releases the slot in a `finally` block. When `SIMULATED_RELEASE` is `demo-bad-release`, it intentionally returns an HTTP 500.
- `recover_workflows()` asks the incident API to restart any investigation records that were active when the app started.

The `FastAPI` object named `app` is the object Uvicorn serves. The router registrations near the top connect functions from other files to URLs.

### `database.py` — PostgreSQL and its connection pool

- `_build_database_url()` reads `DATABASE_URL` or assembles a PostgreSQL address from `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT`.
- `Base` is the SQLAlchemy parent class for database table definitions.
- `ConnectionProbe` describes the small `connection_probes` table.
- `_pool_fields()` reads the current pool size, checked-out connections, and overflow use.
- `database_pool_status()` adds the configured wait timeout to that snapshot.
- `_raise_pool_timeout()` writes a clear log entry and returns an HTTP 503 for a pool wait timeout.
- `_raise_database_error()` logs a database failure and returns an HTTP 503.
- `initialize_database()` creates the demo table once, guarded so two requests do not initialize it at the same time.
- `get_db()` is a FastAPI dependency. It opens a session for one request, commits on success, rolls back on error, and always closes it.
- `database_health()` runs `SELECT 1`; a simple query that checks whether PostgreSQL answers.
- `run_slow_database_query()` runs a bounded `pg_sleep` and then closes its session. The simulator uses this to create a measurable delay.

### `logging_config.py` — readable and safer logs

- `_normalized_key()` removes punctuation and case differences from a field name so `api-key` and `api_key` can be treated alike.
- `_mask_text()` hides values written as `password=...`, `token: ...`, or `Bearer ...` inside strings.
- `mask_sensitive_data()` walks dictionaries and lists and masks secret/PII fields recursively.
- `normalize_request_id()` accepts only a short safe set of printable characters.
- `RequestContextFilter.filter()` copies the current request and correlation IDs into each Python log record.
- `JsonFormatter.format()` turns one log record into one JSON line and applies masking.
- `configure_logging()` sets the log level, console output, log directory, and rotating log file. It closes old handlers before reinstalling them.
- `log_event()` is the small helper the rest of the app uses to write a named event with fields.
- `request_id_context` and `correlation_id_context` are context variables. They keep IDs attached to logs for the active async request.

### `metrics.py` — numbers Prometheus can collect

- `HTTP_REQUESTS` counts requests by route and status.
- `HTTP_REQUEST_DURATION` measures how long each route takes.
- `HTTP_REQUESTS_IN_PROGRESS` counts requests currently being handled.
- `INCIDENT_SIMULATIONS` counts simulator runs by scenario and outcome.
- `_pool_value()`, `_pool_capacity()`, and `_pool_utilization()` turn the SQLAlchemy pool snapshot into metric values.
- The database gauges expose pool size, maximum overflow, capacity, connections checked out, and utilization.
- `record_simulation()` increments the counter after a simulator scenario finishes.
- `metrics_app` is the small Prometheus endpoint mounted by `main.py`.

### `investigation_tools.py` — evidence tools shared by agents

Every tool is read-only. Its Pydantic input class restricts which arguments are allowed and their sizes. A tool result uses the same general shape: `ok` tells whether it worked; `tool` names it; `data` contains evidence; `error` explains a failure.

**Input models and registry:**

- `_InputModel` rejects extra fields the tool does not recognize.
- `SearchLogsInput` defines filters for text, level, event, IDs, service, time, and result count.
- `ErrorCountInput` defines a time window and service for counting failures.
- `EmptyInput` represents a tool with no arguments.
- `SlowQueriesInput`, `RecentCommitsInput`, `CommitChangesInput`, `DeploymentMetadataInput`, `ServiceHealthInput`, and `LatencyMetricsInput` validate their named tool inputs.
- `ToolSpec` connects a public tool name and description to its input model and Python handler.
- `_result()` makes the standard success/error response dictionary.

**Log helpers:**

- `_log_paths()` finds the current and rotated log files.
- `_iter_log_records()` safely reads JSON lines and ignores malformed/unreadable lines.
- `_parse_timestamp()` accepts the log timestamp formats and normalizes them to UTC.
- `_as_utc()` converts an optional datetime argument to UTC.
- `_search_logs()` applies the requested filters, sorts newest first, and returns matching log records plus counts.
- `_get_error_count()` counts `ERROR` events and HTTP 500+ responses in a time window, grouped by event name.

**Database helpers:**

- `_database_session()` creates a SQLAlchemy session if PostgreSQL is configured.
- `_get_database_metrics()` reads pool use and PostgreSQL connection/transaction statistics. If PostgreSQL is missing or fails, it returns the part it could collect and an error.
- `_redact_sql()` removes SQL comments and replaces string/number literals, so query inspection does not expose values.
- `_get_slow_queries()` reads currently running PostgreSQL statements above a duration threshold and returns redacted SQL.

**GitHub and change helpers:**

- `_github_repository()` validates the optional `owner/repository` setting.
- `_github_client()` creates a short-timeout read-only HTTP client and adds the GitHub token if one is configured.
- `_get_recent_commits()` reads commits from the GitHub API when a repository is configured, or from local Git otherwise.
- `_get_commit_changes()` returns changed file names and line counts, not patch contents.
- `_get_deployment_metadata()` reads recent GitHub deployment records when a repository is configured.

**Service/monitoring helpers:**

- `_get_service_health()` reports whether the local process and configured PostgreSQL are available, plus the in-process simulated release and pool status.
- `_get_latency_metrics()` asks Prometheus for request rate, error rate, P95/P99 latency, and pool utilization samples over a time window.

**Agent-facing tool catalog:**

- `_model_schema()` converts a Pydantic model into a JSON schema.
- `openai_tool_definitions()` turns the safe tool registry into the schema format expected by an LLM function-calling API.
- `execute_tool()` checks the name, validates arguments, calls only a registered handler, and converts failures into the standard result format.
- `search_logs()`, `get_error_count()`, `get_database_metrics()`, `get_slow_queries()`, `get_recent_commits()`, `get_commit_changes()`, `get_deployment_metadata()`, `get_service_health()`, and `get_latency_metrics()` are convenient direct wrappers around `execute_tool()`.

### `planning.py` — deciding which evidence to gather

- `InvestigationPlan` is a validated plan with incident ID, service, selected specialists, priority, explanation, and source.
- `_PlanSelection` is the smaller model response shape used if an LLM is asked to choose tasks.
- `_validation_data()` returns a Pydantic JSON schema across supported Pydantic versions.
- `_validate()` converts a dictionary into a validated Pydantic object.
- `_rules_plan()` selects specialists using service, words in the description, and priority. It is the default and needs no model key.
- `plan_investigation()` optionally asks LiteLLM for a structured plan, validates that only allowed agents were selected, and falls back to `_rules_plan()` on failure.

### `workflow.py` — the investigation graph

The workflow state is a dictionary. A graph node reads some state, does one job, and returns fields to update. The graph runs evidence specialists in parallel, joins their evidence, searches historical knowledge, builds a report, and pauses at human approval.

- `EvidenceItem`, `RootCauseHypothesis`, `RecommendedAction`, and `InvestigationReport` describe validated evidence, possible causes, actions, and the report sent to the dashboard.
- `InvestigationState` describes the fields passed between graph nodes.
- `_dump_model()` converts a Pydantic object into a normal dictionary for storage.
- `_incident_time_bounds()` parses an incident start time and creates a UTC search interval.
- `_invoke_local_tools()` runs the relevant read-only tool set for one specialist: logs, database, GitHub, or monitoring.
- `_remote_rpc_url()` checks that an A2A agent card advertises an endpoint on the expected configured host.
- `_rpc_message()` builds a user message for the A2A JSON-RPC request.
- `_extract_a2a_output()` pulls JSON evidence text out of an A2A response/task artifact.
- `_dispatch_a2a()` discovers the remote agent, sends a bounded task, waits for a result, and converts its evidence.
- `_dispatch_adk()` runs one local Google ADK specialist using its read-only MCP tools. It keeps the final structured finding, not the raw stream of tool events.
- `_specialist_node()` first checks whether the planner selected the agent. If not, it marks it skipped. If selected, it calls configured A2A, ADK, or local tools with a timeout and records status/duration.
- `_peak_sample()` finds the highest usable numeric metric sample and its timestamp.
- `_timestamp_key()` safely converts an event time into a sortable number.
- `_summarize_evidence()` groups errors, affected request IDs, pool exhaustion, slow queries, metrics, commits, deployment records, citations, limitations, and competing causes. It avoids treating a correlation as proof.
- `_langgraph_components()` imports the LangGraph classes only when needed and gives a useful missing-dependency error.
- `_build_graph()` defines the graph and its nested nodes:
  - `planner_node()` creates the task plan and timeline entry.
  - `logs_node()`, `database_node()`, `github_node()`, and `monitoring_node()` call `_specialist_node()` for their area.
  - `knowledge_node()` seeds runbooks/history and searches Qdrant for similar evidence.
  - `root_cause_node()` turns state evidence into the report.
  - `decision_node()` adds risk classification and marks the report as waiting for review.
  - `approval_node()` pauses using a LangGraph interrupt; when resumed it records approve/reject details.
- `_open_graph()` opens either the SQLite checkpointer or optional PostgreSQL checkpointer.
- `_checkpoint_context_id()` creates the stable thread ID used to find an incident's saved graph state.
- `run_investigation()` runs graph steps, streams progress to the API callback, and returns the saved state and any approval interrupt.
- `resume_investigation()` resumes the saved checkpoint with the human decision.

### `incident_store.py` and `incident_api.py` — saving and serving work

`incident_store.py` functions:

- `_database_path()` chooses the SQLite file path and creates its parent directory.
- `_connect()` opens SQLite and sets row/timeout behavior.
- `_connection()` wraps a SQLite transaction and always closes the connection.
- `_now()` returns the current UTC time.
- `_decode()` turns a database row into a dictionary and decodes stored JSON fields.
- `_ensure_schema()` creates incident, audit, and remediation tables if they do not exist.
- `create_incident()` creates an incident and its initial audit event.
- `get_incident()` loads one incident; `list_incidents()` loads recent incidents.
- `update_incident()` updates status and only replaces plan/report/timeline fields when values were provided.
- `add_audit_event()` appends a history record; `audit_events()` reads those records after an optional cursor.
- `transition_status()` makes a status change only when the current status is one of the expected values. This helps prevent duplicate workers.
- `active_incidents()` finds queued/investigating work at app startup.
- `claim_remediation()` reserves an idempotency key; `finish_remediation()` stores its final status and result.

`incident_api.py` endpoints and helpers:

- `IncidentCreate`, `ApprovalRequest`, and `RemediationRequest` validate API request bodies.
- `_get_or_404()` loads an incident or returns HTTP 404.
- `create_incident()` validates service/ID/time and writes a new incident.
- `list_incidents()` returns a limited list; `get_incident()` returns one record plus audit history.
- `_run_investigation_background()` runs the graph outside the initial create request. Its nested `persist_progress()` saves timeline updates and audit entries. It saves the final report and tries to ingest it into the knowledge base.
- `recover_pending_investigations()` schedules saved active incidents when the API starts.
- `investigate_incident()` atomically queues a newly created incident and returns HTTP 202.
- `_resolve_approval()` resumes the saved graph with approve/reject and stores the result.
- `approve_incident()` and `reject_incident()` are role-protected decision endpoints.
- `stream_incident()` checks the incident and returns SSE updates. Its nested `events()` repeatedly sends new audit events and state snapshots until the run reaches a stopping state or the browser disconnects.
- `remediate_incident()` requires an approved incident, a reported allowlisted action, explicit acknowledgement, and an idempotency key. It stores the outcome and marks a successful incident resolved.
- `get_incident_report()` returns the report after one exists.

### `incident_simulator.py` — controlled failure scenarios

- `ScenarioSettings` restricts timing values so a demo cannot request unbounded waits.
- `_record()` increments a metric and writes a structured simulation log.
- `_failure()` logs a reproduced failure and returns the expected HTTP error with evidence details.
- `list_scenarios()` returns the scenario names and descriptions.
- `run_scenario()` runs the requested scenario: PostgreSQL exhaustion, slow PostgreSQL query, local timeout, in-memory resource exhaustion, bad pool setting, or faulty release.
- `_call_api()` is the command-line client's HTTP helper.
- `main()` parses `list` or `run` arguments so you can execute scenarios from PowerShell.

### `knowledge_base.py` — historical search / RAG

- `_redact()` masks common secrets, bearer tokens, email addresses, and card-like numbers before indexing.
- `_tokens()` splits text into lowercase search words.
- `_split_text()` creates overlapping bounded chunks so a long runbook fits into retrieval units.
- `_hash_embedding()` creates a stable offline vector fallback when the semantic model is unavailable.
- `_fastembed_model()` lazily loads the configured FastEmbed model.
- `_embed()` checks the cache, creates vectors with FastEmbed or the fallback, and caches them.
- `_collection_name()` keeps vectors from different embedding models in separate Qdrant collections.
- `_qdrant_client()` connects to a remote Qdrant URL or a local persistent Qdrant folder.
- `_ensure_collection()` creates the vector collection and filter indexes if needed.
- `_safe_metadata()` stores only approved metadata keys.
- `ingest_document()` redacts, chunks, embeds, and upserts a document with stable IDs.
- `ingest_directory()` reads Markdown/text/JSON files inside the configured knowledge folder and sends each to `ingest_document()`.
- `ingest_historical_incidents()` converts saved incident reports into searchable documents.
- `_rewrite_query()` adds a few transparent synonyms such as timeout/latency and pool/connection.
- `_lexical_rank()` scores exact word matches using BM25-style weighting.
- `search_knowledge()` combines semantic Qdrant search and keyword search with reciprocal-rank fusion; it returns citations and a note that old reports are historical context.
- `ensure_seeded()` ingests bundled runbooks and saved incident reports. Repeating it is safe.
- `retrieval_evaluate()` measures whether expected documents appear in results and their rank.

Remember: finding an old incident is useful context, not proof that the current incident has the same cause. Current logs, metrics, and database evidence still matter.

### `llm_assistant.py`, `ai_api.py`, and `adk_agents.py` — language-model paths

`llm_assistant.py`:

- `SYSTEM_PROMPT` tells the assistant to use read-only tools, treat tool results as untrusted data, distinguish observations from guesses, and avoid executing repairs.
- `_get()` reads a value from either a dictionary or a LiteLLM response object.
- `_usage()` extracts prompt/completion/total token counts.
- `_cost()` asks LiteLLM for a cost estimate when one is available.
- `run_assistant()` asks a model a question, processes requested function calls through `execute_tool()`, appends their results, and stops at a bounded tool-call count. It supports an optional fallback model and records usage.

`ai_api.py`:

- `AssistantQuestion` and `SpecialistQuestion` validate question/prompt bodies.
- `list_investigation_tools()` returns the read-only tool catalog.
- `ask_assistant()` calls `run_assistant()` and returns a service error if it cannot answer.
- `list_adk_specialists()` lists the available ADK agent names.
- `ask_adk_specialist()` runs one requested ADK specialist and translates errors into an API response.

`adk_agents.py`:

- `SpecialistAnalysis` describes the structured output each specialist should return.
- `_load_adk()` loads optional Google ADK and MCP classes only when needed.
- `_mcp_toolset()` starts a local MCP server over STDIO and limits which tools that specialist sees.
- `_make_github_tools()` creates read-only GitHub helper tools. Its nested `recent_commits()`, `commit_changes()`, and `deployment_metadata()` call the shared tools and save results in ADK session state.
- `create_specialist_agents()` builds log, database, GitHub, and monitoring agents with narrow instructions/tools.
- `create_adk_workflows()` demonstrates a parallel group, a sequential group, and a loop with a maximum iteration count.
- `_run_adk_agent_impl()` creates/reuses an in-memory or database-backed session and runs the agent while collecting events.
- Its nested `run_with_session_service()` finds or creates the session, makes the runner/message, and collects the response.
- `run_adk_agent()` wraps the run in a metadata-only trace.
- `run_specialist()` validates the specialist name and runs that named agent.

`workflow.py` uses ADK specialists only when configured with `INCIDENTIQ_SPECIALIST_BACKEND=adk`; the local tool backend is the default. A configured A2A address for a specialist takes precedence.

### MCP and A2A modules

`mcp_servers/common.py`:

- `run()` parses server options and starts either STDIO (local process) or Streamable HTTP transport.

`mcp_servers/logs.py`:

- `search_logs()` and `get_error_count()` expose the shared log tools.
- `recent_errors_resource()` exposes a snapshot resource.
- `investigate_logs()` formats a prompt that warns the agent to treat log content as data.

`mcp_servers/database.py`:

- `get_database_metrics()` and `get_slow_queries()` expose the shared database tools.
- `database_pool_resource()` exposes a pool snapshot.
- `investigate_database()` formats a database-analysis prompt.

`mcp_servers/monitoring.py`:

- `get_service_health()` and `get_latency_metrics()` expose shared health/Prometheus tools.
- `latency_resource()` exposes a recent metric snapshot.
- `investigate_monitoring()` formats a metric-analysis prompt.

`mcp_client.py`:

- `_connection()` connects to one MCP server using STDIO or Streamable HTTP.
- `discover_and_call()` initializes the session, lists tools/resources/prompts, and optionally calls one discovered tool.
- `main()` parses the command-line arguments and prints the discovery/result JSON.

`a2a_server.py`:

- `AGENTS` describes each independent specialist and its port.
- `_read_only_investigation()` chooses and runs tools based on the specialist name.
- `create_agent_app()` makes the A2A agent card, task handler, and JSON-RPC routes. Its nested `InvestigationExecutor.execute()` runs evidence collection and publishes an artifact; `cancel()` rejects cancellation after work begins.
- `main()` chooses one specialist and starts its Uvicorn server.

MCP shares tools with a client. A2A sends a task to another agent that runs as a separate service. They solve different sharing problems.

### `security.py` and `auth_api.py` — login and roles

- `auth_enabled()` checks whether authentication is switched on.
- `_users()` parses the configured user dictionary.
- `_secret()` validates the JWT signing secret.
- `issue_token()` signs a short-lived JWT.
- `authenticate()` checks a password hash when auth is enabled. For local learning mode, any non-empty username/password receives a local admin token.
- `get_current_user()` reads the bearer token and returns the user/role.
- `require_roles()` creates a FastAPI dependency for endpoints that need a specific role. Its nested `dependency()` rejects unauthorized roles.
- `RateLimitMiddleware.__init__()` sets local limits; `dispatch()` counts requests and returns 429 when the per-process limit is exceeded.
- `AuthenticationMiddleware.dispatch()` applies the bearer-token check to protected paths while leaving login/docs/static assets public.
- Running `security.py` directly asks for a password twice and prints an Argon2 password hash for optional authenticated setup.
- `LoginRequest` validates a username/password body; `login()` returns a JWT if `authenticate()` succeeds.

Local learning mode is intentionally permissive. Do not expose it as a public production service. The rate limiter is per process; it is not a shared multi-server limiter.

### `remediation.py`, `decision_agent.py`, and `resilience.py`

`remediation.py`:

- `_release()` reads the simulator release label.
- `_set_release()` allows only `stable` or `demo-bad-release` values.
- `_health_snapshot()` records process, database, pool, and release state.
- `_restore_demo_release()` switches from the known bad demo release to stable.
- `execute_approved_action()` checks the allowlist, captures before state, runs the action, retries health checks, and restores the old release if verification fails.

`decision_agent.py`:

- `DecisionProposal` is the structured risk/approval result.
- `assess_decision()` classifies the highest proposed risk and explains that a person must review the evidence.

`resilience.py`:

- `CircuitOpenError` means a dependency has failed too many times and is temporarily blocked.
- `CircuitBreaker.before_call()` blocks calls during its cooldown; `success()` resets its error count; `failure()` increments the count and may open the breaker.
- `retry_async()` retries a safe async operation with timeouts and increasing delays.
- `breaker_snapshot()` returns breaker status for the observability page.

### `cache.py` and `observability.py`

`cache.py`:

- `_redis_client()` creates/reuses a Redis connection when `REDIS_URL` exists.
- `get_json()` reads a cached object from Redis or the local TTL cache.
- `set_json()` writes an object with a time-to-live.
- `cache_backend()` tells the dashboard which cache is active.

`observability.py`:

- `_trace_path()` chooses the local JSONL trace file.
- `_write()` appends a trace record without letting logging failures crash the main work.
- `_client()` lazily creates a Langfuse client if both keys are configured.
- `SpanRecord.update()` accepts bounded scalar metadata only.
- `observe()` is a context manager. Use `with observe("operation")` around work; it records duration, success/error, and metadata locally and optionally sends a span to Langfuse.
- `recent_traces()` reads a bounded list of trace records.
- `trace_summary()` calculates counts, errors, token usage, cost estimate, and median duration.

### `evaluation.py` and the platform endpoints

- `load_dataset()` reads the labeled JSON cases.
- `_contains_terms()` checks whether expected words appear in a candidate explanation.
- `_report_text()` extracts the root-cause sentence from a report.
- `evaluate_predictions()` compares reports/plans/citations with expected labels and computes accuracy, completion, retrieval, faithfulness, safety, and latency metrics.
- `llm_judge()` optionally asks a second model if a diagnosis is supported by listed evidence; its result does not override the deterministic score.
- `evaluate_saved_incidents()` loads stored incidents and scores them against the dataset.
- `EvaluationScoreRequest` validates submitted predictions.
- `ingest_knowledge()` ingests runbooks and incident history (admin role).
- `search_knowledge_endpoint()` validates query filters and calls Qdrant retrieval.
- `get_evaluation_dataset()` returns labeled cases.
- `evaluate_retrieval()` measures document retrieval quality.
- `score_evaluation()` scores submitted reports.
- `run_evaluation()` scores saved reports.
- `get_observability_summary()` combines traces, cache, and circuit-breaker state.
- `get_observability_traces()` returns recent trace records.

The targets in the dataset/response are goals to measure, not results the project claims to have achieved.

### Test and verification functions

- `verify_fix.verify()` sends three concurrent payments, expects two to succeed and one to fail from the demo pool limit, then confirms the pool is usable again.
- `verify_db_pool.verify_database_pool()` checks real PostgreSQL health, commits a probe, creates a three-request connection burst, and confirms the pool recovers.
- `LabTests.test_payment_failure_and_recovery()` checks the payment overload and cleanup behavior.
- `LabTests.test_health()` checks the simple health endpoint.
- `LabTests.test_database_endpoint_explains_missing_local_configuration()` checks the helpful error response when PostgreSQL is not configured; it skips when a database is configured.
- `LoggingMiddlewareTests.test_request_ids_json_logs_and_sensitive_data_masking()` checks IDs, JSON logs, and masking.
- `LoggingMiddlewareTests.test_missing_ids_are_generated()` checks automatic request/correlation IDs.
- `LoggingRotationTests.test_json_rotation_and_log_level_filtering()` checks rotating files and log-level behavior.
- `PostgreSQLPoolTests.test_real_sessions_transactions_and_pool_recovery()` is the database-dependent transaction and pool-recovery test.
- `ProductionLayerApiTests.test_incident_create_list_and_audit()` checks incident persistence and its audit entry.
- `ProductionLayerApiTests.test_incident_validation_rejects_unregistered_service()` checks invalid service rejection.
- `ProductionLayerApiTests.test_evaluation_dataset_and_score_api()` checks evaluation endpoints.
- `KnowledgeSafetyTests.test_redacts_secret_email_and_card_like_values()` checks document redaction.
- `KnowledgeSafetyTests.test_chunking_respects_configured_bound()` checks that text chunks stay within the requested size.
- `AdkDispatchTests.test_dispatch_adk_returns_structured_finding_without_event_payloads()` checks that ADK dispatch retains the final finding without copying raw tool events into report evidence.

## 6. One incident from click to report

Follow this sequence when you want to understand where the data goes:

1. **Create:** the dashboard sends `POST /incidents`. `IncidentCreate` validates the body. `incident_api.create_incident()` calls `incident_store.create_incident()`.
2. **Queue:** clicking **Start investigation** sends `POST /incidents/{id}/investigate`. The status changes from `created` to `queued`, and the API responds quickly with HTTP 202.
3. **Plan:** the background task calls `workflow.run_investigation()`. The planner selects a list of agent names.
4. **Gather:** selected specialist nodes call local tools, ADK/MCP tools, or a configured A2A agent. The local tools read JSON logs, PostgreSQL, Git, and Prometheus.
5. **Retrieve history:** `knowledge_node` ingests bundled runbooks/history if needed, then uses embeddings and keyword matching to find relevant documents in Qdrant.
6. **Report:** `_summarize_evidence()` groups facts, builds evidence references, notes missing data and contradictions, and prepares possible causes. Historical documents are cited as context, not treated as current proof.
7. **Pause:** the decision node classifies risk. The approval node saves a checkpoint and waits for a reviewer.
8. **Show progress:** the backend appends timeline/audit events. The browser receives them over SSE and updates the incident panel.
9. **Decide:** approve/reject resumes the saved graph. Approval alone does not execute an action.
10. **Repair demo:** a separate request must name the action, be idempotent, and acknowledge the local change. The remediation code checks health and can roll back.
11. **Remember:** completed reports are stored and can later be indexed as historical incident documents.

Useful endpoint map:

| Endpoint | What it is for |
| --- | --- |
| `GET /health` | Check that the API process answers. |
| `GET /health/ready` | Check API readiness/cache mode. |
| `GET /docs` | Interactive API browser for trying endpoints. |
| `POST /simulator/run/{scenario}` | Create a controlled demo symptom. |
| `POST /incidents` | Create an incident record. |
| `POST /incidents/{id}/investigate` | Queue its background graph. |
| `GET /incidents/{id}/stream` | Receive live audit/timeline events. |
| `POST /incidents/{id}/approve` or `/reject` | Resume the graph with a human decision. |
| `GET /incidents/{id}/report` | Read the saved report. |
| `POST /incidents/{id}/remediate` | Run an explicitly approved, allowlisted demo action. |
| `GET /knowledge/search?query=...` | Search runbooks and old incidents. |
| `GET /observability/summary` | Read trace/cost/latency summaries. |
| `POST /ai/chat` | Ask the optional LiteLLM tool-calling assistant. |

The incident status is a small state machine:

```text
created → queued → investigating → awaiting_approval → approved → resolved
                                               └──────→ rejected
```

`failed` is used if the investigation cannot finish. A resolved incident has passed the approved demo action and its verification. A rejected incident records a human decision without running a repair.

## 7. How to run and practice

### Full local stack with Docker Compose

1. Open Docker Desktop and wait until the engine is running.
2. In PowerShell, go to the project folder:

   ```powershell
   Set-Location C:\Users\hp\Desktop\Proj\IncidentIQ_AI
   ```

3. Keep your existing `.env`. Do not overwrite it. Make sure it has a non-empty `DB_PASSWORD`.
4. Check settings and start the stack:

   ```powershell
   docker compose config --quiet
   docker compose up --build -d
   docker compose ps
   ```

5. Open `http://localhost:8000`. The local default has auth disabled, so enter any non-empty username and password. Use `/docs` for the interactive endpoints.
6. Watch API logs with `docker compose logs -f api`; press Ctrl+C to stop watching.
7. Stop the services with `docker compose down`. The named volumes keep data.

The dashboard is built inside the Dockerfile. You do not need Node installed to use this mode. First build may download images, packages, and the embedding model.

### Beginner demo: faulty release

1. In `/docs`, run `POST /simulator/run/{scenario}` with `scenario=faulty_deployment`. Its HTTP 500 is intentional: the simulator marks the in-process release as faulty.
2. In the dashboard, click **New incident**. Choose HIGH priority and describe that payment requests began returning 500s after a release.
3. Select the incident and click **Start investigation**.
4. Wait for the timeline and report. Read the cause, evidence, citations, and limitations.
5. Approve or reject. If the report recommends `restore_demo_release`, approval lets you click **Execute approved action**.
6. Confirm that the health check passes and the incident becomes resolved.

### Optional AI features

The local tools, rule-based planner, and report correlation do not need provider keys. To run the model-backed ADK specialist path, set `GOOGLE_API_KEY` and `INCIDENTIQ_SPECIALIST_BACKEND=adk` in `.env`. To use LiteLLM assistant/planner calls, also set `GEMINI_API_KEY` or `GROQ_API_KEY`; set `INCIDENTIQ_USE_LLM_PLANNER=1` if you want LLM planning. Restart/recreate the API after changing environment variables. Provider usage may cost money.

### Environment settings you may see

| Setting | What it controls |
| --- | --- |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | PostgreSQL connection information. In Compose, the API connects to the service named `postgres`. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT_SECONDS` | How many database connections the API can hold and how long it waits for a free one. |
| `INCIDENTIQ_STATE_DIR`, `INCIDENTIQ_INCIDENT_DB`, `INCIDENTIQ_CHECKPOINT_DB` | Local incident, checkpoint, Qdrant, and trace storage locations. |
| `INCIDENTIQ_CHECKPOINT_BACKEND`, `INCIDENTIQ_CHECKPOINT_DB_URL` | Select SQLite (simple default) or PostgreSQL for LangGraph checkpoints. |
| `INCIDENTIQ_SPECIALIST_BACKEND` | `local` for framework-independent tools (default) or `adk` for Google ADK specialists. A configured A2A URL takes precedence for that specialist. |
| `GOOGLE_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY` | Optional model-provider keys for ADK and LiteLLM calls. |
| `QDRANT_URL`, `QDRANT_API_KEY` | Optional remote Qdrant address and key. Blank URL uses local persistent Qdrant. |
| `REDIS_URL` | Optional shared Redis cache address. Blank URL uses the local memory cache. |
| `INCIDENTIQ_PROMETHEUS_URL` | Prometheus address for monitoring queries. Compose uses its Prometheus container. |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Optional external trace export configuration. |
| `INCIDENTIQ_AUTH_ENABLED`, `INCIDENTIQ_JWT_SECRET`, `INCIDENTIQ_USERS_JSON` | Optional real login and role configuration. Leave the learning default local-only. |

### Run the tests

If Python dependencies are installed in a virtual environment:

```powershell
python -m unittest test_lab test_phase_5_7 -v
```

The PostgreSQL-only test needs a working database. To run the full PostgreSQL pool lesson, also configure `.env`, then use `python -m unittest test_database -v` or `python verify_db_pool.py`.

## 8. Troubleshooting

| Symptom | First thing to check |
| --- | --- |
| `docker info` cannot connect | Open Docker Desktop and wait for the engine. |
| Compose says `DB_PASSWORD` is required | Open `.env` and set a non-empty password. Keep it private. |
| API container is unhealthy | Check `docker compose logs --tail 100 api`; allow the first build/start to finish. |
| Login fails | In local mode, both username and password must be non-empty. If auth is enabled, use a configured account. |
| Database specialist says unavailable | Check the `postgres` container with `docker compose ps` and its logs. The API uses container hostname `postgres` in Compose. |
| Historical search returns no results | Check `docker compose logs api`, `QDRANT_URL`, and `knowledge/runbooks/`. The first embedding run may need to download a model. |
| ADK specialist fails | Confirm `GOOGLE_API_KEY`, the `adk` specialist setting, and the API logs. You can switch back to `local` while learning. |
| GitHub evidence is empty | Without a configured repository, the tool tries local Git history. A GitHub API token/repository is optional. |
| Dashboard cannot reach API | Open `http://localhost:8000/health`; then inspect `docker compose ps` and API logs. |

Do not paste `.env`, API keys, passwords, or JWTs into a chat, issue, or screenshot.

## 9. A tutor's study order

Study in this order; each step gives you one idea before the next:

1. Read [`README.md`](../README.md), then run the payment example and `test_lab.py`.
2. Read `main.py` and `logging_config.py`; follow one `/payments` request into the log.
3. Read `database.py` and `incident_simulator.py`; understand what a connection pool is and how a controlled failure is created.
4. Read `investigation_tools.py`; try one log tool and one health tool from `/docs`.
5. Read `planning.py`; predict which agents a description will select before running it.
6. Read `workflow.py`; draw the planner → specialists → history → report → approval path.
7. Read `incident_store.py` and `incident_api.py`; follow how a status and audit event are saved.
8. Read `knowledge_base.py`; ingest one runbook, search for a phrase, and find its citation.
9. Read `remediation.py`; explain why the action needs approval and how rollback works.
10. Read `security.py`, `observability.py`, and `evaluation.py`; learn how access, traces, and quality measurements work.
11. Read `frontend/src/App.tsx`; connect each button to its API endpoint.
12. Read `compose.yaml` and `Dockerfile`; identify which container provides each dependency.
13. Explore ADK, MCP, A2A, Langfuse, Terraform, and CI only after the basic local path makes sense.

Do not try to memorize all function names. When you need a behavior, search for the function name with `rg -n "function_name" .` or use your editor's “Go to Definition.” Change one thing at a time and rerun the smallest relevant test.

## 10. Small exercises to check your understanding

Try to answer each question in your own words. It is fine to look at the code.

1. Which function reserves a payment slot, and which block guarantees it is released?
2. Which tool returns the evidence format `{ok, tool, data, error}`?
3. What is the difference between `plan["tasks"]` and `report["evidence"]`?
4. Why does the graph search old runbooks but still check current logs and metrics?
5. What does a checkpoint save, and when is `resume_investigation()` called?
6. Why does clicking **Approve** not immediately execute the simulator repair?
7. Which files define the HTTP API, dashboard, and Docker stack?
8. Which fields should never be committed to Git?

Suggested answers:

1. `DemoPool.acquire()` reserves a slot. `pay()` releases it in `finally`, even if payment code raises an error.
2. `execute_tool()` validates a name and arguments, calls a registered handler, and normalizes its result.
3. `tasks` says which evidence areas to inspect; `evidence` contains what those tools actually returned.
4. Historical reports are clues. They may describe a different release or time, so current evidence must support the present diagnosis.
5. A checkpoint saves graph state at a thread ID. Approval/rejection resumes that saved graph with the reviewer's choice.
6. The human decision approves the investigation. A separate endpoint must pass the allowlisted action ID, explicit acknowledgement, and idempotency key.
7. `main.py`/routers define the API; `frontend/src/App.tsx` defines the dashboard behavior; `Dockerfile` and `compose.yaml` define the build/runtime services.
8. `.env` values, provider keys, passwords, user hashes, and cloud credentials.

## 11. Keep this simple model in mind

When reading any part of IncidentIQ, ask four questions:

1. **What data comes in?** Find the request model or function arguments.
2. **What does this part do?** Find the function body and the function it calls next.
3. **Where does the result go?** Look for a return value, database write, log, graph state, or API response.
4. **What happens if it fails?** Look for validation, timeout, `try/except`, retry, a status field, and a test.

That is enough to understand a large codebase a piece at a time. You are not expected to know every library before you begin.
