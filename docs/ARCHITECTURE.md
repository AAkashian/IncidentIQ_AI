# IncidentIQ architecture

IncidentIQ is an incident investigation workbench. It collects evidence through read-only tools, retrieves historical context, produces a cited root-cause hypothesis, and pauses for a human decision. Only the explicitly allowlisted local simulator action can change state.

```mermaid
flowchart TD
  UI[React dashboard] -->|JWT API and SSE| API[FastAPI]
  API --> STORE[SQLite incident history and audit]
  API --> GRAPH[LangGraph incident lifecycle]
  GRAPH --> PLAN[Validated planner]
  PLAN --> LOG[Log specialist]
  PLAN --> DB[Database specialist]
  PLAN --> GIT[GitHub specialist]
  PLAN --> MON[Monitoring specialist]
  LOG --> TOOLS[Read only investigation tools]
  DB --> TOOLS
  GIT --> TOOLS
  MON --> TOOLS
  TOOLS --> SOURCES[JSON logs / PostgreSQL / Prometheus / Git]
  LOG --> RAG[Historical retrieval node]
  DB --> RAG
  GIT --> RAG
  MON --> RAG
  RAG --> QDRANT[Qdrant vectors]
  RAG --> KB[Runbooks and historical reports]
  RAG --> RCA[Evidence correlation and citations]
  RCA --> APPROVAL[LangGraph human interrupt]
  APPROVAL --> CHECKPOINT[SQLite or PostgreSQL checkpoints]
  APPROVAL -->|Approved action ID + idempotency key| REM[Local allowlisted remediation]
  REM --> VERIFY[Health check, compare, rollback]
  GRAPH --> TRACE[Local trace ledger]
  TRACE -. optional export .-> LF[Langfuse]
  API --> CACHE[Redis embedding cache / local TTL fallback]
```

## Request lifecycle

1. `POST /incidents` validates and persists an incident record.
2. `POST /incidents/{id}/investigate` atomically changes `created` to `queued` and returns HTTP 202. A background worker runs the graph. Startup recovery looks for `queued` or `investigating` records and resumes their checkpointed thread.
3. The planner selects allowlisted specialists. Each selected node can use framework-independent local tools by default, Google ADK with read-only MCP toolsets when `INCIDENTIQ_SPECIALIST_BACKEND=adk`, or a configured remote A2A agent. Their tools read logs, PostgreSQL statistics, Git history, and Prometheus. Each node emits a timeline update to the incident audit store.
4. The knowledge node chunks bundled runbooks and prior reports, searches Qdrant with dense and BM25-style retrieval, then combines rankings with reciprocal-rank fusion. Report citations identify the source document. Retrieved text is labelled as historical context and cannot independently establish the current cause.
5. The RCA node correlates current observations. It reports evidence references, competing causes, contradictions, limits, and proposed actions.
6. The LangGraph approval node checkpoints and interrupts. An on-call user approves or rejects. A separate remediation request must name an action from the report, include an idempotency key, and acknowledge the local simulator change.
7. The remediation runner captures the before state, runs the allowlisted action, checks health with bounded retries, and rolls back if verification fails. Every outcome is stored in the audit ledger.

## Persistence and deployment modes

| State | Local learning default | Compose option |
| --- | --- | --- |
| Incident history and audit | SQLite at `state/incidents.sqlite3` | Persistent `incidentiq-state` volume |
| LangGraph checkpoints | SQLite | Optional PostgreSQL with `INCIDENTIQ_CHECKPOINT_BACKEND=postgres` |
| Vector documents | Qdrant local path | Qdrant service and persistent volume |
| Embedding cache | Bounded in-process TTL | Redis with in-process fallback |
| Trace summaries | `state/traces.jsonl` | Persistent state volume; optional Langfuse export |
| Application metrics | Prometheus endpoint | Prometheus and Grafana services |

The reference Compose setup is a single-host learning deployment. The local rate limiter and background worker are process-local. Keep one API worker for the included deployment, or replace those components with shared Redis-backed limits and a durable job queue before scaling horizontally.
