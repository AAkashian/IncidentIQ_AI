## Setup

Run these commands from the IncidentIQ_AI directory:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt

Start the API from this directory:

    python -m uvicorn main:app --reload

The interactive API documentation is available at /docs.

Phase 1 — Build the Incident Simulation Environment
Days 1–5 | Backend Engineering

Before building an AI investigator, we need a system that can actually fail.
Day 1 — Build a Faulty Payment Microservice
Problem: How do production application failures occur?
- FastAPI project setup
- REST API development
- Payment processing simulation
- Resource exhaustion
- Exception handling
- Reproduce HTTP 500 errors
- Fix and verify the failure
Deliverable: A payment service with reproducible failures and a working fix.

Status: Complete. The service reproduces pool exhaustion under concurrent load,
releases every acquired slot, and accepts new payments after the overload ends.

Run the Day 1 checks from the IncidentIQ_AI directory:

    python -m unittest test_lab -v
    python verify_fix.py

Day 2 — Structured Logging
Problem: How can an AI agent understand what happened inside an application?
- Python logging
- JSON structured logs
- Request ID and correlation ID
- Logging middleware
- Log levels
- Log persistence and rotation
- Sensitive data masking
Deliverable: Searchable, machine-readable application logs.

Status: Complete. The middleware creates or accepts request IDs, propagates
correlation IDs, records JSON request and payment events, masks sensitive
fields, and writes to the console and rotating log files.

Application logs are written to logs/incidentiq.log by default. Files rotate at
10 MiB and retain five backups. Set INCIDENTIQ_LOG_LEVEL, INCIDENTIQ_LOG_DIR,
INCIDENTIQ_LOG_MAX_BYTES, and INCIDENTIQ_LOG_BACKUP_COUNT to customize logging.
For example, set INCIDENTIQ_LOG_LEVEL to DEBUG to include request-start and
pool-slot events.

Search the current and rotated logs for pool exhaustion in PowerShell:

    Get-ChildItem .\logs\incidentiq.log* | Get-Content | ForEach-Object { $_ | ConvertFrom-Json } | Where-Object event -eq "pool_exhausted"

Run the Day 2 checks from the IncidentIQ_AI directory:

    python -m unittest test_lab -v
    python verify_fix.py

Day 3 — PostgreSQL and Connection Pooling
Problem: Why does an application fail even when the database is running?
- PostgreSQL
- SQLAlchemy
- Database sessions
- Connection pooling
- Connection leaks
- Pool exhaustion
- Transaction management
- Reproduce and fix database timeouts
Deliverable: A real database connection exhaustion scenario in our local test environment.

Day 3 local setup:

1. In pgAdmin, connect to the local PostgreSQL server as an administrator.
2. Run the two statements in setup_local_postgres.sql separately, replacing the
   placeholder password in pgAdmin with a local development password. Do not
   save that password in the tracked SQL file.
3. Copy .env.example to .env, then set DB_PASSWORD to the same local password.
   The .env file is ignored by Git:

       Copy-Item .env.example .env

4. Install dependencies and run the checks from the IncidentIQ_AI directory:

       python -m pip install -r requirements.txt
       python -m unittest discover -v
       python verify_db_pool.py

The app uses a two-connection SQLAlchemy pool with no overflow and a short
checkout timeout. Three concurrent POST requests to /database/pool-hold hold
real PostgreSQL connections; the third should receive 503 while PostgreSQL
remains available. The follow-up health check verifies pool recovery. Use
/database/probes to verify a committed database session and transaction.

Day 4 — Application Monitoring
Problem: How do engineers detect failures before customers report them?
- Metrics vs logs vs traces
- Prometheus
- Grafana
- FastAPI instrumentation
- Request latency
- Error rate
- Connection pool utilization
- P95 and P99 latency
Deliverable: A monitoring dashboard displaying application health.

Status: Complete. FastAPI exposes Prometheus request counts, request duration
histograms, requests in progress, incident simulation counts, and live SQLAlchemy
pool gauges at /metrics. The provisioned Grafana dashboard displays API scrape
health, request rate, 5xx error rate, P95/P99 latency, database pool utilization,
and scenario outcomes. Request IDs and correlation IDs remain in the JSON logs;
metrics show trends, logs show individual events, and distributed trace spans are
not part of this single-service local setup.

