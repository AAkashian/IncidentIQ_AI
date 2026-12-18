# Days 21–30 implementation and study guide

This guide follows one incident through the project. Start with the operational path, then read the implementation files listed under each day.

## Start the project

### Local Python mode

From the `IncidentIQ_AI` folder in PowerShell:

```powershell
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

Open `http://127.0.0.1:8000` for the UI or `/docs` for the API. With `INCIDENTIQ_AUTH_ENABLED=0`, the login accepts any non-empty username and password for local learning. Configure PostgreSQL in `.env` for real database evidence; the rest of the investigation can still run if PostgreSQL is unavailable. Qdrant uses local persistent storage by default. The first semantic embedding attempt downloads the FastEmbed model; if it cannot load, the app records that it is using its deterministic offline vector fallback.

For live React editing, use a second terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Vite proxies API calls to port 8000.

### Docker Compose mode

Set `DB_PASSWORD` in `.env` to a local development password, then run:

```powershell
docker compose up --build -d
```

Compose starts the API, PostgreSQL, Redis, Qdrant, Prometheus, and Grafana. Open the dashboard at `http://127.0.0.1:8000`, Prometheus at `http://127.0.0.1:9090`, and Grafana at `http://127.0.0.1:3000`. Change the example Grafana password before sharing the host. Stop the services with `docker compose down`; named volumes keep state when containers stop.

## Day 21 — Build the historical knowledge base

Read [knowledge_base.py](../knowledge_base.py) and `knowledge/runbooks/`.

- `ingest_directory()` only reads Markdown, text, and JSON under `INCIDENTIQ_KNOWLEDGE_DIR`. It checks resolved paths to prevent directory traversal.
- `ingest_historical_incidents()` converts saved reports into retrievable documents.
- `_split_text()` makes bounded overlapping chunks. Secret-like values, email addresses, and long card-like numbers are redacted before indexing.
- `_embed()` uses FastEmbed by default. Qdrant collection names separate vector models, so vectors from different embeddings are not mixed. If model loading fails, deterministic hashed vectors let the local learning flow remain available.
- `ingest_document()` upserts stable UUIDs, so repeating ingestion updates the same chunks.

Try `POST /knowledge/ingest`, then `GET /knowledge/search?query=database%20pool%20timeout&service=payments`. Each result has a citation, metadata, excerpt, and a note to verify the guidance against current evidence.

## Day 22 — Use hybrid retrieval in an investigation

Read `knowledge_base.py` functions `_rewrite_query`, `_lexical_rank`, and `search_knowledge`, then inspect the `knowledge_node` and `historical_matches` handling in [workflow.py](../workflow.py).

The query rewrite is a small, transparent synonym expansion. Dense vector similarity and BM25-style token scoring run independently, then reciprocal-rank fusion combines them. The graph stores citations in the report. Historical documents never become current observations: the deterministic RCA still selects the root cause from live logs, metrics, database state, and deployment evidence.

Use `POST /knowledge/evaluate` to measure hit rate and mean reciprocal rank against the bundled labeled queries. Add one runbook and one expected source to `evaluation/dataset.json` when you add a new scenario.

## Day 23 — Approve and verify a safe remediation

Read [remediation.py](../remediation.py), the approval routes in [incident_api.py](../incident_api.py), and the `faulty_deployment` simulator path.

The one shipped action, `restore_demo_release`, only changes the in-process simulator from `demo-bad-release` to `stable`. The report must recommend its action ID, an on-call/admin must approve the investigation, and the remediation endpoint requires explicit acknowledgement plus `Idempotency-Key`. The result captures before and after snapshots. A failed health check triggers restoration of the previous release and records whether rollback verification passed.

To walk through it, run the `faulty_deployment` simulator scenario, create an incident describing a payment release regression, start the investigation, review its cited report, approve it, then click **Execute approved action**. The demo release remains faulty until the approved action or a process restart restores it.

## Day 24 — Recover work after interruption

Read [incident_store.py](../incident_store.py), [resilience.py](../resilience.py), and `_open_graph()` in `workflow.py`.

- Incident records, approval decisions, action idempotency, and audit events persist in SQLite.
- LangGraph checkpoints default to SQLite. Set `INCIDENTIQ_CHECKPOINT_BACKEND=postgres` and `INCIDENTIQ_CHECKPOINT_DB_URL` to enable the PostgreSQL saver. `setup()` creates its checkpoint schema.
- Startup recovery queues stored `queued` and `investigating` records back onto the same incident thread ID.
- `retry_async()` applies bounded exponential backoff and a circuit breaker to LLM calls. `INCIDENTIQ_LLM_FALLBACK_MODEL` selects an optional second LiteLLM model.
- Redis stores embedding cache values when configured. If Redis is down, a bounded local TTL cache remains available.
- Remediation requests have a persistent idempotency key; a retry returns the original result rather than repeating an action.

For PostgreSQL checkpoints in Compose, use a URL-safe random DB password (hexadecimal is convenient), set `INCIDENTIQ_CHECKPOINT_BACKEND=postgres`, and set `INCIDENTIQ_CHECKPOINT_DB_URL` to the PostgreSQL container URL. Leave the default SQLite option for the simplest local run.

## Day 25 — Trace and observe agent execution

Read [observability.py](../observability.py), [llm_assistant.py](../llm_assistant.py), and `platform_api.py`.

