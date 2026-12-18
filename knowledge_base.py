"""Historical incident RAG backed by Qdrant with hybrid retrieval and citations."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5


PROJECT_DIRECTORY = Path(__file__).resolve().parent
DEFAULT_KNOWLEDGE_DIRECTORY = PROJECT_DIRECTORY / "knowledge"
CHUNK_SIZE = 900
CHUNK_OVERLAP = 120
_client = None
_embedding = None
_embedding_backend: str | None = None

_TOKEN_RE = re.compile(r"[a-z0-9_./:-]+", re.I)
_SECRET_RE = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization)\b\s*[:=]\s*([^\s,;]+)"
)


def _redact(text: str) -> str:
    text = _SECRET_RE.sub(lambda match: f"{match.group(1)}=[REDACTED]", text)
    text = re.sub(r"(?i)bearer\s+[A-Za-z0-9._~+/-]+=*", "Bearer [REDACTED]", text)
    text = re.sub(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "[EMAIL REDACTED]", text, flags=re.I)
    text = re.sub(r"\b(?:\d[ -]*?){13,19}\b", "[CARD REDACTED]", text)
    return text[:100_000]


def _tokens(text: str) -> list[str]:
    return [token.casefold() for token in _TOKEN_RE.findall(text) if len(token) > 1]


def _split_text(text: str, *, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    clean = _redact(text).strip()
    if not clean:
        return []
    chunks = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + chunk_size)
        if end < len(clean):
            boundary = max(clean.rfind("\n", start, end), clean.rfind(". ", start, end))
            if boundary > start + chunk_size // 2:
                end = boundary + 1
        piece = clean[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(clean):
            break
        start = max(start + 1, end - overlap)
    return chunks


def _hash_embedding(text: str, dimensions: int = 384) -> list[float]:
    """Deterministic offline fallback; FastEmbed is preferred for semantic search."""
    features = _tokens(text)
    features += [f"{a}_{b}" for a, b in zip(features, features[1:])]
    vector = [0.0] * dimensions
    for feature in features:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest[:4], "big") % dimensions
        vector[value] += 1.0 if digest[4] & 1 else -1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def _fastembed_model():
    global _embedding, _embedding_backend
    if _embedding is not None:
        return _embedding
    from fastembed import TextEmbedding

    model_name = os.getenv("INCIDENTIQ_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    _embedding = TextEmbedding(model_name=model_name)
    model_slug = re.sub(r"[^a-z0-9]+", "_", model_name.casefold()).strip("_")[:40]
    _embedding_backend = "fastembed-" + (model_slug or "configured")
    return _embedding


def _embed(texts: list[str]) -> list[list[float]]:
    global _embedding_backend
    if not texts:
        return []
    from cache import get_json, set_json

    provider = os.getenv("INCIDENTIQ_EMBEDDING_PROVIDER", "fastembed").casefold()
    model_label = os.getenv("INCIDENTIQ_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    cache_prefix = f"incidentiq:embedding:{provider}:{model_label}:"
    keys = [cache_prefix + hashlib.sha256(text.encode("utf-8")).hexdigest() for text in texts]
    cached = [get_json(key) for key in keys]
    missing = [index for index, value in enumerate(cached) if not isinstance(value, list)]
    if not missing:
        if provider == "fastembed":
            model_slug = re.sub(r"[^a-z0-9]+", "_", model_label.casefold()).strip("_")[:40]
            _embedding_backend = "fastembed-" + (model_slug or "configured")
        else:
            _embedding_backend = "hash-v1"
        return [[float(item) for item in vector] for vector in cached]
    if os.getenv("INCIDENTIQ_EMBEDDING_PROVIDER", "fastembed").casefold() == "fastembed":
        try:
            model = _fastembed_model()
            calculated = [list(map(float, row)) for row in model.embed([texts[index] for index in missing])]
            for index, vector in zip(missing, calculated):
                cached[index] = vector
                set_json(keys[index], vector, ttl_seconds=7 * 86400)
            return [[float(item) for item in vector] for vector in cached]
        except Exception:
            _embedding_backend = "hash-v1"
            # If the semantic model is unavailable, use a distinct cache namespace.
            vectors = [_hash_embedding(text) for text in texts]
            for text, vector in zip(texts, vectors):
                set_json("incidentiq:embedding:hash-v1:" + hashlib.sha256(text.encode("utf-8")).hexdigest(), vector, ttl_seconds=7 * 86400)
            return vectors
    _embedding_backend = "hash-v1"
    vectors = [_hash_embedding(text) for text in texts]
    for text, vector in zip(texts, vectors):
        set_json("incidentiq:embedding:hash-v1:" + hashlib.sha256(text.encode("utf-8")).hexdigest(), vector, ttl_seconds=7 * 86400)
    return vectors


def _collection_name() -> str:
    # Do not mix embeddings from different backends in one vector space.
    backend = _embedding_backend or (
        "fastembed-minilm-l6-v2"
        if os.getenv("INCIDENTIQ_EMBEDDING_PROVIDER", "fastembed").casefold() == "fastembed"
        else "hash-v1"
    )
    return "incidentiq_" + backend.replace("-", "_")


def _qdrant_client():
    global _client
    if _client is not None:
        return _client
    from qdrant_client import QdrantClient

    url = os.getenv("QDRANT_URL", "").strip()
    api_key = os.getenv("QDRANT_API_KEY", "").strip() or None
    if url:
        _client = QdrantClient(url=url, api_key=api_key, timeout=5)
    else:
        state = Path(os.getenv("INCIDENTIQ_STATE_DIR", str(PROJECT_DIRECTORY / "state")))
        state.mkdir(parents=True, exist_ok=True)
        _client = QdrantClient(path=str(state / "qdrant"))
    return _client


def _ensure_collection(client, vector_size: int) -> str:
    from qdrant_client import models

    name = _collection_name()
    if not client.collection_exists(name):
        client.create_collection(
            collection_name=name,
            vectors_config=models.VectorParams(size=vector_size, distance=models.Distance.COSINE),
        )
        client.create_payload_index(collection_name=name, field_name="service", field_schema=models.PayloadSchemaType.KEYWORD)
        client.create_payload_index(collection_name=name, field_name="document_type", field_schema=models.PayloadSchemaType.KEYWORD)
    return name


def _safe_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    allowed = {"service", "incident_id", "document_type", "created_at", "source", "tags"}
    result = {}
    for key, value in (metadata or {}).items():
        if key in allowed and isinstance(value, (str, int, float, bool, list)):
            result[key] = value
    return result


def ingest_document(
    *, source_id: str, title: str, text: str, metadata: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Chunk and idempotently upsert one sanitized document."""
    clean_text = _redact(text)
    chunks = _split_text(clean_text)
    if not chunks:
        return {"ok": False, "source_id": source_id, "chunks": 0, "error": "Document is empty."}
    try:
        from qdrant_client import models

        vectors = _embed(chunks)
        client = _qdrant_client()
        collection = _ensure_collection(client, len(vectors[0]))
        rows = []
        base_metadata = _safe_metadata(metadata)
        for index, (chunk, vector) in enumerate(zip(chunks, vectors)):
            chunk_id = str(uuid5(NAMESPACE_URL, f"{source_id}:{index}"))
            rows.append(models.PointStruct(
                id=chunk_id,
                vector=vector,
                payload={
                    **base_metadata,
                    "source_id": source_id,
                    "title": title[:300],
                    "chunk_index": index,
                    "text": chunk,
                    "embedding_backend": _embedding_backend or "unknown",
                },
            ))
        client.upsert(collection_name=collection, points=rows, wait=True)
        return {"ok": True, "source_id": source_id, "chunks": len(rows), "collection": collection}
    except Exception as error:
        return {"ok": False, "source_id": source_id, "chunks": 0, "error": f"Knowledge ingestion failed ({type(error).__name__})."}


