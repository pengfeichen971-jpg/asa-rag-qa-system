from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ParsedBlock:
    text: str
    section_path: str
    source_locator: str
    block_type: str = "paragraph"
    order: int = 0


@dataclass
class ParsedDocument:
    doc_id: str
    title: str
    file_name: str
    path: str
    category: str = "未分类"
    version: str = "V1.0"
    access_level: str = "L1"
    roles: list[str] = field(default_factory=list)
    ingest_mode: str = "CONTENT"
    source_type: str = "DOCUMENT"
    blocks: list[ParsedBlock] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    doc_title: str
    file_name: str
    strategy: str
    chunk_index: int
    text: str
    embedding_text: str
    section_path: str
    source_locator: str
    prev_chunk_id: str | None
    next_chunk_id: str | None
    content_hash: str
    config_hash: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class RetrievalHit:
    chunk: Chunk
    bm25_rank: int | None = None
    vector_rank: int | None = None
    bm25_score: float = 0.0
    vector_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float = 0.0
    rerank_rank: int | None = None


@dataclass
class IntentResult:
    label: str
    probabilities: dict[str, float]
    degraded: bool = False


@dataclass
class QaResult:
    run_id: str
    question: str
    answer_status: str
    answer: str
    evidence_confidence: float
    retried: bool
    intent: IntentResult
    weights: dict[str, float]
    citations: list[dict[str, Any]]
    trace: list[dict[str, Any]]
    latency_ms: int
    versions: dict[str, str]