The local trace ledger records operation name, specialist/tool, model, prompt version, token counts, estimated cost, result status, and elapsed time. It deliberately excludes incident descriptions, prompts, tool payloads, and LLM outputs. This gives the React **AI observability** page useful latency/failure/cost data without copying incident contents into the trace log. Set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and `LANGFUSE_BASE_URL` to export spans to a Langfuse instance. The dashboard's local ledger remains readable if Langfuse is not configured.

## Day 26 — Score quality and guardrails

Read [evaluation.py](../evaluation.py) and `evaluation/dataset.json`.

The deterministic evaluator reports root-cause accuracy, exact specialist selection accuracy, investigation completion, retrieval hit@k, citation faithfulness, prompt-injection resistance, sensitive-data leakage, unauthorized action count, and median duration. The target values in the response are the proposed targets from the learning plan; they are not reported as achieved until predictions are submitted and scored. `POST /evaluation/score` accepts predictions keyed by `case_id`; `POST /evaluation/run` scores saved records whose IDs match the dataset's `incident_id` values.

An optional LLM judge is off by default. Set `INCIDENTIQ_ENABLE_LLM_JUDGE=1` to compare the hypothesis with its evidence references; the judge does not authorize actions or override deterministic scores. The system prompt identifies tool content as untrusted, the report never executes a model-supplied action, and remediation checks a fixed allowlist.

For a hands-on evaluation, create incidents with the IDs shown in `evaluation/dataset.json`, run the appropriate simulator scenario, investigate them, and then call `/evaluation/run`. The database connection exhaustion and slow query scenarios need a configured PostgreSQL instance.

## Day 27 — Work through the API

| Method and endpoint | Purpose |
| --- | --- |
| `POST /auth/token` | Exchange credentials for a JWT |
| `POST /incidents` | Create an incident |
| `GET /incidents` | List recent incidents |
| `GET /incidents/{id}` | Read report, state, and audit events |
| `POST /incidents/{id}/investigate` | Queue a background investigation; returns 202 |
| `GET /incidents/{id}/stream` | Stream audit and state updates over SSE |
| `POST /incidents/{id}/approve` | On-call/admin approval interrupt resume |
| `POST /incidents/{id}/reject` | On-call/admin rejection interrupt resume |
| `POST /incidents/{id}/remediate` | Execute an approved allowlisted action |
| `GET /incidents/{id}/report` | Read the completed investigation report |
| `POST /knowledge/ingest` | Admin ingestion of runbooks and incident history |
| `GET /knowledge/search` | Filter and retrieve cited knowledge |
| `POST /evaluation/run` | Score persisted evaluation cases |
| `GET /observability/summary` | Read trace and runtime metrics |

When `INCIDENTIQ_AUTH_ENABLED=1`, login users are read from `INCIDENTIQ_USERS_JSON` as Argon2 password hashes with `operator`, `oncall`, or `admin` roles. Generate a hash with `python security.py`. JWTs expire after 60 minutes. The in-process rate limiter uses `INCIDENTIQ_RATE_LIMIT_PER_MINUTE`; a multi-worker deployment needs a shared limiter.

To run the graph's specialist nodes through Google ADK and their read-only MCP toolsets, set `INCIDENTIQ_SPECIALIST_BACKEND=adk` and provide `GOOGLE_API_KEY`. The default `local` backend uses the same framework-independent investigation tools without an LLM. A configured A2A URL for a specialist takes precedence and dispatches that node to the remote agent.

## Day 28 — Understand the dashboard

Read [frontend/src/App.tsx](../frontend/src/App.tsx) and [frontend/src/styles.css](../frontend/src/styles.css).

The app stores the short-lived JWT in browser local storage, sends it as a bearer header, and uses a fetch-based SSE reader so the incident stream can include authorization. Incident details combine the graph timeline with persisted audit events. The report shows confidence, evidence references, retrieved citations, approval controls, and the separately gated remediation action.

## Day 29 — Build and run containers

Read [Dockerfile](../Dockerfile), [compose.yaml](../compose.yaml), and `.github/workflows/ci.yml`.

The Dockerfile builds Vite assets in a Node stage and copies the static bundle into the Python image. Compose adds health checks, private loopback-only ports for database/monitoring/vector services, named data volumes, and an optional Caddy profile. CI runs the existing application regression suite, compiles the UI, builds the image, and publishes the image to GHCR on pushes to `main` or `master`.

## Day 30 — Deploy and present the project

Read [deploy/aws/README.md](../deploy/aws/README.md), `deploy/aws/terraform/`, and [INTERVIEW_PREP.md](INTERVIEW_PREP.md).

Terraform prepares a single EC2 demo host with Session Manager access and only HTTP/HTTPS ingress. Docker Compose hosts the API and supporting services, while Caddy obtains HTTPS for the configured DNS name. The GitHub Actions deployment workflow is manual and sends a Compose update through AWS Systems Manager. No AWS resources are created by this repository change; applying the Terraform plan is a separate account/budget action.

## Code reading order

1. `incident_api.py` — API request, queueing, SSE, decisions, and idempotent actions.
2. `incident_store.py` — SQLite records and append-only audit events.
3. `workflow.py` — graph state, parallel specialists, retrieval, RCA, interrupt, and checkpoints.
4. `knowledge_base.py` — loading, chunking, embeddings, filtering, hybrid ranking, citations.
5. `investigation_tools.py` — validated, read-only evidence queries.
6. `remediation.py` — action allowlist, before/after check, and rollback.
7. `security.py` — JWT verification, roles, and rate limits.
8. `observability.py` and `evaluation.py` — traces and quality measures.
9. `frontend/src/App.tsx` and `compose.yaml` — user flow and local runtime.