To start monitoring on Windows, keep local PostgreSQL running and use two
terminals from the IncidentIQ_AI directory:

1. In a terminal with the same Python environment used for Day 3 activated,
   start FastAPI so the Prometheus container can reach the host API:

       python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000

2. Start only the monitoring services in Docker Compose. PostgreSQL remains on
   the host machine:

       docker compose up -d

Open Grafana at http://localhost:3000 and sign in with username admin. The
default local demo password is incidentiq-local-only; set the
GRAFANA_ADMIN_PASSWORD environment variable before starting Compose to choose a
different password. The dashboard is provisioned automatically in the IncidentIQ
folder. Prometheus is at http://localhost:9090, and raw metrics
are at http://localhost:8000/metrics. Compose publishes the dashboard ports on
loopback only. The API bind above is for this local monitoring setup; keep this
development service on a trusted machine/network.

Metrics are time-series measurements, such as request rate or P99 duration.
Logs retain the event details and request/correlation IDs. Traces would show
timed spans across multiple services; this app has no distributed trace exporter.

Day 5 — Incident Simulation Engine
Problem: How can we repeatedly test our AI system against different failures?

Build controlled local scenarios for:
- Database connection exhaustion
- Slow database queries
- External API timeout
- Resource exhaustion
- Incorrect configuration
- Simulated faulty deployment
Deliverable: A reusable incident simulator with known root causes.

Status: Complete. The local API exposes a scenario catalog at
/simulator/scenarios and controlled runs at POST /simulator/run/{scenario}.
Each result or failure includes its scenario name and known root cause. The
external dependency is a local timeout stand-in, invalid configuration is held
in memory, and the faulty release is a labeled simulation; these do not alter
the real PostgreSQL settings or make external API calls.

List the scenarios, then run one from a terminal while FastAPI is running:

    python incident_simulator.py list
    python incident_simulator.py run database_connection_exhaustion
    python incident_simulator.py run slow_database_query
    python incident_simulator.py run external_api_timeout
    python incident_simulator.py run resource_exhaustion
    python incident_simulator.py run incorrect_configuration
    python incident_simulator.py run faulty_deployment

The two PostgreSQL scenarios need the configured local database. The four
in-process scenarios do not. Expected HTTP 500/503/504 responses mean the
scenario reproduced its failure; the response body names the known root cause.
Run a few scenarios, then refresh the Grafana dashboard to see their errors,
latency, pool utilization, and simulation outcomes.

Metrics and dashboard files are in metrics.py, monitoring/, and compose.yaml.
Scenario handlers and the command-line runner are in incident_simulator.py.
Phase 2 — Build the AI Tools and MCP Layer
Days 6–9 | Tool Engineering

Our AI agents need reliable access to application evidence.
Day 6 — LLM Integration and Function Calling
- LLM fundamentals
- Gemini or Groq integration
- LiteLLM
- System prompts
- Function calling
- Pydantic structured outputs
- Token usage and cost tracking
Deliverable: An AI assistant capable of calling Python functions.
Day 7 — Build Investigation Tools
Implement reusable tools: `search_logs()`, `get_error_count()`,
`get_database_metrics()`, `get_slow_queries()`, `get_recent_commits()`,
`get_service_health()`, and `get_latency_metrics()`.


Learn:
- Tool descriptions
- Input validation
- Structured responses
- Error handling
- Read-only access
Deliverable: An investigation toolkit independent of the AI frameworks.
Day 8 — Build MCP Servers
Problem: How can multiple agents reuse the same tools?
- Model Context Protocol
- MCP architecture
- MCP client and server
- FastMCP
- Tools, resources and prompts
- STDIO and Streamable HTTP
Build:
- Log MCP Server
- Database MCP Server
- Monitoring MCP Server
Deliverable: Reusable MCP servers exposing investigation tools.
Day 9 — MCP Integration with Google ADK
- MCP tool discovery
- ADK MCP tool integration
- Tool selection
- Tool execution
- Timeouts
- Access restrictions
- Tool failure handling
Deliverable: An ADK agent capable of investigating application logs through MCP.
Phase 3 — Build Specialist AI Agents
Days 10–15 | Google ADK and A2A