def ingest_directory(directory: str | Path | None = None) -> dict[str, Any]:
    """Load Markdown, text, and JSON documents from the configured knowledge root."""
    root = Path(directory or os.getenv("INCIDENTIQ_KNOWLEDGE_DIR", str(DEFAULT_KNOWLEDGE_DIRECTORY))).resolve()
    results = []
    if not root.exists():
        return {"ok": True, "ingested": 0, "results": [], "message": "Knowledge directory does not exist yet."}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.casefold() not in {".md", ".txt", ".json"}:
            continue
        try:
            resolved = path.resolve()
            if root not in resolved.parents:
                continue
            raw = resolved.read_text(encoding="utf-8")
            if resolved.suffix.casefold() == ".json":
                raw = json.dumps(json.loads(raw), ensure_ascii=False, indent=2)
            relative = resolved.relative_to(root).as_posix()
            results.append(ingest_document(
                source_id=f"file:{relative}",
                title=resolved.stem.replace("_", " "),
                text=raw,
                metadata={"document_type": "runbook" if "runbook" in relative.casefold() else "knowledge", "source": relative, "service": "payments"},
            ))
        except (OSError, UnicodeError, json.JSONDecodeError):
            results.append({"ok": False, "source_id": str(path.name), "error": "Document could not be read or parsed."})
    return {"ok": all(item.get("ok") for item in results), "ingested": sum(item.get("chunks", 0) for item in results), "results": results}


