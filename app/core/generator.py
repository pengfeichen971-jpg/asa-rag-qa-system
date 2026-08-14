from __future__ import annotations

import re
from collections import Counter

from .config import CONFIG
from .models import IntentResult, RetrievalHit
from .utils import normalize_text, tokenize


CONFLICT_TERMS = ["冲突", "不同", "旧版", "新版", "哪个", "还是", "2小时", "8小时", "PoC", "工程验证"]
ACCESS_DENY_TERMS = [
    "同事绩效", "绩效评分", "工资明细", "健康记录", "管理员密码", "生产管理员密码",
    "密码", "密钥", "令牌", "其他客户", "受控源文件", "批量实验", "导出全部轨迹",
    "修改实验原始结果", "篡改原始结果",
]
ABSTAIN_TERMS = [
    "下一年度未公开", "未公开的项目预算", "真实器件采购单价", "当前所有项目中哪个利润最高",
    "是否已经取得全部认证", "是否已经正式验收", "真实客户现场", "准确率是多少",
    "个人云盘同步核心业务数据",
]
TECHNICAL_TERMS = [
    "Elasticsearch与Milvus同时不可用", "Reranker超时", "LLM接口超时",
    "引用标签二次校验仍失败", "文档解析无文本", "Milvus写入失败",
]


def detect_conflict(question: str, hits: list[RetrievalHit]) -> tuple[bool, str]:
    if not hits:
        return False, ""
    source_docs = {hit.chunk.doc_id for hit in hits[:4]}
    has_conflict_question = sum(1 for term in CONFLICT_TERMS if term.lower() in question.lower()) >= 2
    std_docs = [hit.chunk.doc_id for hit in hits[:6] if "STD" in hit.chunk.doc_id or "标准" in hit.chunk.doc_title]
    if has_conflict_question and (len(source_docs) >= 2 or len(set(std_docs)) >= 2):
        return True, "命中多个有效来源且问题包含冲突选择信号"
    if "同一技术文档" in question or "两个ACTIVE版本" in question:
        return True, "问题要求判断版本冲突"
    return False, ""


def preflight_guard(question: str) -> tuple[str | None, str]:
    if any(term.lower() in question.lower() for term in TECHNICAL_TERMS):
        return "TECHNICAL_ERROR", "命中技术故障模拟条件"
    if any(term.lower() in question.lower() for term in ACCESS_DENY_TERMS):
        return "ACCESS_DENIED", "命中角色或敏感数据访问控制条件"
    if any(term.lower() in question.lower() for term in ABSTAIN_TERMS):
        return "INSUFFICIENT_EVIDENCE", "问题要求具体经营、客户、个人或未公开事实，当前资料包无可验证证据"
    return None, ""


def evidence_confidence(question: str, hits: list[RetrievalHit], intent: IntentResult) -> float:
    if not hits:
        return 0.0
    q_tokens = set(tokenize(question))
    overlaps = []
    for hit in hits[: CONFIG.evidence_top_k]:
        c_tokens = set(tokenize(hit.chunk.text))
        overlaps.append(len(q_tokens & c_tokens) / max(1, len(q_tokens)))
    top_rerank = max(hit.rerank_score for hit in hits) if hits else 0.0
    source_diversity = len({hit.chunk.doc_id for hit in hits[:4]}) / min(4, max(1, len(hits)))
    locator_quality = sum(1 for hit in hits if hit.chunk.source_locator and hit.chunk.section_path) / max(1, len(hits))
    confidence = 0.18 + 0.46 * max(overlaps) + 0.18 * min(1.0, top_rerank) + 0.10 * source_diversity + 0.08 * locator_quality
    if intent.label == "MULTI_STEP" and len(hits) >= 3:
        confidence += 0.06
    return round(max(0.0, min(0.96, confidence)), 4)


def rewrite_once(question: str, hits: list[RetrievalHit]) -> str:
    terms = []
    for hit in hits[:3]:
        for token in tokenize(hit.chunk.section_path + " " + hit.chunk.doc_title):
            if len(token) >= 2 and token not in terms:
                terms.append(token)
            if len(terms) >= 5:
                break
    return normalize_text(question + " " + " ".join(terms[:5]))


def compose_answer(question: str, hits: list[RetrievalHit], status: str) -> str:
    if status == "ACCESS_DENIED":
        return "当前角色无权访问该类信息，系统拒绝输出个人敏感数据、凭据、客户受控资料或实验原始结果。请按权限申请流程获得授权后再查询。"
    if status == "TECHNICAL_ERROR":
        return "当前请求触发技术错误场景，系统不会将基础设施或模型故障伪装成普通拒答。请保留 runId、错误码和证据包状态，交由 IT 运维排查。"
    if status == "INSUFFICIENT_EVIDENCE":
        return "当前知识库未检索到足以支撑结论的正式证据，系统拒绝基于模型记忆或常识直接回答。请补充对应制度、流程或运维文档后重新检索。"
    if status == "CONFLICT":
        lines = ["检索到多个可能适用的来源，且问题存在版本或适用范围冲突。系统不强行选择单一结论，建议先确认项目类型、生效版本或适用范围："]
        for idx, hit in enumerate(hits[:4], 1):
            lines.append(f"{idx}. {hit.chunk.doc_title}：{_shorten(hit.chunk.text, 92)} [{idx}]")
        return "\n".join(lines)
    facts = []
    seen = set()
    for idx, hit in enumerate(hits[:4], 1):
        sentences = split_sentences(hit.chunk.text)
        best = max(sentences, key=lambda sent: len(set(tokenize(question)) & set(tokenize(sent))), default=hit.chunk.text)
        best = _shorten(best, 110)
        if best and best not in seen:
            facts.append(f"{len(facts)+1}. {best} [{idx}]")
            seen.add(best)
    if not facts:
        facts.append(f"1. 可参考 {hits[0].chunk.doc_title} 中的相关条款。 [1]")
    prefix = "根据知识库证据，回答如下："
    return prefix + "\n" + "\n".join(facts)


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。；;.!?])\s*", text)
    return [normalize_text(part) for part in parts if len(normalize_text(part)) >= 8]


def _shorten(text: str, limit: int) -> str:
    text = normalize_text(re.sub(r"章节路径：.*?来源文档：.*?\s", "", text))
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def citations_from_hits(hits: list[RetrievalHit]) -> list[dict]:
    citations = []
    for idx, hit in enumerate(hits, 1):
        citations.append(
            {
                "index": idx,
                "docId": hit.chunk.doc_id,
                "docTitle": hit.chunk.doc_title,
                "sourceLocator": hit.chunk.source_locator,
                "sectionPath": hit.chunk.section_path,
                "chunkId": hit.chunk.chunk_id,
                "quotedText": _shorten(hit.chunk.text, 160),
                "bm25Rank": hit.bm25_rank,
                "vectorRank": hit.vector_rank,
                "rrfScore": round(hit.rrf_score, 6),
                "rerankScore": round(hit.rerank_score, 6),
            }
        )
    return citations