Day 10 — Google ADK Fundamentals and Log Analysis Agent
- LlmAgent
- Runner
- Sessions
- State
- Events
- ToolContext
- Instructions
- Output schemas
Deliverable: An agent that identifies recurring errors and affected requests.
Day 11 — Database Analysis Agent
- Database investigation tools
- PostgreSQL statistics
- Connection utilization
- Slow query analysis
- Transaction analysis
- Evidence extraction
Deliverable: An agent capable of identifying database-related incidents.
Day 12 — GitHub Analysis Agent
- GitHub API integration
- Commit history
- Code differences
- Deployment metadata
- Change correlation
- Read-only repository access
Deliverable: An agent that identifies potentially relevant code changes.
Day 13 — Monitoring Agent
- Prometheus API
- PromQL fundamentals
- Historical metrics
- Threshold-based anomaly detection
- Error rate analysis
- Latency analysis
Deliverable: An agent that identifies abnormal service behaviour.
Day 14 — ADK Workflows, State and Memory
- SequentialAgent
- ParallelAgent
- LoopAgent
- SessionService
- Persistent sessions
- State management
- Memory concepts
- Context management
Deliverable: Specialist agents working together with shared investigation context.
Day 15 — Agent-to-Agent Communication (A2A)
- Why A2A exists
- MCP vs A2A
- Agent Cards
- Agent discovery
- Tasks and messages
- Artifacts
- Remote agent communication
- Asynchronous task handling
Deliverable: Independently running agents communicating through A2A.
Phase 4 — LangGraph Multi-Agent Orchestration
Days 16–20 | Advanced Agentic AI

Google ADK will handle specialist investigations. LangGraph will coordinate the overall incident lifecycle.
Day 16 — LangGraph Fundamentals
- StateGraph
- Nodes
- Edges
- Conditional edges
- TypedDict
- Reducers
- State transitions
Deliverable: A basic investigation workflow.
Day 17 — Supervisor and Planning Agent
Problem: How does the system decide which agents are required?

Example investigation plan:
{
  "incident_id": "INC-101",
  "service": "payments",
  "tasks": [
    "Analyze application logs",
    "Check database connections",
    "Inspect recent deployments"
  ],
  "priority": "HIGH"
}

Learn:
- Supervisor architecture
- Task decomposition
- Dynamic routing
- Structured planning
- Agent selection
Deliverable: An intelligent investigation planner.
Day 18 — Parallel Agent Execution
- Fan-out and fan-in
- Asynchronous programming
- asyncio
- Parallel execution
- A2A integration with LangGraph
- Result aggregation
- Partial failure handling
- Execution timeouts
Deliverable: Multiple specialist agents investigating simultaneously.
Day 19 — Root Cause Analysis Agent
Problem: How do we convert multiple pieces of evidence into a reliable diagnosis?
- Evidence correlation
- Hypothesis generation
- Timeline reconstruction
- Contradictory evidence
- Alternative root causes
- Confidence assessment
- Hallucination reduction
Deliverable: An evidence-backed root cause analysis report.
Day 20 — Decision Agent and Human-in-the-Loop
- Recommended actions
- Risk classification
- LangGraph interrupts
- Human approval
- Workflow pause and resume
- Approval APIs
- Checkpointing
Deliverable: An investigation workflow that waits for human approval before performing corrective actions.

Status: Days 6–20 are implemented in this repository. The app has a LiteLLM
function-calling assistant, nine validated read-only evidence tools, three MCP
servers, four Google ADK specialists, independently runnable A2A agents, and a
LangGraph workflow with parallel evidence collection, an evidence-backed RCA,
SQLite checkpoints, and a human approval interrupt.

## Run the Day 6–20 project

Use Python 3.10 or newer and run these commands from the IncidentIQ_AI
directory. Copy the example settings, then add model credentials only if you
plan to call Gemini, Groq, or Google ADK:

    Copy-Item .env.example .env
    python -m pip install -r requirements.txt
    python -m uvicorn main:app --reload

