# IncidentIQ run guide

This guide starts IncidentIQ on Windows, registers an incident, runs its investigation, and explains the API sequence through review and optional remediation.

## 1. Choose a run mode

**First run:** Docker Compose starts the API, dashboard, PostgreSQL, Redis, Qdrant, Prometheus, and Grafana. Python and Node.js do not need to be installed on Windows for this mode.

**Code development:** Run the Python API locally. You can also run the React development server in another terminal. This mode needs Python and Node.js. PostgreSQL is needed for database endpoints and database failure scenarios.

## 2. Start with Docker Compose

### Prerequisites

Install Docker Desktop for Windows and wait until its engine is running. Open PowerShell in the project root. In this checkout, the folder is:

~~~powershell
Set-Location "C:\Users\hp\Desktop\Proj\IncidentIQ_AI"
~~~

The Compose file and Dockerfile are in this folder.

### Create local settings

Create `.env` from the example if you do not already have one, then open it:

~~~powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
~~~

Change `DB_PASSWORD` to a local development password. The example already supplies the database name and username, and Compose creates that database for you. You may also change `GRAFANA_ADMIN_PASSWORD`. Save the file. The `.env` file is ignored by Git, so do not commit it.

To generate a random 64-character hexadecimal password in PowerShell, run:

~~~powershell
$randomBytes = New-Object byte[] 32
$generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$generator.GetBytes($randomBytes)
$localSecret = [BitConverter]::ToString($randomBytes).Replace("-", "").ToLowerInvariant()
$generator.Dispose()
$localSecret
~~~

Copy the printed value to `DB_PASSWORD` in `.env`. Generate a separate value if you enable authentication and replace `INCIDENTIQ_JWT_SECRET`. Keep both values private.

### Where the other settings come from

Most entries are defaults or local paths. You do not need to find API keys for the first run. Leave optional integrations blank until you choose to use them.

