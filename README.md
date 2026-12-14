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
Implement reusable tools.
search_logs()get_error_count()get_database_metrics()get_slow_queries()get_recent_commits()get_service_health()get_latency_metrics()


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
