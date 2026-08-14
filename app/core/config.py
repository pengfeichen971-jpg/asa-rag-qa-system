from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw" / "Yuankong_RAG_Enterprise_Policies_Processes_Final_Aligned"
INDEX_DIR = DATA_DIR / "indexes"
RESULT_DIR = DATA_DIR / "results"


@dataclass(frozen=True)
class RagConfig:
    app_name: str = "ASA-RAG Enterprise Knowledge Base"
    corpus_version: str = "yuankong-v1"
    config_version: str = "rag-v1-fixed-recursive-ste"
    prompt_version: str = "trusted-generator-p3"
    model_version: str = "local-deterministic-qwen-compatible"
    bm25_top_k: int = 30
    vector_top_k: int = 30
    fusion_top_k: int = 20
    evidence_top_k: int = 6
    rrf_k: int = 60
    tau_low: float = 0.45
    tau_high: float = 0.70
    fixed_chunk_chars: int = 620
    fixed_overlap_chars: int = 90
    recursive_chunk_chars: int = 720
    recursive_overlap_chars: int = 100
    ste_chunk_chars: int = 820
    ste_overlap_chars: int = 80
    vector_dim: int = 256

    @property
    def config_hash(self) -> str:
        payload = json.dumps(asdict(self), ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


CONFIG = RagConfig()


def ensure_dirs() -> None:
    for path in (DATA_DIR, INDEX_DIR, RESULT_DIR):
        path.mkdir(parents=True, exist_ok=True)
