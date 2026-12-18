"""Controlled incident scenarios exposed over the local IncidentIQ API.

Run this file as a command-line client to trigger scenarios against a running
API, for example: python incident_simulator.py run external_api_timeout
"""

import argparse
import asyncio
import json
import logging

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError

from database import (
    DB_MAX_OVERFLOW,
    DB_POOL_SIZE,
    DATABASE_URL,
    run_slow_database_query,
)
from logging_config import log_event
from metrics import record_simulation


router = APIRouter(prefix="/simulator", tags=["incident simulator"])
SCENARIOS = {
    "database_connection_exhaustion": {
        "description": "Hold every real PostgreSQL pool connection, then request one more.",
        "expected_status": 503,
        "root_cause": "Concurrent PostgreSQL work exceeds the configured SQLAlchemy pool capacity and the pool wait timeout expires.",
        "requires_postgresql": True,
    },
    "slow_database_query": {
        "description": "Run a bounded PostgreSQL pg_sleep query to make latency visible.",
        "expected_status": 200,
        "root_cause": "The database query intentionally spends the requested time waiting inside PostgreSQL.",
        "requires_postgresql": True,
    },
    "external_api_timeout": {
        "description": "Use a local delayed dependency stand-in; no external network request is made.",
        "expected_status": 504,
        "root_cause": "The simulated dependency delay exceeds the configured client timeout.",
        "requires_postgresql": False,
    },
    "resource_exhaustion": {
        "description": "Send a concurrent burst through the existing two-slot payment demo pool.",
        "expected_status": 500,
        "root_cause": "Three concurrent payment requests compete for two in-memory processing slots; the third is rejected.",
        "requires_postgresql": False,
    },
    "incorrect_configuration": {
        "description": "Validate a deliberately invalid simulated pool-size setting without changing the real app configuration.",
        "expected_status": 503,
        "root_cause": "The simulated database pool size is zero, below the required minimum of one.",
        "requires_postgresql": False,
    },
    "faulty_deployment": {
        "description": "Act as a marked demo release containing an intentional payment regression.",
        "expected_status": 500,
        "root_cause": "The simulated release demo-bad-release intentionally returns a payment failure.",
        "requires_postgresql": False,
    },
}


class ScenarioSettings(BaseModel):
    hold_seconds: float = Field(default=1.25, gt=0, le=5)
    dependency_delay_seconds: float = Field(default=1.0, gt=0, le=5)
    dependency_timeout_seconds: float = Field(default=0.2, gt=0, le=3)


def _record(scenario, outcome, root_cause, **fields):
    record_simulation(scenario, outcome)
    level = (
        logging.ERROR
        if outcome in {"failure_reproduced", "setup_failed", "not_reproduced"}
        else logging.WARNING
    )
    log_event(
        "incident_simulation",
        level=level,
        scenario=scenario,
        outcome=outcome,
        root_cause=root_cause,
        **fields,
    )


def _failure(scenario, status_code, **details):
    root_cause = SCENARIOS[scenario]["root_cause"]
    _record(scenario, "failure_reproduced", root_cause)
    raise HTTPException(
        status_code=status_code,
        detail={
            "scenario": scenario,
            "outcome": "failure_reproduced",
            "root_cause": root_cause,
            **details,
        },
    )


@router.get("/scenarios")
def list_scenarios():
    return {"scenarios": SCENARIOS}


