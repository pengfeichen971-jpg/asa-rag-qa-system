from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .models import RetrievalHit


def deepseek_enabled() -> bool:
    return bool(os.getenv("DEEPSEEK_API_KEY"))


def generate_with_deepseek(question: str, hits: list[RetrievalHit], status: str) -> tuple[str | None, dict]:
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key or status not in {"ANSWERED", "RETRIED_ANSWERED", "CONFLICT"}:
        return None, {"provider": "local-template", "used": False}

    model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    evidence_lines = []
    for idx, hit in enumerate(hits[:6], 1):
        evidence_lines.append(
            f"[{idx}] 文档：{hit.chunk.doc_title}\n"
            f"章节：{hit.chunk.section_path}\n"
            f"定位：{hit.chunk.source_locator}\n"
            f"内容：{hit.chunk.text[:900]}"
        )

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是企业知识库 ASA-RAG 的可信回答生成器。只能基于给定证据回答，"
                    "不得使用模型记忆补充企业事实。每个事实性结论都必须带 [1]、[2] "
                    "这样的引用编号。证据不足或冲突时必须明确说明。"
                ),
            },
            {
                "role": "user",
                "content": f"问题：{question}\n\n回答状态：{status}\n\n证据：\n" + "\n\n".join(evidence_lines),
            },
        ],
        "temperature": 0,
        "stream": False,
    }
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip(), {"provider": "deepseek", "model": model, "used": True}
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, json.JSONDecodeError, TimeoutError) as exc:
        return None, {"provider": "deepseek", "model": model, "used": False, "error": str(exc)[:300]}