| Setting | What to enter or where it comes from |
| --- | --- |
| `INCIDENTIQ_PROMETHEUS_URL` | The local example points to `http://127.0.0.1:9090`. Compose replaces it inside the API container with `http://prometheus:9090`. No key is needed. |
| `INCIDENTIQ_AGENT_TIMEOUT_SECONDS` | Seconds before a specialist call times out. Keep the example value `25` to start. |
| `INCIDENTIQ_A2A_LOG_URL`, `INCIDENTIQ_A2A_DATABASE_URL`, `INCIDENTIQ_A2A_GITHUB_URL`, `INCIDENTIQ_A2A_MONITORING_URL` | Leave blank for the beginner setup. To use these, run the optional A2A servers. Their local ports are 8201 for logs, 8202 for database, 8203 for GitHub, and 8204 for monitoring. The agent card is at `/.well-known/agent-card.json`. For a Docker API, `127.0.0.1` means the API container itself, so the agent address must be reachable from that container. |
| `INCIDENTIQ_STATE_DIR`, `INCIDENTIQ_CHECKPOINT_DB`, `INCIDENTIQ_INCIDENT_DB` | Local folders and SQLite file paths. The app creates them. Compose sets the container paths and saves the data in its `incidentiq-state` volume. |
| `INCIDENTIQ_CHECKPOINT_BACKEND` | Keep `sqlite` for learning. Set it to `postgres` only if you want LangGraph checkpoints in PostgreSQL. |
| `INCIDENTIQ_CHECKPOINT_DB_URL` | Leave blank with SQLite. For PostgreSQL, use the database connection URL. In Compose, the pattern is `postgresql://incidentiq_app:<DB_PASSWORD>@postgres:5432/incidentiq_dev`. If you use a password with special URL characters, encode it. A hexadecimal password avoids that issue. |
| `INCIDENTIQ_KNOWLEDGE_DIR` | Path to the repository's `knowledge` folder, which contains the runbooks. Keep the example value. |
| `INCIDENTIQ_EMBEDDING_PROVIDER` and `INCIDENTIQ_EMBEDDING_MODEL` | Keep `fastembed` and the example model name. The app downloads the model the first time it needs embeddings. No API key is required. It can use its local fallback if the model cannot load. |
| `QDRANT_URL` and `QDRANT_API_KEY` | Leave blank for local Python mode. The app stores Qdrant data locally. Compose sets `QDRANT_URL=http://qdrant:6333` for the API container, so you do not need a hosted Qdrant account. For Qdrant Cloud, get the HTTPS cluster endpoint from its Cluster Details page and create a Database API key under that cluster's API Keys page. See [Qdrant's cluster access guide](https://qdrant.tech/documentation/cloud/cluster-access/). |
| `REDIS_URL` | Leave blank for local Python mode, which uses an in-process cache. Compose sets `redis://redis:6379/0` for its API container. For hosted Redis, copy the connection URL from your Redis provider's dashboard. |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Optional trace export. If you use Langfuse, create project keys in **Project Settings → API Keys**. The default base URL is Langfuse Cloud. See [Langfuse's API key guide](https://langfuse.com/faq/all/where-are-langfuse-api-keys). Leave the keys blank for the first run. |
| `INCIDENTIQ_ENABLE_LLM_JUDGE` | Keep `0` unless you want the optional model-based evaluation judge. That feature also needs a model provider key. |
| `INCIDENTIQ_AUTH_ENABLED` | Keep `0` for local learning. Set to `1` only after configuring a JWT secret and users. |
| `INCIDENTIQ_JWT_SECRET` | The example placeholder is for the local auth-disabled setup. If you enable authentication, generate a separate random value using the PowerShell command above. |
| `INCIDENTIQ_USERS_JSON` | Leave blank with authentication disabled. With authentication enabled, generate a password hash using `python security.py`, then configure a JSON object containing each username, its `password_hash`, and a role such as `operator`, `oncall`, or `admin`. |
| `INCIDENTIQ_RATE_LIMIT_PER_MINUTE` | Maximum API requests per client per minute. Keep `120` unless you have a reason to change it. |
| `GRAFANA_ADMIN_PASSWORD` | Choose a local Grafana sign-in password. The example password is only for a local demo. |
| `CADDY_DOMAIN` | Keep `localhost` for local use. For the optional Caddy edge profile, enter a domain you control and point its DNS record to the server running Compose. It is not needed for a first run. |
| `INCIDENTIQ_GITHUB_REPOSITORY` | Leave blank to use this project's local Git history. For another repository, enter `owner/repository`, which you can read from its GitHub URL. |
| `GITHUB_TOKEN` | Leave blank for a public repository or local history. For a private repository, create a fine-grained token in GitHub **Settings → Developer settings → Personal access tokens**. Grant only read access needed by this app, including **Contents: read** and **Deployments: read**. See [GitHub's token guide](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens). |

The project also has optional model keys outside the section above. Get `GEMINI_API_KEY` or `GOOGLE_API_KEY` from [Google AI Studio](https://ai.google.dev/gemini-api/docs/get-started). Get `GROQ_API_KEY` from [Groq Console](https://console.groq.com/keys). Model keys are only needed for model-backed assistant or ADK features. The standard incident workflow uses local specialists and does not need them.

In Compose, some service addresses are set directly by `compose.yaml`. The API uses the Compose service names `prometheus`, `qdrant`, and `redis`. Those names work inside the Docker network and are different from the Windows host URLs shown for browser access.

To start A2A servers on the Windows host, use a separate terminal for each command:

~~~powershell
python a2a_server.py logs
python a2a_server.py database
python a2a_server.py github
python a2a_server.py monitoring
~~~

For a host-run API, the matching base URLs are `http://127.0.0.1:8201` through `http://127.0.0.1:8204`. The server's Agent Card publishes the JSON-RPC address used by the workflow.

For optional real authentication, run `python security.py` and enter the password twice to print its Argon2 hash. Then put the username, hash, and role in `INCIDENTIQ_USERS_JSON`. For example:

~~~dotenv
INCIDENTIQ_AUTH_ENABLED=1
INCIDENTIQ_JWT_SECRET=<your-separate-random-secret>
INCIDENTIQ_USERS_JSON='{"learner":{"password_hash":"<paste-the-generated-hash>","role":"admin"}}'
~~~

Replace both placeholders. Use a role of `oncall` for approval and remediation permissions, or `admin` for all local demo permissions. After changing environment settings, recreate the API container with `docker compose up -d --force-recreate api`. Keep authentication disabled for the first local run if you do not need named accounts.

### Build and start

Run these commands from the project root:

~~~powershell
docker compose up --build -d
docker compose ps
~~~

The first build downloads container images and installs packages, so it may take a few minutes. The React dashboard is built into the API image.

Check the API:

~~~powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/health/ready
~~~

Open these local pages:

| Page | Address | Notes |
| --- | --- | --- |
| IncidentIQ dashboard | http://127.0.0.1:8000 | Create and review incidents |
| API docs | http://127.0.0.1:8000/docs | Interactive endpoint reference |
| Prometheus | http://127.0.0.1:9090 | Metrics collection |
| Grafana | http://127.0.0.1:3000 | Username `admin`; password is `GRAFANA_ADMIN_PASSWORD` from `.env` |
| Qdrant | http://127.0.0.1:6333 | Vector database API |

PostgreSQL is available on host port `5433`. Redis is available to the Compose containers and is not published on a Windows host port.

### Sign in to the dashboard

The example configuration sets `INCIDENTIQ_AUTH_ENABLED=0` for local learning. Enter any non-empty username and password on the sign-in page. The app issues a local token for dashboard API requests.

This setting is for local use. Do not expose it to the public internet.

## 3. Create an incident in the dashboard

1. Sign in.
2. Select **New incident**.
3. Keep the service as `payments`, which is the service registered in this project.
4. Choose a priority and enter a description of at least five characters. Include the symptoms and when they began.
5. Select **Create incident**.
6. Select the new incident and choose **Start investigation**.
7. Wait for status `awaiting_approval`.
8. Review the report, evidence, timeline, limitations, and recommended actions.
9. Choose **Approve** or **Reject** after review. The investigation does not make a change automatically.
10. If you approved the incident and the report contains a supported action, use **Execute approved action** to run it.

The dashboard streams progress while the investigation runs. The next section shows the same sequence using PowerShell.

## 4. Incident lifecycle and endpoint order

| Step | Endpoint | Purpose |
| --- | --- | --- |
| 1 | `POST /incidents` | Register an incident. The response contains its `incident_id` and status `created`. |
| 2 | `POST /incidents/{incident_id}/investigate` | Queue the background investigation. Returns HTTP `202`. |
| 3 | `GET /incidents/{incident_id}/stream` or `GET /incidents/{incident_id}` | Follow progress. The stream uses Server-Sent Events. Poll the detail endpoint if your client does not support SSE. |
| 4 | `GET /incidents/{incident_id}/report` | Read the report after it is ready. Returns HTTP `409` while no report is available. |
| 5 | `POST /incidents/{incident_id}/approve` or `/reject` | Record one human decision when status is `awaiting_approval`. Choose one endpoint. |
| 6 | `POST /incidents/{incident_id}/remediate` | Optional. Run an action listed in the approved report, with explicit acknowledgement and an idempotency key. |

A typical status path is `created`, then `queued`, `investigating`, and `awaiting_approval`. A human decision changes it to `approved` or `rejected`. A successful remediation can change the status to `resolved`. A workflow error can end in `failed`.

The API generates an ID if you omit `incident_id`. It currently accepts only `service: "payments"`. Include `started_at` as an ISO 8601 timestamp when you know when the incident began. This helps the workflow focus evidence collection.

## 5. Complete PowerShell API example

This example runs a known simulated payment regression, registers it as an incident, waits for the report, and approves it. The sample login works with the local example setting where authentication is disabled.

Run this after the Compose API is healthy:

~~~powershell
$baseUrl = "http://127.0.0.1:8000"

$loginBody = @{ username = "learner"; password = "local-demo" } | ConvertTo-Json
$login = Invoke-RestMethod -Method Post -Uri "$baseUrl/auth/token" -ContentType "application/json" -Body $loginBody
$headers = @{ Authorization = "Bearer $($login.access_token)" }

# Capture time before the simulator writes its failure event.
$incidentStartedAt = (Get-Date).ToUniversalTime().ToString("o")

# This scenario intentionally returns HTTP 500 and records a known cause.
try {
    $null = Invoke-RestMethod -Method Post -Uri "$baseUrl/simulator/run/faulty_deployment" -Headers $headers
} catch {
    $statusCode = 0
    if ($_.Exception.Response) { $statusCode = [int]$_.Exception.Response.StatusCode }
    if ($statusCode -ne 500) { throw }
    Write-Host "Expected simulator result: HTTP 500 was reproduced."
}

$createBody = @{
    service = "payments"
    description = "Investigate the simulated payment release regression"
    priority = "HIGH"
    started_at = $incidentStartedAt
} | ConvertTo-Json

$incident = Invoke-RestMethod -Method Post -Uri "$baseUrl/incidents" -Headers $headers -ContentType "application/json" -Body $createBody
$incidentId = $incident.incident_id
Write-Host "Created incident $incidentId"

$queued = Invoke-RestMethod -Method Post -Uri "$baseUrl/incidents/$incidentId/investigate" -Headers $headers
Write-Host "Investigation status: $($queued.status)"

# Check every two seconds. The dashboard follows this using an event stream.
$terminalStatuses = @("awaiting_approval", "approved", "rejected", "resolved", "failed")
$deadline = (Get-Date).AddMinutes(3)

do {
    Start-Sleep -Seconds 2
    $current = Invoke-RestMethod -Uri "$baseUrl/incidents/$incidentId" -Headers $headers
    Write-Host "Investigation status: $($current.status)"
    if ((Get-Date) -gt $deadline) { throw "Investigation timed out. Check the API logs." }
} while ($current.status -notin $terminalStatuses)

if ($current.status -eq "failed") {
    throw "Investigation failed. Check logs with docker compose logs --tail 100 api."
}

$reportResponse = Invoke-RestMethod -Uri "$baseUrl/incidents/$incidentId/report" -Headers $headers
$reportResponse.report | ConvertTo-Json -Depth 12

# Review the report before approving.
$decisionBody = @{ comment = "Reviewed the evidence for this local learning exercise." } | ConvertTo-Json
$decision = Invoke-RestMethod -Method Post -Uri "$baseUrl/incidents/$incidentId/approve" -Headers $headers -ContentType "application/json" -Body $decisionBody
Write-Host "Decision status: $($decision.status)"
~~~

To reject instead, run this in place of the approval request:

~~~powershell
$decision = Invoke-RestMethod -Method Post -Uri "$baseUrl/incidents/$incidentId/reject" -Headers $headers -ContentType "application/json" -Body (@{ comment = "Need more evidence before approving." } | ConvertTo-Json)
~~~

### Optional remediation after approval

The shipped `restore_demo_release` action is recommended for the `faulty_deployment` demo when the report finds that simulator event. It only switches the local in-memory payment simulator to its stable release and verifies health.

Run this after approving. The endpoint checks that the incident is approved and that the action ID appears in its report.

~~~powershell
$approvedAction = $reportResponse.report.recommended_actions | Where-Object { $_.action_id -eq "restore_demo_release" } | Select-Object -First 1

if ($decision.status -eq "approved" -and $approvedAction) {
    $remediationHeaders = $headers.Clone()
    $remediationHeaders["Idempotency-Key"] = [guid]::NewGuid().ToString()
    $remediationBody = @{ action_id = $approvedAction.action_id; acknowledge_local_action = $true } | ConvertTo-Json
    Invoke-RestMethod -Method Post -Uri "$baseUrl/incidents/$incidentId/remediate" -Headers $remediationHeaders -ContentType "application/json" -Body $remediationBody
} else {
    Write-Host "No approved restore_demo_release action is available for this report."
}
~~~

The idempotency key identifies one remediation attempt. Generate a new key for a new attempt. The endpoint accepts only actions already listed in the approved report.

## 6. Endpoint reference

Use `/docs` for the full request schemas. When authentication is enabled, send `Authorization: Bearer <access_token>` with API requests. The example local settings have authentication disabled.

When authentication is enabled, approvals, simulator runs, remediation, database write and pool demos, and evaluation actions require an `oncall` or `admin` role. Knowledge ingestion requires `admin`. Configure `INCIDENTIQ_USERS_JSON` with password hashes and set `INCIDENTIQ_JWT_SECRET` to a secret at least 32 characters long. Run `python security.py` to generate an Argon2 password hash. With the example local settings, role checks use the local demo admin.

### Health and metrics

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Confirms the API process is running |
| `GET` | `/health/ready` | Shows readiness and cache backend |
| `GET` | `/metrics` | Prometheus metrics |
| `GET` | `/docs` | Interactive API documentation |
| `POST` | `/auth/token` | Obtain a bearer token |

### Incidents and simulator

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/incidents` | Register an incident |
| `GET` | `/incidents` | List recent incidents |
| `GET` | `/incidents/{incident_id}` | Read status, report data, and audit events |
| `POST` | `/incidents/{incident_id}/investigate` | Queue an investigation |
| `GET` | `/incidents/{incident_id}/stream` | Stream status and audit events |
| `GET` | `/incidents/{incident_id}/report` | Read the report |
| `POST` | `/incidents/{incident_id}/approve` | Approve and resume the workflow |
| `POST` | `/incidents/{incident_id}/reject` | Reject and resume the workflow |
| `POST` | `/incidents/{incident_id}/remediate` | Execute an approved report action |
| `GET` | `/simulator/scenarios` | List controlled demo scenarios |
| `POST` | `/simulator/run/{scenario}` | Run a named scenario |

Scenarios include `faulty_deployment`, `resource_exhaustion`, `external_api_timeout`, `incorrect_configuration`, `slow_database_query`, and `database_connection_exhaustion`. Some intentionally return HTTP `500`, `503`, or `504`. Read the response body for `outcome` and `root_cause`. The two database scenarios need PostgreSQL.

### Database and payment demo

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/database/health` | Check PostgreSQL and connection pool |
| `GET` | `/database/probes` | List sample probe rows |
| `POST` | `/database/probes` | Write a probe row |
| `POST` | `/database/pool-hold` | Hold a connection to demonstrate pool pressure |
| `POST` | `/payments` | Run the simulated payment handler |

### AI, knowledge, and evaluation

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/ai/tools` | List read-only investigation tools |
| `POST` | `/ai/chat` | Use the optional model-backed assistant |
| `GET` | `/ai/specialists` | List Google ADK specialists |
| `POST` | `/ai/specialists/{specialist}` | Run an ADK specialist |
| `POST` | `/knowledge/ingest` | Index runbooks and saved incidents |
| `GET` | `/knowledge/search?query=database%20pool` | Search indexed knowledge |
| `GET` | `/evaluation/dataset` | Read evaluation cases |
| `POST` | `/knowledge/evaluate` | Evaluate knowledge retrieval |
| `POST` | `/evaluation/score` | Score submitted predictions |
| `POST` | `/evaluation/run` | Evaluate saved incidents |
| `GET` | `/observability/summary` | Read trace and runtime summary |
| `GET` | `/observability/traces` | List recent agent traces |

The incident workflow uses local specialists and runs without a Gemini or Groq key. `/ai/chat` needs a model provider key. Google ADK specialist calls need Google credentials.

## 7. Optional local development mode

Use this mode for Python reloads or live React edits. Do not run a second API on port `8000` while the Compose API is running.

### Run the API with Python

Install Python 3.10 or newer. From the project root:

~~~powershell
Set-Location "C:\Users\hp\Desktop\Proj\IncidentIQ_AI"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
~~~

Open http://127.0.0.1:8000 for the dashboard if a frontend build exists, or http://127.0.0.1:8000/docs for the API. Docker builds the frontend automatically.

PostgreSQL is needed for `/database/*` and database simulator scenarios. To use the Compose PostgreSQL container with a local Python API, keep `.env` and set `DB_PORT=5433`. If the full Compose stack is running, stop it first. This keeps the data volumes:

~~~powershell
docker compose down
docker compose up -d postgres
~~~

If you do not want PostgreSQL, clear `DB_NAME` and `DB_USER` in `.env`. The API, incident workflow, local SQLite incident store, and local knowledge store can still run. Database evidence will be unavailable.

The example `.env.example` leaves `REDIS_URL` and `QDRANT_URL` blank. The app uses a local cache and local Qdrant storage in that mode.

### Run the React development server

Keep the API running in one terminal. Open another PowerShell terminal:

~~~powershell
Set-Location "C:\Users\hp\Desktop\Proj\IncidentIQ_AI\frontend"
npm install
npm run dev -- --host 127.0.0.1
~~~

Open http://127.0.0.1:5173. Vite proxies the dashboard API requests to `http://127.0.0.1:8000`.

On this Windows machine, Windows App Control previously blocked Rollup's native Node addon during `npm run dev`. If that happens again, use the dashboard included with the Docker Compose API at port `8000`, or ask the policy administrator to approve the local Node dependency for development.

## 8. Logs, stop, and reset data

Run these from the project root:

~~~powershell
docker compose ps
docker compose logs --tail 100 api
docker compose logs -f api
docker compose down
~~~

Press Ctrl+C to stop following logs. `docker compose down` stops containers and keeps their named data volumes. To start later, run `docker compose up -d`.

Volumes retain PostgreSQL records, incident state, Qdrant data, and dashboard data. To erase Compose data and start fresh, use the following only when you intend to delete that local data:

~~~powershell
docker compose down -v
~~~

## 9. Common issues

- **`docker` or `docker compose` is not recognized:** Install Docker Desktop, start it, and reopen PowerShell.
- **The API does not respond:** Run `docker compose ps` and `docker compose logs --tail 100 api` from the project root.
- **`DB_PASSWORD` is missing:** Check that `.env` exists next to `compose.yaml` and contains `DB_PASSWORD`.
- **Port 8000 is already in use:** Set an alternate host port in the current PowerShell window, then start Compose again. For example:

~~~powershell
$env:INCIDENTIQ_API_PORT = "8001"
docker compose up -d
~~~

Open the dashboard at `http://127.0.0.1:8001`. This changes only the Windows host port. The API still uses port `8000` inside Docker. The setting lasts for that PowerShell window and does not edit `.env`.
- **Another port is already in use:** Check ports `3000`, `5433`, `6333`, and `9090`. Stop the other local service or change its published port in `compose.yaml`.
- **A simulator request returns `500`, `503`, or `504`:** Several scenarios intentionally return these codes. Read the JSON response for details.
- **The report endpoint returns `409`:** Wait for the investigation, then poll `GET /incidents/{incident_id}` until the status is `awaiting_approval`.
- **An API request returns `401`:** With authentication enabled, log in at `/auth/token` and send the bearer token. With the example settings, any non-empty username and password work.
- **A database endpoint returns `503`:** Check that PostgreSQL is running and that `.env` has the right host port. Compose publishes it on host port `5433` and container port `5432`.

## 10. Code reading order

After the first successful run, follow the request through these files:

1. [incident_api.py](incident_api.py) handles incident creation, investigation, streaming, approval, and remediation requests.
2. [incident_store.py](incident_store.py) stores incidents and audit events.
3. [workflow.py](workflow.py) plans evidence gathering, creates the report, and pauses for human review.
4. [investigation_tools.py](investigation_tools.py) defines read-only evidence tools.
5. [remediation.py](remediation.py) contains the local action allowlist and health verification.
6. [security.py](security.py) handles tokens, roles, and rate limiting.
7. [compose.yaml](compose.yaml) and [Dockerfile](Dockerfile) define local services and the application image.

