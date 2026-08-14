from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

from .chunking import chunk_document
from .config import CONFIG, INDEX_DIR, RAW_DIR, ensure_dirs
from .models import Chunk
from .parser import discover_documents, load_manifest, parse_file
from .utils import hash_vector, read_json, tokenize, write_json


def build_indexes(raw_dir: Path = RAW_DIR, strategies: list[str] | None = None) -> dict:
    ensure_dirs()
    strategies = strategies or ["fixed", "recursive", "ste"]
    manifest = load_manifest(raw_dir)
    documents = []
    chunks_by_strategy = {strategy: [] for strategy in strategies}
    skipped = []
    for path in discover_documents(raw_dir):
        parsed = parse_file(path, manifest)
        if parsed.ingest_mode not in {"CONTENT", "METADATA_ONLY"}:
            skipped.append({"file": path.name, "ingest_mode": parsed.ingest_mode})
            continue
        if not parsed.blocks:
            skipped.append({"file": path.name, "reason": "no_text"})
            continue
        documents.append(parsed)
        for strategy in strategies:
            chunks_by_strategy[strategy].extend(chunk_document(parsed, strategy))
    summary = {
        "corpus_version": CONFIG.corpus_version,
        "config_hash": CONFIG.config_hash,
        "documents": len(documents),
        "skipped": skipped,
        "strategies": {},
    }
    for strategy, chunks in chunks_by_strategy.items():
        _write_strategy_index(strategy, chunks)
        summary["strategies"][strategy] = {
            "chunks": len(chunks),
            "avg_chars": round(sum(len(chunk.text) for chunk in chunks) / max(1, len(chunks)), 1),
            "with_prev_next": sum(1 for chunk in chunks if chunk.prev_chunk_id or chunk.next_chunk_id),
        }
    write_json(INDEX_DIR / "index_summary.json", summary)
    return summary


def _write_strategy_index(strategy: str, chunks: list[Chunk]) -> None:
    strategy_dir = INDEX_DIR / strategy
    strategy_dir.mkdir(parents=True, exist_ok=True)
    chunk_dicts = [asdict(chunk) for chunk in chunks]
    write_json(strategy_dir / "chunks.json", chunk_dicts)
    vectors = {chunk.chunk_id: hash_vector(chunk.embedding_text, CONFIG.vector_dim) for chunk in chunks}
    write_json(strategy_dir / "vectors.json", vectors)
    bm25 = build_bm25_payload(chunks)
    write_json(strategy_dir / "bm25.json", bm25)


def build_bm25_payload(chunks: list[Chunk]) -> dict:
    tokenized = [tokenize(chunk.text) for chunk in chunks]
    df = Counter()
    for tokens in tokenized:
        df.update(set(tokens))
    avgdl = sum(len(tokens) for tokens in tokenized) / max(1, len(tokenized))
    return {
        "avgdl": avgdl,
        "doc_count": len(chunks),
        "df": dict(df),
        "tokens": {chunk.chunk_id: tokens for chunk, tokens in zip(chunks, tokenized)},
    }


def load_strategy_index(strategy: str = "ste") -> dict:
    strategy_dir = INDEX_DIR / strategy
    if not (strategy_dir / "chunks.json").exists():
        build_indexes()
    chunks_data = read_json(strategy_dir / "chunks.json", [])
    vectors = read_json(strategy_dir / "vectors.json", {})
    bm25 = read_json(strategy_dir / "bm25.json", {})
    chunks = [Chunk(**item) for item in chunks_data]
    by_id = {chunk.chunk_id: chunk for chunk in chunks}
    return {"chunks": chunks, "by_id": by_id, "vectors": vectors, "bm25": bm25}
