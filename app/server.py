from __future__ import annotations

import csv
import json
import mimetypes
import re
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from app.core.benchmark import load_qa_benchmark, load_special_tests, run_benchmark, run_special_tests
from app.core.config import CONFIG, INDEX_DIR, RAW_DIR, RESULT_DIR
from app.core.indexer import build_indexes, load_strategy_index
from app.core.llm import deepseek_enabled
from app.core.parser import load_manifest
from app.core.qa import answer_question, qa_to_dict
from app.core.utils import read_json


ALLOWED_DOWNLOADS = {"qa_predictions.csv", "special_test_predictions.csv", "experiment_summary.json", "special_test_summary.json"}


def _read_csv_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", errors="ignore", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


STATIC_DIR = Path(__file__).resolve().parent / "static"


class AsaRagHandler(BaseHTTPRequestHandler):
    server_version = "ASA-RAG/1.0"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            return self._send_file(STATIC_DIR / "index.html")
        if parsed.path.startswith("/static/"):
            return self._send_file(STATIC_DIR / parsed.path.removeprefix("/static/"))
        if parsed.path == "/api/health":
            return self._json({"ok": True, "app": CONFIG.app_name, "configHash": CONFIG.config_hash, "deepseekEnabled": deepseek_enabled()})
        if parsed.path == "/api/summary":
            summary = read_json(INDEX_DIR / "index_summary.json")
            if not summary:
                summary = build_indexes()
            benchmark = read_json(RESULT_DIR / "experiment_summary.json", {})
            special_summary = read_json(RESULT_DIR / "special_test_summary.json", {})
            examples = load_qa_benchmark()[:8]
            special = load_special_tests()[:8]
            return self._json({"summary": summary, "benchmark": benchmark, "specialSummary": special_summary, "examples": examples, "specialTests": special})
        if parsed.path == "/api/chunks":
            query = parse_qs(parsed.query)
            strategy = query.get("strategy", ["ste"])[0]
            index = load_strategy_index(strategy)
            chunks = index["chunks"][:80]
            return self._json({"strategy": strategy, "chunks": [chunk.__dict__ for chunk in chunks], "total": len(index["chunks"])})
        if parsed.path == "/api/documents":
            return self._json(list_documents())
        if parsed.path == "/api/predictions":
            return self._json(
                {
                    "qa": _read_csv_rows(RESULT_DIR / "qa_predictions.csv"),
                    "special": _read_csv_rows(RESULT_DIR / "special_test_predictions.csv"),
                }
            )
        download_match = re.match(r"^/api/download/([\w\-\.]+)$", parsed.path)
        if download_match and download_match.group(1) in ALLOWED_DOWNLOADS:
            return self._send_file(RESULT_DIR / download_match.group(1), attachment=True)
        return self._send_file(STATIC_DIR / parsed.path.lstrip("/"))

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        payload = self._read_body()
        if parsed.path == "/api/build":
            return self._json(build_indexes())
        if parsed.path == "/api/qa":
            question = str(payload.get("question") or "").strip()
            strategy = str(payload.get("strategy") or "ste")
            role = str(payload.get("role") or "普通员工")
            if not question:
                return self._json({"error": "QUESTION_REQUIRED"}, status=400)
            return self._json(qa_to_dict(answer_question(question, strategy=strategy, role=role)))
        if parsed.path == "/api/benchmark":
            limit = payload.get("limit")
            strategy = str(payload.get("strategy") or "ste")
            metrics = run_benchmark(limit=int(limit) if limit else None, strategy=strategy)
            metrics["special"] = run_special_tests(strategy=strategy)
            return self._json(metrics)
        return self._json({"error": "NOT_FOUND"}, status=404)

    def log_message(self, format: str, *args) -> None:
        print("%s - %s" % (self.address_string(), format % args))

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            text = raw.decode("utf-8")
            text = re.sub(r"^\ufeff", "", text)
            return json.loads(text)
        except Exception:
            return {}

    def _json(self, payload: object, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _send_file(self, path: Path, attachment: bool = False) -> None:
        if not path.exists() or not path.is_file():
            self._json({"error": "NOT_FOUND"}, status=404)
            return
        content_type, _ = mimetypes.guess_type(str(path))
        data = path.read_bytes()
        try:
            self.send_response(200)
            self.send_header("Content-Type", content_type or "application/octet-stream")
            if attachment:
                self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass


def list_documents() -> dict:
    """合并 manifest 元数据与 STE 索引分块统计，输出语料文档清单。"""
    index = load_strategy_index("ste")
    counts = Counter(chunk.doc_id for chunk in index["chunks"])
    manifest = load_manifest(RAW_DIR)
    docs: dict[str, dict] = {}
    for file_name, meta in manifest.items():
        doc_id = str(meta.get("doc_id") or file_name)
        docs[doc_id] = {
            "doc_id": doc_id,
            "title": str(meta.get("title") or file_name),
            "file_name": file_name,
            "category": str(meta.get("category") or "-"),
            "version": str(meta.get("version") or "-"),
            "source_type": str(meta.get("format") or "-"),
            "access_level": str(meta.get("access_level") or "-"),
            "ingest_mode": str(meta.get("ingest_mode") or "-"),
            "chunk_count": counts.get(doc_id, 0),
        }
    for chunk in index["chunks"]:
        if chunk.doc_id not in docs:
            docs[chunk.doc_id] = {
                "doc_id": chunk.doc_id,
                "title": chunk.doc_title,
                "file_name": chunk.file_name,
                "category": "-",
                "version": "-",
                "source_type": "-",
                "access_level": "-",
                "ingest_mode": "CONTENT",
                "chunk_count": counts.get(chunk.doc_id, 0),
            }
    return {"documents": sorted(docs.values(), key=lambda item: item["doc_id"]), "total": len(docs)}


def run(host: str | None = None, port: int | None = None) -> None:
    import os

    host = host or os.environ.get("ASA_RAG_HOST") or "127.0.0.1"
    port = port or int(os.environ.get("ASA_RAG_PORT") or "8015")
    server = ThreadingHTTPServer((host, port), AsaRagHandler)
    print(f"ASA-RAG is running at http://{host}:{port}")
    if host in {"0.0.0.0", "::"}:
        try:
            import socket

            ips = {addr[4][0] for addr in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
            ips.discard("127.0.0.1")
            print("局域网访问地址（发给客户/同事，同一网络可用）:")
            for ip in sorted(ips):
                print(f"  http://{ip}:{port}")
        except Exception:
            pass
    server.serve_forever()


if __name__ == "__main__":
    run()
