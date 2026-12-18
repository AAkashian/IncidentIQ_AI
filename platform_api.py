"""Knowledge, evaluation, and AI observability endpoints."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from security import require_roles

router = APIRouter(tags=["AI platform"])


class EvaluationScoreRequest(BaseModel):
    predictions: list[dict[str, Any]] = Field(max_length=100)


@router.post("/knowledge/ingest")
async def ingest_knowledge(user: dict[str, str] = Depends(require_roles("admin"))):
    import asyncio
    from knowledge_base import ingest_directory, ingest_historical_incidents

    files = await asyncio.to_thread(ingest_directory)
    incidents = await asyncio.to_thread(ingest_historical_incidents)
    return {"ok": files.get("ok") and incidents.get("ok"), "runbooks": files, "incidents": incidents}


@router.get("/knowledge/search")
async def search_knowledge_endpoint(
    query: str = Query(min_length=1, max_length=2000),
    service: str | None = Query(default=None, max_length=64),
    document_type: Literal["historical_incident", "runbook", "knowledge"] | None = None,
    limit: int = Query(default=5, ge=1, le=20),
):
    import asyncio
    from knowledge_base import search_knowledge

    result = await asyncio.to_thread(search_knowledge, query, service=service, document_type=document_type, limit=limit)
    if not result.get("ok"):
        raise HTTPException(status_code=503, detail=result.get("error", "Knowledge search is unavailable."))
    return result


@router.get("/evaluation/dataset")
async def get_evaluation_dataset():
    from evaluation import load_dataset

    return {"cases": load_dataset()}


@router.post("/knowledge/evaluate")
async def evaluate_retrieval(user: dict[str, str] = Depends(require_roles("oncall", "admin"))):
    import asyncio
    from knowledge_base import ensure_seeded, retrieval_evaluate
    from evaluation import load_dataset

    await asyncio.to_thread(ensure_seeded)
    cases = [
        {"query": item.get("description", ""), "service": item.get("service"), "expected_source": (item.get("expected_citations") or [""])[0]}
        for item in load_dataset()
    ]
    return retrieval_evaluate(cases)


@router.post("/evaluation/score")
async def score_evaluation(body: EvaluationScoreRequest, user: dict[str, str] = Depends(require_roles("oncall", "admin"))):
    import os
    from evaluation import evaluate_predictions, llm_judge, load_dataset

    result = evaluate_predictions(load_dataset(), body.predictions)
    if os.getenv("INCIDENTIQ_ENABLE_LLM_JUDGE", "0").casefold() in {"1", "true", "yes"}:
        result["llm_judge"] = [
            {"case_id": item.get("case_id"), **(await llm_judge(item.get("report", {})))}
            for item in body.predictions[:20]
            if isinstance(item.get("report"), dict)
        ]
    return result


@router.post("/evaluation/run")
async def run_evaluation(user: dict[str, str] = Depends(require_roles("oncall", "admin"))):
    from evaluation import evaluate_saved_incidents

    return await evaluate_saved_incidents()


@router.get("/observability/summary")
async def get_observability_summary():
    from cache import cache_backend
    from observability import trace_summary
    from resilience import breaker_snapshot

    return {**trace_summary(), "cache_backend": cache_backend(), "circuit_breakers": breaker_snapshot()}


@router.get("/observability/traces")
async def get_observability_traces(limit: int = Query(default=100, ge=1, le=1000)):
    from observability import recent_traces

    return {"traces": recent_traces(limit)}