def ingest_historical_incidents(limit: int = 500) -> dict[str, Any]:
    try:
        import incident_store

        incidents = incident_store.list_incidents(limit)
    except Exception as error:
        return {"ok": False, "ingested": 0, "error": f"Incident history unavailable ({type(error).__name__})."}
    results = []
    for incident in incidents:
        report = incident.get("report") or {}
        parts = [
            f"Incident: {incident.get('incident_id')}",
            f"Service: {incident.get('service')}",
            f"Priority: {incident.get('priority')}",
            f"Description: {incident.get('description')}",
            f"Status: {incident.get('status')}",
            f"Summary: {report.get('summary', '')}",
        ]
        root_cause = report.get("root_cause") or {}
        if root_cause:
            parts.append(f"Root cause: {root_cause.get('cause', '')}")
            parts.append(f"Evidence references: {', '.join(root_cause.get('evidence_refs', []))}")
        for action in report.get("recommended_actions", []):
            parts.append(f"Recommended action: {action.get('action', '')}")
        results.append(ingest_document(
            source_id=f"incident:{incident['incident_id']}",
            title=f"Historical incident {incident['incident_id']}",
            text="\n".join(parts),
            metadata={
                "document_type": "historical_incident",
                "incident_id": incident["incident_id"],
                "service": incident.get("service", "unknown"),
                "created_at": incident.get("created_at", ""),
            },
        ))
    return {"ok": all(item.get("ok") for item in results), "ingested": sum(item.get("chunks", 0) for item in results), "documents": len(results), "results": results}


def _rewrite_query(query: str) -> str:
    """Small transparent query expansion; avoids sending incident data to a second model."""
    words = _tokens(query)
    aliases = {
        "timeout": ["deadline", "slow", "latency"],
        "pool": ["connection", "capacity", "exhaustion"],
        "error": ["failure", "exception", "5xx"],
        "deploy": ["release", "rollout", "commit"],
    }
    expanded = list(words)
    for word in words:
        for key, additions in aliases.items():
            if word.startswith(key):
                expanded.extend(additions)
    return " ".join(dict.fromkeys(expanded))[:2000]


def _lexical_rank(query: str, payloads: list[dict[str, Any]], limit: int) -> list[tuple[str, float, dict[str, Any]]]:
    q = set(_tokens(_rewrite_query(query)))
    if not q or not payloads:
        return []
    document_tokens = [Counter(_tokens(str(item.get("text", "")))) for item in payloads]
    n = len(payloads)
    df = Counter(token for document in document_tokens for token in document)
    scored: dict[str, tuple[float, dict[str, Any]]] = {}
    for index, (payload, counts) in enumerate(zip(payloads, document_tokens)):
        score = 0.0
        length = sum(counts.values()) or 1
        for token in q:
            frequency = counts.get(token, 0)
            if frequency:
                idf = math.log(1 + (n - df[token] + 0.5) / (df[token] + 0.5))
                score += idf * frequency * 2.2 / (frequency + 1.2 * (0.25 + 0.75 * length / 120))
        if score:
            source_id = str(payload.get("source_id", index))
            if source_id not in scored or score > scored[source_id][0]:
                scored[source_id] = (score, payload)
    return [(source_id, score, payload) for source_id, (score, payload) in sorted(scored.items(), key=lambda item: item[1][0], reverse=True)[:limit]]


