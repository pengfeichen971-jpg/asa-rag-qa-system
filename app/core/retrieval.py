from __future__ import annotations

import math
import re
from collections import Counter

from .config import CONFIG
from .indexer import load_strategy_index
from .models import Chunk, IntentResult, RetrievalHit
from .utils import cosine, hash_vector, tokenize


EXACT_PATTERNS = [r"\d+", r"多久", r"多少", r"最长", r"最晚", r"编号", r"版本", r"G\d", r"V\d"]
MULTI_PATTERNS = [r"哪些阶段", r"流程", r"步骤", r"从.*到", r"经过", r"同时", r"区别", r"对比", r"怎么办"]


def classify_intent(question: str) -> IntentResult:
    exact = sum(1 for pattern in EXACT_PATTERNS if re.search(pattern, question, re.I))
    multi = sum(1 for pattern in MULTI_PATTERNS if re.search(pattern, question, re.I))
    length_bonus = 1 if len(question) > 24 else 0
    exact_score = 0.25 + min(0.45, exact * 0.18)
    multi_score = 0.20 + min(0.50, (multi + length_bonus) * 0.16)
    semantic_score = 0.35
    total = exact_score + multi_score + semantic_score
    probs = {
        "exact": round(exact_score / total, 4),
        "semantic": round(semantic_score / total, 4),
        "multi_step": round(multi_score / total, 4),
    }
    label_key = max(probs, key=probs.get)
    label = {"exact": "EXACT", "semantic": "SEMANTIC", "multi_step": "MULTI_STEP"}[label_key]
    degraded = probs[label_key] < 0.55
    return IntentResult(label=label, probabilities=probs, degraded=degraded)


def weights_from_intent(intent: IntentResult) -> dict[str, float]:
    if intent.degraded:
        return {"bm25": 0.5, "vector": 0.5}
    p = intent.probabilities
    bm25 = p["exact"] * 0.72 + p["semantic"] * 0.30 + p["multi_step"] * 0.45
    bm25 = max(0.20, min(0.80, bm25))
    return {"bm25": round(bm25, 4), "vector": round(1.0 - bm25, 4)}


class Retriever:
    def __init__(self, strategy: str = "ste") -> None:
        self.strategy = strategy
        self.index = load_strategy_index(strategy)
        self.chunks: list[Chunk] = self.index["chunks"]
        self.by_id = self.index["by_id"]
        self.vectors = self.index["vectors"]
        self.bm25 = self.index["bm25"]

    def retrieve(self, question: str, attempt_no: int = 1) -> tuple[list[RetrievalHit], IntentResult, dict[str, float], list[dict]]:
        intent = classify_intent(question)
        weights = weights_from_intent(intent)
        bm25_hits = self._bm25(question, CONFIG.bm25_top_k)
        vector_hits = self._vector(question, CONFIG.vector_top_k)
        fused = self._weighted_rrf(bm25_hits, vector_hits, weights)
        reranked = self._rerank(question, fused[: CONFIG.fusion_top_k])
        selected = reranked[: CONFIG.evidence_top_k]
        trace = [
            {"step": "意图分类", "status": intent.label, "detail": intent.probabilities, "degraded": intent.degraded},
            {"step": "BM25 召回", "status": f"Top {len(bm25_hits)}", "detail": {"weight": weights["bm25"]}},
            {"step": "向量召回", "status": f"Top {len(vector_hits)}", "detail": {"weight": weights["vector"]}},
            {"step": "Weighted RRF 融合", "status": f"Top {min(CONFIG.fusion_top_k, len(fused))}", "detail": {"rrf_k": CONFIG.rrf_k}},
            {"step": "Cross-Encoder 规则重排", "status": f"Top {len(selected)}", "detail": {"attempt": attempt_no}},
        ]
        return selected, intent, weights, trace

    def _bm25(self, question: str, top_k: int) -> list[RetrievalHit]:
        q_tokens = tokenize(question)
        q_counts = Counter(q_tokens)
        df = self.bm25.get("df", {})
        avgdl = self.bm25.get("avgdl", 1.0) or 1.0
        doc_count = self.bm25.get("doc_count", len(self.chunks)) or len(self.chunks)
        tokens_by_id = self.bm25.get("tokens", {})
        k1 = 1.5
        b = 0.75
        hits = []
        for chunk in self.chunks:
            tokens = tokens_by_id.get(chunk.chunk_id, [])
            counts = Counter(tokens)
            dl = len(tokens) or 1
            score = 0.0
            for token, qf in q_counts.items():
                tf = counts.get(token, 0)
                if not tf:
                    continue
                idf = math.log(1 + (doc_count - df.get(token, 0) + 0.5) / (df.get(token, 0) + 0.5))
                denom = tf + k1 * (1 - b + b * dl / avgdl)
                score += idf * tf * (k1 + 1) / denom * (1 + math.log(qf))
            if score > 0:
                hits.append(RetrievalHit(chunk=chunk, bm25_score=score))
        hits.sort(key=lambda hit: (-hit.bm25_score, hit.chunk.chunk_id))
        for rank, hit in enumerate(hits[:top_k], 1):
            hit.bm25_rank = rank
        return hits[:top_k]

    def _vector(self, question: str, top_k: int) -> list[RetrievalHit]:
        qv = hash_vector(question, CONFIG.vector_dim)
        hits = []
        for chunk in self.chunks:
            score = cosine(qv, self.vectors.get(chunk.chunk_id, []))
            if score > 0:
                hits.append(RetrievalHit(chunk=chunk, vector_score=score))
        hits.sort(key=lambda hit: (-hit.vector_score, hit.chunk.chunk_id))
        for rank, hit in enumerate(hits[:top_k], 1):
            hit.vector_rank = rank
        return hits[:top_k]

    def _weighted_rrf(self, bm25_hits: list[RetrievalHit], vector_hits: list[RetrievalHit], weights: dict[str, float]) -> list[RetrievalHit]:
        merged: dict[str, RetrievalHit] = {}
        for hit in bm25_hits:
            merged[hit.chunk.chunk_id] = hit
        for hit in vector_hits:
            current = merged.get(hit.chunk.chunk_id)
            if current:
                current.vector_rank = hit.vector_rank
                current.vector_score = hit.vector_score
            else:
                merged[hit.chunk.chunk_id] = hit
        for hit in merged.values():
            score = 0.0
            if hit.bm25_rank:
                score += weights["bm25"] / (CONFIG.rrf_k + hit.bm25_rank)
            if hit.vector_rank:
                score += weights["vector"] / (CONFIG.rrf_k + hit.vector_rank)
            hit.rrf_score = score
        return sorted(merged.values(), key=lambda hit: (-hit.rrf_score, hit.bm25_rank or 9999, hit.vector_rank or 9999, hit.chunk.chunk_id))

    def _rerank(self, question: str, hits: list[RetrievalHit]) -> list[RetrievalHit]:
        q_tokens = set(tokenize(question))
        for hit in hits:
            c_tokens = set(tokenize(hit.chunk.text))
            overlap = len(q_tokens & c_tokens) / max(1, len(q_tokens))
            section_bonus = 0.08 if any(token in hit.chunk.section_path for token in q_tokens if len(token) >= 2) else 0.0
            locator_bonus = 0.03 if hit.chunk.source_locator else 0.0
            hit.rerank_score = 0.58 * hit.rrf_score * 100 + 0.34 * overlap + section_bonus + locator_bonus
        hits.sort(key=lambda hit: (-hit.rerank_score, -hit.rrf_score, hit.chunk.chunk_id))
        for rank, hit in enumerate(hits, 1):
            hit.rerank_rank = rank
        return hits
