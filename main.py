import asyncio
import logging
import os
import time
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from database import (
    ConnectionProbe,
    database_health,
    database_pool_status,
    get_db,
)
from logging_config import (
    configure_logging,
    correlation_id_context,
    log_event,
    normalize_request_id,
    request_id_context,
)
from incident_simulator import router as incident_simulator_router
from incident_api import router as incident_api_router
from auth_api import router as auth_api_router
from platform_api import router as platform_api_router
from ai_api import router as ai_api_router
from metrics import (
    HTTP_REQUESTS,
    HTTP_REQUEST_DURATION,
    HTTP_REQUESTS_IN_PROGRESS,
    metrics_app,
)
from security import AuthenticationMiddleware, RateLimitMiddleware, get_current_user, require_roles


configure_logging()

app = FastAPI(title="IncidentIQ")
app.add_middleware(
    RateLimitMiddleware,
    requests_per_minute=int(os.getenv("INCIDENTIQ_RATE_LIMIT_PER_MINUTE", "120")),
    login_per_minute=10,
)
app.add_middleware(AuthenticationMiddleware)
app.mount("/metrics", metrics_app, name="prometheus-metrics")
app.include_router(auth_api_router)
app.include_router(incident_simulator_router, dependencies=[Depends(require_roles("oncall", "admin"))])
app.include_router(incident_api_router)
app.include_router(ai_api_router)
app.include_router(platform_api_router)
PAYMENT_PROCESSING_SECONDS = 0.05


class Payment(BaseModel):
    order_id: str
    amount_paise: int = Field(gt=0, strict=True)


class PoolHoldRequest(BaseModel):
    seconds: float = Field(default=1.25, gt=0, le=10)


class ProbeRequest(BaseModel):
    label: str = Field(min_length=1, max_length=100)


class DemoPool:
    capacity = 2

    def __init__(self):
        self.in_use = 0

    def acquire(self):
        if self.in_use >= self.capacity:
            return False

        self.in_use += 1
        return True

    def release(self):
        self.in_use -= 1


pool = DemoPool()
SIMULATED_RELEASE = "stable"


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    request_id = normalize_request_id(request.headers.get("x-request-id")) or uuid4().hex
    correlation_id = (
        normalize_request_id(request.headers.get("x-correlation-id")) or request_id
    )
    request.state.request_id = request_id
    request.state.correlation_id = correlation_id

    request_token = request_id_context.set(request_id)
    correlation_token = correlation_id_context.set(correlation_id)
    started_at = time.perf_counter()
    is_metrics_scrape = request.url.path == "/metrics" or request.url.path.startswith("/metrics/")
    status_code = 500

    if not is_metrics_scrape:
        HTTP_REQUESTS_IN_PROGRESS.labels(method=request.method).inc()

    if not is_metrics_scrape:
        log_event(
            "request_started",
            level=logging.DEBUG,
            method=request.method,
            path=request.url.path,
        )

    try:
        response = await call_next(request)
        status_code = response.status_code
    except Exception:
        if not is_metrics_scrape:
            log_event(
                "request_failed",
                level=logging.ERROR,
                exc_info=True,
                method=request.method,
                path=request.url.path,
                status_code=500,
                duration_ms=round((time.perf_counter() - started_at) * 1000, 3),
            )
        raise
    else:
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Correlation-ID"] = correlation_id

        if not is_metrics_scrape:
            status_level = (
                logging.ERROR
                if response.status_code >= 500
                else logging.WARNING
                if response.status_code >= 400
                else logging.INFO
            )
            log_event(
                "request_completed",
                level=status_level,
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=round((time.perf_counter() - started_at) * 1000, 3),
            )
        return response
    finally:
        if not is_metrics_scrape:
            route = request.scope.get("route")
            route_name = getattr(route, "path", "unmatched") or "unmatched"
            HTTP_REQUESTS.labels(
                method=request.method,
                route=route_name,
                status_code=str(status_code),
            ).inc()
            HTTP_REQUEST_DURATION.labels(
                method=request.method,
                route=route_name,
            ).observe(time.perf_counter() - started_at)
            HTTP_REQUESTS_IN_PROGRESS.labels(method=request.method).dec()
        request_id_context.reset(request_token)
        correlation_id_context.reset(correlation_token)