def search_knowledge(
    query: str,
    *,
    limit: int = 5,
    service: str | None = None,
    document_type: str | None = None,
) -> dict[str, Any]:
    """Hybrid semantic + BM25-style retrieval, reciprocal-rank fusion, citations."""
    query = query.strip()
    if not query:
        return {"ok": False, "query": query, "results": [], "error": "query cannot be empty."}
    if not 1 <= limit <= 20:
        return {"ok": False, "query": query, "results": [], "error": "limit must be between 1 and 20."}
    try:
        from qdrant_client import models

        client = _qdrant_client()
        dense_vector = _embed([_rewrite_query(query)])[0]
        collection = _ensure_collection(client, len(dense_vector))
        must = []
        if service:
            must.append(models.FieldCondition(key="service", match=models.MatchValue(value=service)))
        if document_type:
            must.append(models.FieldCondition(key="document_type", match=models.MatchValue(value=document_type)))
        query_filter = models.Filter(must=must) if must else None
        points = client.query_points(
            collection_name=collection,
            query=dense_vector,
            query_filter=query_filter,
            limit=max(20, limit * 4),
            with_payload=True,
        ).points
        dense = [(point.payload or {}, float(point.score)) for point in points]
        # Keyword ranking runs over all matching chunks, so rare exact terms survive hybrid fusion.
        scroll = client.scroll(collection_name=collection, scroll_filter=query_filter, limit=10_000, with_payload=True, with_vectors=False)
        payloads = [point.payload or {} for point in scroll[0]]
        lexical = _lexical_rank(query, payloads, max(20, limit * 4))
        by_source: dict[str, dict[str, Any]] = {}
        seen_dense = set()
        for rank, (payload, score) in enumerate(dense, 1):
            source_id = str(payload.get("source_id", "unknown"))
            if source_id in seen_dense:
                continue
            seen_dense.add(source_id)
            item = by_source.setdefault(source_id, {"payload": payload, "score": 0.0, "dense_rank": None, "keyword_rank": None})
            item["score"] += 1 / (60 + rank)
            item["dense_rank"] = rank
        for rank, (source_id, score, lexical_payload) in enumerate(lexical, 1):
            item = by_source.setdefault(source_id, {"payload": {}, "score": 0.0, "dense_rank": None, "keyword_rank": None})
            item["score"] += 1 / (60 + rank)
            item["keyword_rank"] = rank
            if not item["payload"]:
                item["payload"] = lexical_payload
        ranked = sorted(by_source.items(), key=lambda pair: pair[1]["score"], reverse=True)[:limit]
        results = []
        for source_id, item in ranked:
            payload = item["payload"]
            results.append({
                "citation": source_id,
                "title": payload.get("title", source_id),
                "text": payload.get("text", ""),
                "metadata": _safe_metadata(payload),
                "relevance": round(item["score"], 5),
                "dense_rank": item["dense_rank"],
                "keyword_rank": item["keyword_rank"],
                "trust_note": "Historical or runbook evidence; verify applicability against current observations.",
            })
        return {
            "ok": True,
            "query": query,
            "rewritten_query": _rewrite_query(query),
            "retrieval": "qdrant_dense_plus_bm25_rrf",
            "embedding_backend": _embedding_backend or "unknown",
            "results": results,
        }
    except Exception as error:
        return {"ok": False, "query": query, "results": [], "error": f"Knowledge search failed ({type(error).__name__})."}


def ensure_seeded() -> dict[str, Any]:
    """Ingest bundled runbooks and incident history; repeated calls are idempotent."""
    files = ingest_directory()
    history = ingest_historical_incidents()
    return {"ok": files.get("ok", False) and history.get("ok", False), "runbooks": files, "history": history}


def retrieval_evaluate(cases: list[dict[str, Any]], *, limit: int = 5) -> dict[str, Any]:
    rows = []
    for case in cases[:100]:
        query = str(case.get("query", ""))[:1000]
        expected = str(case.get("expected_source", ""))
        result = search_knowledge(query, limit=limit, service=case.get("service"))
        ranks = [index for index, item in enumerate(result.get("results", []), 1) if item.get("citation") == expected]
        rows.append({"query": query, "expected_source": expected, "hit": bool(ranks), "reciprocal_rank": 1 / ranks[0] if ranks else 0.0})
    total = len(rows) or 1
    return {"cases": rows, "hit_rate_at_k": sum(row["hit"] for row in rows) / total, "mean_reciprocal_rank": sum(row["reciprocal_rank"] for row in rows) / total}
