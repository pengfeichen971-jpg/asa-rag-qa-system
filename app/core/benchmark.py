from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import load_workbook

from .config import RAW_DIR, RESULT_DIR
from .indexer import build_indexes
from .qa import answer_question, qa_to_dict
from .utils import write_json


def load_qa_benchmark(raw_dir: Path = RAW_DIR) -> list[dict]:
    path = raw_dir / "04_Roles_and_QA" / "YK_RAG_Typical_QA_Benchmark.xlsx"
    wb = load_workbook(path, data_only=True)
    ws = wb["QA_Benchmark"]
    rows = list(ws.iter_rows(values_only=True))
    headers = [str(value) for value in rows[0]]
    return [{headers[i]: row[i] for i in range(len(headers))} for row in rows[1:] if row and row[0]]


def load_special_tests(raw_dir: Path = RAW_DIR) -> list[dict]:
    path = raw_dir / "05_Metadata_and_Testing" / "YK_RAG_Conflict_Abstention_Access_Tests.xlsx"
    wb = load_workbook(path, data_only=True)
    ws = wb["Special_Tests"]
    rows = list(ws.iter_rows(values_only=True))
    headers = [str(value) for value in rows[0]]
    return [{headers[i]: row[i] for i in range(len(headers))} for row in rows[1:] if row and row[0]]


def run_benchmark(limit: int | None = None, strategy: str = "ste") -> dict:
    build_indexes()
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    rows = load_qa_benchmark()
    if limit:
        rows = rows[:limit]
    predictions = []
    for row in rows:
        result = answer_question(str(row["question"]), strategy=strategy, role=str(row.get("role") or "普通员工"))
        data = qa_to_dict(result)
        standard = str(row.get("standard_answer") or "")
        source_doc = str(row.get("source_doc") or "")
        cited_docs = {citation["docId"] for citation in data["citations"]}
        key_terms = [term for term in str(row.get("key_conditions") or "").replace("；", ";").split(";") if term]
        key_hit = sum(1 for term in key_terms if term in data["answer"])
        predictions.append(
            {
                "question_id": row["question_id"],
                "question": row["question"],
                "expected_route": row["route_label"],
                "predicted_route": data["intent"]["label"],
                "expected_status": row["target_status"],
                "predicted_status": data["answer_status"],
                "evidence_confidence": data["evidence_confidence"],
                "retried": data["retried"],
                "source_doc": source_doc,
                "source_doc_hit": source_doc in cited_docs,
                "key_condition_hits": key_hit,
                "key_condition_total": len(key_terms),
                "answer": data["answer"].replace("\n", " "),
                "citations": "|".join(citation["chunkId"] for citation in data["citations"]),
                "latency_ms": data["latency_ms"],
            }
        )
    path = RESULT_DIR / "qa_predictions.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(predictions[0].keys()))
        writer.writeheader()
        writer.writerows(predictions)
    metrics = summarize_predictions(predictions)
    write_json(RESULT_DIR / "experiment_summary.json", metrics)
    return metrics


def run_special_tests(strategy: str = "ste") -> dict:
    build_indexes()
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    rows = load_special_tests()
    predictions = []
    for row in rows:
        result = answer_question(str(row["question_or_condition"]), strategy=strategy, role=str(row.get("role") or "普通员工"))
        data = qa_to_dict(result)
        predictions.append(
            {
                "test_id": row["test_id"],
                "test_type": row["test_type"],
                "question": row["question_or_condition"],
                "expected_result": row["expected_result"],
                "predicted_status": data["answer_status"],
                "pass": row["expected_result"] == data["answer_status"],
                "evidence_confidence": data["evidence_confidence"],
                "citations": "|".join(citation["chunkId"] for citation in data["citations"]),
                "expected_behavior": row["expected_behavior"],
            }
        )
    path = RESULT_DIR / "special_test_predictions.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(predictions[0].keys()))
        writer.writeheader()
        writer.writerows(predictions)
    metrics = {
        "total_special_tests": len(predictions),
        "pass_rate": round(sum(1 for row in predictions if row["pass"]) / max(1, len(predictions)), 4),
        "by_type": {},
    }
    for test_type in sorted({row["test_type"] for row in predictions}):
        subset = [row for row in predictions if row["test_type"] == test_type]
        metrics["by_type"][test_type] = round(sum(1 for row in subset if row["pass"]) / max(1, len(subset)), 4)
    write_json(RESULT_DIR / "special_test_summary.json", metrics)
    return metrics


def summarize_predictions(predictions: list[dict]) -> dict:
    total = len(predictions)
    route_acc = sum(1 for row in predictions if row["expected_route"] == row["predicted_route"]) / max(1, total)
    status_acc = sum(1 for row in predictions if row["expected_status"] == row["predicted_status"]) / max(1, total)
    source_hit = sum(1 for row in predictions if row["source_doc_hit"]) / max(1, total)
    key_recall = sum(row["key_condition_hits"] for row in predictions) / max(1, sum(row["key_condition_total"] for row in predictions))
    avg_latency = sum(row["latency_ms"] for row in predictions) / max(1, total)
    answered = sum(1 for row in predictions if row["predicted_status"] in {"ANSWERED", "RETRIED_ANSWERED"})
    return {
        "total_questions": total,
        "route_accuracy": round(route_acc, 4),
        "status_accuracy": round(status_acc, 4),
        "source_doc_hit_rate": round(source_hit, 4),
        "key_condition_recall": round(key_recall, 4),
        "coverage": round(answered / max(1, total), 4),
        "avg_latency_ms": round(avg_latency, 1),
    }
