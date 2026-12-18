# IncidentIQ portfolio and interview notes

## Accurate project summary

IncidentIQ is a full-stack incident investigation learning project. FastAPI stores incidents and audit events. LangGraph coordinates a planner, parallel log/database/GitHub/monitoring specialists, hybrid historical retrieval, deterministic evidence correlation, and a human approval interrupt. Qdrant stores runbook and incident chunks. A React dashboard streams investigation updates and presents cited reports. A fixed local simulator action demonstrates approval-gated change, idempotency, health verification, and rollback.

## Resume bullets you can adapt

- Built an incident investigation workbench with FastAPI, LangGraph, PostgreSQL/SQLite checkpoints, and React, combining log, database, Git, and Prometheus evidence into cited RCA reports.
- Implemented Qdrant hybrid retrieval for runbooks and historical incident reports, with chunk metadata, query expansion, lexical/vector rank fusion, and source citations.
- Added approval-gated, allowlisted remediation for a local simulator, including persistent idempotency keys, before/after health checks, audit records, and rollback.
- Added JWT/RBAC, background investigation recovery, SSE progress, local/optional Langfuse traces, and an evaluation pipeline for accuracy, faithfulness, latency, and action safety.

Avoid stating the proposed quality targets as measured results until you have run labeled cases and saved the output from `/evaluation/run`.

## Questions to practice

### Why use MCP and A2A?

MCP standardizes tool/resource/prompt discovery for agents that need application evidence. A2A lets independently running agents advertise capabilities and exchange tasks/artifacts. MCP is tool access; A2A is agent-to-agent work.

### Why use ADK and LangGraph together?

Google ADK hosts specialist agent implementations. LangGraph owns the incident lifecycle and state transitions: fan-out, evidence aggregation, RCA, checkpointing, and the approval pause. The boundary keeps specialist reasoning separate from workflow state and approval rules.

### Why hybrid RAG?

Dense embeddings can find conceptually similar incidents. Keyword ranking preserves exact operational terms such as an error signature or pool name. Reciprocal-rank fusion combines both lists. Each result keeps its source citation, and the RCA treats historical text as context rather than current evidence.

### How do you control unsafe actions?

Investigation tools are read-only. A human must approve the report, then send an explicit action ID that is present in the report and fixed server-side allowlist. The action requires a unique idempotency key, is recorded in the audit ledger, and runs only against the local simulator. Health verification can roll back the change.

### What happens after a process restart?

Incident rows and audit records remain in SQLite; LangGraph state remains in its configured SQLite or PostgreSQL checkpointer. On startup, queued/running records are re-enqueued with their original thread ID. PostgreSQL checkpointing is optional so the local learning setup remains simple.

### What would you change before scaling it?

Replace the process-local background task and rate limiter with a durable shared queue and distributed limiter, move incident/audit state to a managed relational database, use a managed Qdrant/Redis service, and add retention, tenant isolation, access reviews, and production alerting. Then run the labeled evaluation suite and tune retrieval/prompts from measured results.

## Demo script

1. Start Compose and sign in to the dashboard.
2. Trigger `/simulator/run/faulty_deployment` and explain the local-only failure mode.
3. Create a payment release incident and start the background investigation.
4. Show the live specialist timeline, root-cause evidence references, and historical runbook citations.
5. Approve the report, execute `restore_demo_release`, and point out the before/after health snapshot and audit event.
6. Open AI observability and explain latency, token/cost metadata, and why prompts are excluded from local traces.
7. Run `/evaluation/run` after loading labeled incidents and discuss the measured metrics without claiming that unmeasured targets were met.