@router.post("/run/{scenario}")
async def run_scenario(
    scenario: str,
    request: Request,
    settings: ScenarioSettings = ScenarioSettings(),
):
    if scenario not in SCENARIOS:
        raise HTTPException(
            status_code=404,
            detail={"message": "Unknown scenario", "available": list(SCENARIOS)},
        )

    if scenario == "database_connection_exhaustion":
        if DATABASE_URL is None:
            _record(scenario, "setup_failed", "PostgreSQL is not configured for this app.")
            raise HTTPException(
                status_code=503,
                detail={
                    "scenario": scenario,
                    "outcome": "setup_failed",
                    "root_cause": "PostgreSQL is not configured for this app.",
                    "next_step": "Configure the existing local PostgreSQL connection, then restart FastAPI.",
                },
            )

        attempt_count = DB_POOL_SIZE + DB_MAX_OVERFLOW + 1
        results = await asyncio.gather(
            *(
                asyncio.to_thread(run_slow_database_query, settings.hold_seconds)
                for _ in range(attempt_count)
            ),
            return_exceptions=True,
        )
        timeouts = [
            result
            for result in results
            if isinstance(result, SQLAlchemyTimeoutError)
        ]
        other_errors = [
            result
            for result in results
            if isinstance(result, Exception)
            and not isinstance(result, SQLAlchemyTimeoutError)
        ]
        completed = len(results) - len(timeouts) - len(other_errors)

        if timeouts:
            _failure(
                scenario,
                503,
                pool_capacity=DB_POOL_SIZE + DB_MAX_OVERFLOW,
                attempts=attempt_count,
                completed_queries=completed,
                pool_timeouts=len(timeouts),
            )
        if other_errors:
            _record(scenario, "setup_failed", "The configured PostgreSQL service could not complete the scenario.")
            raise HTTPException(
                status_code=503,
                detail={
                    "scenario": scenario,
                    "outcome": "setup_failed",
                    "root_cause": "The configured PostgreSQL service could not complete the scenario.",
                    "error_types": sorted({type(error).__name__ for error in other_errors}),
                },
            )

        root_cause = "The expected pool timeout did not occur; check pool size, overflow, timeout, and hold duration."
        _record(scenario, "not_reproduced", root_cause)
        raise HTTPException(
            status_code=500,
            detail={
                "scenario": scenario,
                "outcome": "not_reproduced",
                "root_cause": root_cause,
                "attempts": attempt_count,
                "completed_queries": completed,
                "pool_timeouts": 0,
            },
        )

    if scenario == "slow_database_query":
        if DATABASE_URL is None:
            _record(scenario, "setup_failed", "PostgreSQL is not configured for this app.")
            raise HTTPException(
                status_code=503,
                detail={
                    "scenario": scenario,
                    "outcome": "setup_failed",
                    "root_cause": "PostgreSQL is not configured for this app.",
                },
            )
        try:
            await asyncio.to_thread(run_slow_database_query, settings.hold_seconds)
        except Exception as error:
            _record(scenario, "setup_failed", "PostgreSQL could not execute the slow-query scenario.")
            raise HTTPException(
                status_code=503,
                detail={
                    "scenario": scenario,
                    "outcome": "setup_failed",
                    "root_cause": "PostgreSQL could not execute the slow-query scenario.",
                    "error_type": type(error).__name__,
                },
            ) from error

        root_cause = SCENARIOS[scenario]["root_cause"]
        _record(scenario, "slow_query_completed", root_cause, hold_seconds=settings.hold_seconds)
        return {
            "scenario": scenario,
            "outcome": "slow_query_completed",
            "root_cause": root_cause,
            "held_seconds": settings.hold_seconds,
        }

    if scenario == "external_api_timeout":
        try:
            await asyncio.wait_for(
                asyncio.sleep(settings.dependency_delay_seconds),
                timeout=settings.dependency_timeout_seconds,
            )
        except asyncio.TimeoutError:
            _failure(
                scenario,
                504,
                dependency_delay_seconds=settings.dependency_delay_seconds,
                dependency_timeout_seconds=settings.dependency_timeout_seconds,
            )
        root_cause = (
            "The simulated dependency responded before the configured timeout, "
            "so this run did not reproduce a failure."
        )
        _record(scenario, "not_reproduced", root_cause)
        return {"scenario": scenario, "outcome": "not_reproduced", "root_cause": root_cause}

    if scenario == "resource_exhaustion":
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=request.app),
            base_url="http://incidentiq.local",
        ) as client:
            responses = await asyncio.gather(
                *(
                    client.post(
                        "/payments",
                        json={"order_id": f"sim-{index}", "amount_paise": 100},
                    )
                    for index in range(3)
                )
            )
        statuses = sorted(response.status_code for response in responses)
        if 500 in statuses:
            _failure(scenario, 500, payment_status_codes=statuses)
        root_cause = "The payment demo pool had enough capacity for this run, so the overload was not reproduced."
        _record(scenario, "not_reproduced", root_cause)
        return {
            "scenario": scenario,
            "outcome": "not_reproduced",
            "root_cause": root_cause,
            "payment_status_codes": statuses,
        }

    if scenario == "incorrect_configuration":
        simulated_pool_size = 0
        if simulated_pool_size < 1:
            _failure(scenario, 503, setting="DB_POOL_SIZE", simulated_value=simulated_pool_size)

    if scenario == "faulty_deployment":
        release = "demo-bad-release"
        import main

        main.SIMULATED_RELEASE = release
        _failure(scenario, 500, simulated_release=release)

    raise HTTPException(status_code=500, detail="Scenario handler is incomplete.")


async def _call_api(base_url, action, scenario=None):
    async with httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=15) as client:
        if action == "list":
            response = await client.get("/simulator/scenarios")
        else:
            response = await client.post(f"/simulator/run/{scenario}")
    print(f"HTTP {response.status_code}")
    print(json.dumps(response.json(), indent=2))
    if action == "run" and response.status_code in (200, 500, 503, 504):
        return
    response.raise_for_status()


def main():
    parser = argparse.ArgumentParser(
        description="Run a local IncidentIQ incident scenario."
    )
    parser.add_argument("action", choices=("list", "run"))
    parser.add_argument("scenario", nargs="?", choices=tuple(SCENARIOS))
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    arguments = parser.parse_args()

    if arguments.action == "run" and not arguments.scenario:
        parser.error("run requires a scenario name; use the 'list' action to see scenarios")
    if arguments.action == "list" and arguments.scenario:
        parser.error("list does not take a scenario name")
    asyncio.run(_call_api(arguments.base_url, arguments.action, arguments.scenario))


if __name__ == "__main__":
    main()
