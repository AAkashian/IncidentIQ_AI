import asyncio
import logging
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from logging_config import (
    configure_logging,
    correlation_id_context,
    log_event,
    normalize_request_id,
    request_id_context,
)


configure_logging()

app = FastAPI(title="IncidentIQ")
PAYMENT_PROCESSING_SECONDS = 0.05


class Payment(BaseModel):
    order_id: str
    amount_paise: int = Field(gt=0, strict=True)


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

    log_event(
        "request_started",
        level=logging.DEBUG,
        method=request.method,
        path=request.url.path,
    )

    try:
        response = await call_next(request)
    except Exception:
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
        request_id_context.reset(request_token)
        correlation_id_context.reset(correlation_token)


@app.get("/health")
async def health():
    return {"process": "running"}


@app.post("/payments")
async def pay(payment: Payment, request: Request):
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