@app.get("/health")
async def health():
    return {"process": "running"}


@app.get("/health/ready")
async def readiness():
    from cache import cache_backend

    return {"ready": True, "process": "running", "cache": cache_backend()}


@app.get("/database/health")
def database_health_endpoint(session: Session = Depends(get_db)):
    return {
        "database": "postgresql",
        "result": database_health(session),
        "pool": database_pool_status(),
    }


@app.post("/database/pool-hold")
def hold_database_connection(
    body: PoolHoldRequest,
    session: Session = Depends(get_db),
    user: dict[str, str] = Depends(require_roles("oncall", "admin")),
):
    # pg_sleep keeps a real PostgreSQL connection checked out from the
    # SQLAlchemy pool so a concurrent burst can exhaust the configured pool.
    session.execute(text("SELECT pg_sleep(:seconds)"), {"seconds": body.seconds})
    return {"status": "connection_released_on_completion", "held_seconds": body.seconds}


@app.post("/database/probes", status_code=201)
def create_database_probe(
    body: ProbeRequest,
    session: Session = Depends(get_db),
    user: dict[str, str] = Depends(require_roles("oncall", "admin")),
):
    probe = ConnectionProbe(label=body.label)
    session.add(probe)
    session.flush()
    log_event(
        "database_probe_created",
        level=logging.INFO,
        probe_id=probe.id,
    )
    return {"id": probe.id, "label": probe.label}


@app.get("/database/probes")
def list_database_probes(session: Session = Depends(get_db)):
    probes = session.scalars(
        select(ConnectionProbe).order_by(ConnectionProbe.id.desc()).limit(20)
    ).all()
    return [
        {
            "id": probe.id,
            "label": probe.label,
            "created_at": probe.created_at,
        }
        for probe in probes
    ]


@app.post("/payments")
async def pay(payment: Payment, request: Request, user: dict[str, str] = Depends(get_current_user)):
    request_id = request.state.request_id
    correlation_id = request.state.correlation_id

    log_event(
        "payment_started",
        level=logging.INFO,
        in_use=pool.in_use,
        capacity=pool.capacity,
    )

    if not pool.acquire():
        log_event(
            "pool_exhausted",
            level=logging.ERROR,
            in_use=pool.in_use,
            capacity=pool.capacity,
        )

        raise HTTPException(
            status_code=500,
            detail={
                "message": "Payment processing failed",
                "request_id": request_id,
                "correlation_id": correlation_id,
            },
        )

    try:
        log_event(
            "slot_acquired",
            level=logging.DEBUG,
            in_use=pool.in_use,
            capacity=pool.capacity,
        )
        # Hold the simulated slot long enough for concurrent requests to
        # reproduce pool exhaustion in a deterministic local scenario.
        await asyncio.sleep(PAYMENT_PROCESSING_SECONDS)

        if SIMULATED_RELEASE == "demo-bad-release":
            log_event(
                "faulty_release_payment",
                level=logging.ERROR,
                release=SIMULATED_RELEASE,
                order_id=payment.order_id,
            )
            raise HTTPException(status_code=500, detail={"message": "Payment failed in the simulated faulty release", "release": SIMULATED_RELEASE})

        return {
            "order_id": payment.order_id,
            "status": "simulated_success",
            "request_id": request_id,
            "correlation_id": correlation_id,
        }

    finally:
        pool.release()
        log_event(
            "slot_released",
            level=logging.DEBUG,
            in_use=pool.in_use,
            capacity=pool.capacity,
        )


@app.on_event("startup")
async def recover_workflows():
    from incident_api import recover_pending_investigations

    await recover_pending_investigations()


from pathlib import Path
from fastapi.staticfiles import StaticFiles

_frontend_dist = Path(__file__).resolve().parent / "frontend" / "dist"
if _frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(_frontend_dist), html=True), name="frontend")