Open http://127.0.0.1:8000/docs. PostgreSQL is optional for the log, Git, and
monitoring tools. Database evidence will report that PostgreSQL is unconfigured
until the Day 3 local setup is complete. Prometheus metrics need the Day 4
monitoring containers. Gemini or Groq model credentials are needed only for
model calls; the incident planner uses deterministic rules by default. The
incident lifecycle and evidence rules work without a model key.

To inspect a remote GitHub repository, set `INCIDENTIQ_GITHUB_REPOSITORY` to
`owner/repository`. Public repositories can be read without a token; for a
private repository or higher API limits, set `GITHUB_TOKEN` to a
repository-scoped read-only token. For a fine-grained token, grant **Contents:
read** for commit history and **Deployments: read** for deployment records.
Without a repository setting, the tools read this project's local Git history instead. [GitHub documents the
required commit](https://docs.github.com/en/rest/commits/commits) and
[deployment](https://docs.github.com/en/rest/deployments/deployments)
permissions.

### Try a complete investigation

Use `/docs` or send these requests from PowerShell while FastAPI is running:

    $incidentiqRecord = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/incidents -ContentType 'application/json' -Body (@{ incident_id = 'INC-101'; service = 'payments'; description = 'Payment failures and pool exhaustion during a traffic burst'; priority = 'HIGH' } | ConvertTo-Json)
    $incidentiqId = $incidentiqRecord.incident_id
    Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/incidents/$incidentiqId/investigate"
    Invoke-RestMethod -Uri "http://127.0.0.1:8000/incidents/$incidentiqId/report"

The investigation endpoint gathers evidence in parallel and pauses at
`awaiting_approval`. Review the report before approving or rejecting it. Approval
records authorization and audit history; this phase has no corrective-action
executor, so it does not change application or database state.

After you have reviewed the report, make one decision explicitly. To approve:

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/incidents/$incidentiqId/approve" -ContentType 'application/json' -Body (@{ reviewer = 'local-operator'; comment = 'Reviewed the evidence' } | ConvertTo-Json)
```

To reject instead:

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/incidents/$incidentiqId/reject" -ContentType 'application/json' -Body (@{ reviewer = 'local-operator'; comment = 'Need more database evidence' } | ConvertTo-Json)
```

### Learn it by following the evidence

First, generate a known failure, then investigate it. The timestamp below is
captured before the simulation so the investigation can filter logs and metrics
to the incident window:

```powershell
$incidentiqStart = (Get-Date).ToUniversalTime().ToString('o')
try {
    Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/simulator/run/faulty_deployment'
} catch {
    Write-Host 'Expected: the simulator returned its deliberate HTTP 500.'
}
$incidentiqRecord = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/incidents' -ContentType 'application/json' -Body (@{
    incident_id = 'INC-LEARN-01'
    service = 'payments'
    description = 'Investigate the simulated payment failure and find affected requests'
    priority = 'HIGH'
    started_at = $incidentiqStart
} | ConvertTo-Json)
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/incidents/$($incidentiqRecord.incident_id)/investigate"
$incidentiqReport = Invoke-RestMethod -Uri "http://127.0.0.1:8000/incidents/$($incidentiqRecord.incident_id)/report"
$incidentiqReport.report | ConvertTo-Json -Depth 8
```

Read the report from the outside inward: `plan.tasks` shows what the supervisor
selected; each item under `evidence` contains the specialist's raw tool results;
`recurring_errors` and `affected_requests` summarize log failures;
`root_cause` and `alternative_causes` are evidence-based hypotheses;
`contradictions` and `limitations` show what could weaken the diagnosis; and
`timeline` combines log, metric, commit, and deployment timestamps. A reported
commit or deployment is a correlation for a person to review, not proof of
causation. The `decision` proposes a risk level and waits for a reviewer. The
sample `/approve` and `/reject` endpoints only record the decision and resume
the workflow; this phase does not run corrective actions.

### Try the assistant and tools

`GET /ai/tools` lists function names, descriptions, and Pydantic-generated input
schemas. `POST /ai/chat` accepts a question and runs a LiteLLM tool-calling loop.
The response contains the final answer, every tool call and result, token counts,
and the available model cost estimate. Set `GEMINI_API_KEY` with a
`gemini/...` model or `GROQ_API_KEY` with a `groq/...` model in `.env`.

The same read-only tools can be called directly from Python:

    from investigation_tools import search_logs, get_database_metrics

    print(search_logs(event="pool_exhausted", limit=20))
    print(get_database_metrics())

Every result uses the shape `{ "ok": bool, "tool": str, "data": ..., "error": ... }`.
Arguments are validated, tool names are allowlisted, database SQL is limited to
read-only statistics, slow-query literals are redacted, and Git access uses only
direct `git log` and `git show` read commands with no shell or write command.
The optional GitHub path uses only API `GET` requests. `get_commit_changes()`
returns filenames and line counts, never patch contents; deployment matching
needs both a supplied incident start time and a successful deployment record.

### Run the MCP servers

Each server can use MCP stdio (the default, used by ADK) or Streamable HTTP:

    python -m mcp_servers.logs
    python -m mcp_servers.database --transport streamable-http --port 8102
    python -m mcp_servers.monitoring --transport streamable-http --port 8103

In another terminal, discover the log server's tools/resources/prompts and call
one tool over stdio:

    python mcp_client.py logs
    python mcp_client.py logs search_logs --arguments '{"event":"pool_exhausted","limit":10}'

The log server exposes `search_logs` and `get_error_count`; the database server
exposes pool, connection, transaction, and slow-query evidence; the monitoring
server exposes health and historical Prometheus time series. Each server also
publishes an MCP resource and an investigation prompt. Start each HTTP server in its own terminal. Bind it to
loopback for local learning; configure a reachable URL when using a remote MCP
client.

### Use Google ADK specialists

`POST /ai/specialists/logs`, `/database`, `/github`, or `/monitoring` runs one
Google ADK `LlmAgent`. Log, database, and monitoring specialists discover tools
from their MCP server over stdio; the Git specialist uses the shared read-only
commit, changed-file, and deployment tools. `GET /ai/specialists` lists the available specialists. ADK sessions
are in memory unless `INCIDENTIQ_ADK_SESSION_DB_URL` is configured. The example
uses a local SQLite session database. The API key for ADK's Gemini model is
`GOOGLE_API_KEY`.

To run one of the independent A2A servers, open a separate terminal for each:

    python a2a_server.py logs
    python a2a_server.py database
    python a2a_server.py github
    python a2a_server.py monitoring

They listen on ports 8201–8204 and publish their Agent Card at
`/.well-known/agent-card.json`. Set `INCIDENTIQ_A2A_LOG_URL`,
`INCIDENTIQ_A2A_DATABASE_URL`, `INCIDENTIQ_A2A_GITHUB_URL`, or
`INCIDENTIQ_A2A_MONITORING_URL` in `.env` to have LangGraph discover and call a
remote specialist. Without those settings, LangGraph runs the same specialists
locally. A2A task storage is in memory for these learning servers; LangGraph's
investigation state and human approval checkpoint are persisted separately.

## How the project fits together

```mermaid
flowchart LR
    API[FastAPI]
    API --> CHAT[LiteLLM assistant]
    API --> FLOW[LangGraph incident workflow]
    CHAT --> TOOLS[Read-only investigation_tools.py]
    FLOW --> PLAN[Validated planner]
    FLOW --> AGENTS[Parallel log / DB / Git / monitoring agents]
    AGENTS --> LOCAL[Local investigation tools]
    AGENTS -. optional remote calls .-> A2A[A2A Agent Cards and tasks]
    ADK[Google ADK specialists] --> MCP[MCP tools, resources, prompts]
    MCP --> TOOLS
    LOCAL --> TOOLS
    TOOLS --> LOGS[Rotated JSON logs]
    TOOLS --> PG[PostgreSQL statistics]
    TOOLS --> PROM[Prometheus]
    FLOW --> RCA[Evidence-backed RCA and decision]
    RCA --> PAUSE[Human approval interrupt]
    PAUSE --> CHECKPOINT[SQLite checkpoint and incident audit]
```

The key boundary is `investigation_tools.py`: it owns the evidence access and
validation, while LiteLLM, MCP, ADK, A2A, and LangGraph are different ways to
select and coordinate those tools. MCP lets an agent discover callable tools,
resources, and prompts. A2A lets one running agent hand a task to another agent
and receive an artifact. Google ADK builds the specialists; LangGraph owns the
incident plan, parallel execution, root cause report, approval pause, and resume.

### Follow one investigation through the code

1. `incident_api.py` validates the incident and stores it in `incident_store.py`.
2. `planning.py` selects an allowlisted set of specialists from the service,
   description, and priority.
3. `workflow.py` starts the log, database, GitHub, and monitoring nodes in
   parallel. Unselected specialists skip their tool calls. Each selected node
   reads `investigation_tools.py` directly or asks its configured A2A server.
4. The RCA summarizes observations into error patterns, affected requests,
   hypotheses, evidence references, contradictions, limitations, and a timeline.
5. The decision node classifies risk and pauses with LangGraph `interrupt()`.
   The report and checkpoint are persisted before the API returns
   `awaiting_approval`; an approval or rejection resumes that checkpoint.

For a study session, read in this order: `investigation_tools.py` for safe data
access, `llm_assistant.py` for function calling, `mcp_servers/` and
`mcp_client.py` for shared tools, `adk_agents.py` for specialist agents,
`planning.py` for task selection, then `workflow.py` and `incident_api.py` for
orchestration and checkpointed human review.

## Where to learn the code

| Topic | Start here | What to look for |
| --- | --- | --- |
| Function calling and cost | [llm_assistant.py](llm_assistant.py) | Tool schemas, safe tool dispatch, token usage, and cost estimates |
| Reusable evidence tools | [investigation_tools.py](investigation_tools.py) | Pydantic validation, read-only queries, time-window filters, structured errors |
| MCP servers | [mcp_servers](mcp_servers/) | Three independent servers, tools, resources, prompts, and transports |
| ADK agents and sessions | [adk_agents.py](adk_agents.py) | `LlmAgent`, ADK `Runner`, state, events, ToolContext, and workflow examples |
| A2A tasks and cards | [a2a_server.py](a2a_server.py) | Agent discovery, JSON-RPC, task updates, and evidence artifacts |
| Planning and RCA | [planning.py](planning.py) and [workflow.py](workflow.py) | Allowlisted task routing, fan-out/fan-in, evidence correlation, and confidence |
| Decisions and approval | [decision_agent.py](decision_agent.py) and [incident_api.py](incident_api.py) | Risk classification, interrupt/resume, and audit history |

The `state/` directory contains the incident registry, LangGraph checkpoints,
and optional ADK SQLite sessions. It is local application state and is ignored
by Git. The incidents table stores the report and approval audit; the LangGraph
checkpointer stores the paused graph state needed to resume after a process
restart.

When a model provider is configured, the question and evidence selected by its
tools are sent to that provider. The default incident planner uses local rules;
set `INCIDENTIQ_USE_LLM_PLANNER=1` to send only incident metadata and the
description to LiteLLM for structured planning.

Further reading: [LiteLLM](https://docs.litellm.ai/docs/python_sdk), [Google ADK](https://google.github.io/adk-docs/), [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [A2A protocol](https://a2a-protocol.org/latest/), and [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview).

Phase 5 — Agentic RAG and Remediation
Days 21–24 | Advanced AI Engineering
Day 21 — Historical Incident Knowledge Base
Problem: What if the same incident occurred six months ago?
- RAG architecture
- Incident documents
- Runbooks
- Document loading
- Chunking
- Embeddings
- Qdrant
- Metadata filtering
Deliverable: A searchable knowledge base of historical incidents and solutions.
Day 22 — Advanced Agentic RAG
- Semantic search
- Keyword search
- Hybrid retrieval
- Query rewriting
- Reranking
- Retrieval evaluation
- Agent-controlled retrieval
- Source citations
Deliverable: An agent that retrieves relevant historical incidents when necessary.
Day 23 — Remediation and Verification Agents
- Remediation planning
- Allowlisted actions
- Human-approved execution
- Local test environment changes
- Health checks
- Before-and-after comparison
- Rollback mechanisms
- Verification loops
Deliverable: AI-assisted incident resolution in a controlled environment.
Day 24 — Persistent State and Fault Tolerance
Problem: What happens if our AI application crashes during an investigation?
- PostgreSQL checkpointing
- Redis caching
- Persistent investigation history
- Workflow recovery
- Retry mechanisms
- Exponential backoff
- Circuit breakers
- Idempotency
- LLM fallback
Deliverable: A fault-tolerant investigation workflow that can resume after interruption.
Phase 6 — Production AI Engineering
Days 25–27 | LLMOps and Backend
Day 25 — Agent Observability with Langfuse
- LLM tracing
- Agent execution traces
- Token consumption
- Cost monitoring
- Latency tracking
- Tool execution tracking
- Prompt versioning
- Failure analysis
Deliverable: An observability dashboard for AI agent execution.
Day 26 — Agent Evaluation and Guardrails
Problem: How do we know whether our AI agent is actually performing well?
- Evaluation datasets
- Ground truth
- Root cause accuracy
- Tool selection accuracy
- Retrieval quality
- Faithfulness
- LLM-as-a-judge
- Regression testing
- Prompt injection resistance
- Sensitive data protection
Evaluation metric	Initial target
Root cause accuracy	≥ 85%
Tool selection accuracy	≥ 90%
Investigation completion	≥ 95%
Unauthorized actions	0
Median investigation time	< 60 seconds


These are proposed evaluation targets. We will measure actual results using our incident simulator.

Deliverable: An automated agent evaluation pipeline.
Day 27 — Production Backend APIs
- FastAPI application architecture
- Authentication
- JWT
- Role-based access control
- API rate limiting
- Background execution
- Server-Sent Events
- Audit logging
- API testing
Build the following endpoints.
Method	Endpoint
POST	/incidents
GET	/incidents
GET	/incidents/{id}
POST	/incidents/{id}/investigate
GET	/incidents/{id}/stream
POST	/incidents/{id}/approve
POST	/incidents/{id}/reject
GET	/incidents/{id}/report


Deliverable: A complete backend API layer.
Phase 7 — Frontend and Deployment
Days 28–30 | Full Stack and DevOps

As per your learning preference, deployment will come after the application implementation.
Day 28 — React Dashboard
Build:
- Login page
- Incident dashboard
- Create incident form
- Live agent execution timeline
- Investigation progress
- Root cause analysis panel
- Evidence viewer
- Human approval interface
- Incident report viewer
Deliverable: A functional full-stack application.
Day 29 — Docker and CI/CD
- Docker fundamentals
- Dockerfiles
- Docker Compose
- Container networking
- Environment variables
- Persistent volumes
- Health checks
- GitHub Actions
- Automated testing
- Build pipeline
Deliverable: A containerized application with an automated CI pipeline.
Day 30 — AWS Deployment and Portfolio Preparation
- AWS EC2
- AWS RDS or self-hosted PostgreSQL
- Reverse proxy
- HTTPS
- Secrets management
- Cloud monitoring
- Deployment pipeline
- Architecture documentation
- GitHub README
- Demo recording
- Resume bullet points
- Project interview preparation
Deliverable: A deployed portfolio project, subject to cloud account availability and budget.

## Phase 5–7 implementation status

Days 21–30 are implemented in this repository. Historical runbooks and reports are searchable in Qdrant; the LangGraph workflow retrieves cited context before RCA. The app now has approval-gated local remediation with verification and rollback, persistent checkpoints and startup recovery, optional Redis and Langfuse integrations, a deterministic evaluation pipeline, JWT/RBAC, background investigations and SSE, and a React dashboard.

Docker Compose includes PostgreSQL, Redis, Qdrant, Prometheus, Grafana, and an optional Caddy HTTPS edge. GitHub Actions builds the application and dashboard, runs the existing regression suite, and publishes an image on main/master. AWS EC2 Terraform and a manual Systems Manager deployment workflow are provided; no AWS resources have been created by this code change.

Start with the [Days 21–30 learning guide](docs/LEARNING_GUIDE.md), then review the [architecture](docs/ARCHITECTURE.md), [AWS deployment guide](deploy/aws/README.md), and [portfolio/interview notes](docs/INTERVIEW_PREP.md). The guide explains the request path, how to run each feature, and which files to read first.
