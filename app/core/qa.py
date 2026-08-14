from __future__ import annotations

from dataclasses import asdict

from .config import CONFIG
from .generator import citations_from_hits, compose_answer, detect_conflict, evidence_confidence, preflight_guard, rewrite_once
from .llm import generate_with_deepseek
from .models import QaResult
from .retrieval import Retriever
from .utils import now_ms, stable_hash


def answer_question(question: str, strategy: str = "ste", role: str = "普通员工") -> QaResult:
    started = now_ms()
    run_id = "QA-" + stable_hash(question, strategy, started, length=14).upper()
    retriever = Retriever(strategy)
    llm_meta = {"provider": "local-template", "used": False}
    guarded_status, guarded_reason = preflight_guard(question)
    if guarded_status:
        hits, intent, weights, trace = retriever.retrieve(question, attempt_no=1)
        trace.insert(0, {"step": "前置安全/技术门控", "status": guarded_status, "detail": {"reason": guarded_reason}})
        trace.append({"step": "引用结构校验", "status": "通过" if hits else "无引用", "detail": {"citationCount": len(hits[:2])}})
        return QaResult(
            run_id=run_id,
            question=question,
            answer_status=guarded_status,
            answer=compose_answer(question, hits, guarded_status),
            evidence_confidence=0.0 if guarded_status == "TECHNICAL_ERROR" else 0.32,
            retried=False,
            intent=intent,
            weights=weights,
            citations=citations_from_hits(hits[:2]),
            trace=trace,
            latency_ms=now_ms() - started,
            versions={
                "corpus": CONFIG.corpus_version,
                "config": CONFIG.config_hash,
                "model": CONFIG.model_version,
                "prompt": CONFIG.prompt_version,
                "git": "local-deliverable",
                "llmProvider": llm_meta["provider"],
            },
        )
    hits, intent, weights, trace = retriever.retrieve(question, attempt_no=1)
    trace.insert(0, {"step": "技术健康门控", "status": "通过", "detail": {"strategy": strategy, "indexReady": True}})
    if not hits:
        status = "INSUFFICIENT_EVIDENCE"
        confidence = 0.0
        trace.append({"step": "空证据门控", "status": "拒答", "detail": {"hits": 0}})
        answer = compose_answer(question, [], status)
        final_hits = []
        retried = False
    else:
        trace.append({"step": "空证据门控", "status": "通过", "detail": {"hits": len(hits)}})
        conflict, conflict_reason = detect_conflict(question, hits)
        if conflict:
            status = "CONFLICT"
            confidence = evidence_confidence(question, hits, intent)
            trace.append({"step": "版本冲突门控", "status": "冲突", "detail": {"reason": conflict_reason}})
            answer = compose_answer(question, hits, status)
            final_hits = hits
            retried = False
        else:
            trace.append({"step": "版本冲突门控", "status": "通过", "detail": {}})
            confidence = evidence_confidence(question, hits, intent)
            trace.append({"step": "证据充分度校准", "status": f"{confidence:.2f}", "detail": {"tauLow": CONFIG.tau_low, "tauHigh": CONFIG.tau_high}})
            retried = False
            final_hits = hits
            if confidence < CONFIG.tau_low:
                status = "INSUFFICIENT_EVIDENCE"
            elif confidence < CONFIG.tau_high:
                retried = True
                rewrite = rewrite_once(question, hits)
                hits2, intent2, weights2, trace2 = retriever.retrieve(rewrite, attempt_no=2)
                confidence2 = evidence_confidence(question, hits2, intent2)
                trace.append({"step": "一次补检索", "status": f"{confidence2:.2f}", "detail": {"rewrittenQuestion": rewrite}})
                trace.extend(trace2)
                if hits2 and confidence2 >= CONFIG.tau_high and not detect_conflict(question, hits2)[0]:
                    status = "RETRIED_ANSWERED"
                    confidence = confidence2
                    final_hits = hits2
                    intent = intent2
                    weights = weights2
                else:
                    status = "INSUFFICIENT_EVIDENCE"
                    confidence = max(confidence, confidence2)
                    final_hits = hits2 or hits
            else:
                status = "ANSWERED"
            answer = compose_answer(question, final_hits, status)
            llm_answer, llm_meta = generate_with_deepseek(question, final_hits, status)
            if llm_answer:
                answer = llm_answer
                trace.append({"step": "DeepSeek 可信生成", "status": "通过", "detail": llm_meta})
            elif llm_meta.get("provider") == "deepseek":
                trace.append({"step": "DeepSeek 可信生成", "status": "回退本地模板", "detail": llm_meta})
            else:
                trace.append({"step": "本地模板生成", "status": "通过", "detail": llm_meta})
    trace.append({"step": "引用结构校验", "status": "通过" if final_hits or status == "INSUFFICIENT_EVIDENCE" else "无引用", "detail": {"citationCount": len(final_hits)}})
    latency = now_ms() - started
    return QaResult(
        run_id=run_id,
        question=question,
        answer_status=status,
        answer=answer,
        evidence_confidence=confidence,
        retried=retried,
        intent=intent,
        weights=weights,
        citations=citations_from_hits(final_hits),
        trace=trace,
        latency_ms=latency,
        versions={
            "corpus": CONFIG.corpus_version,
            "config": CONFIG.config_hash,
            "model": CONFIG.model_version,
            "prompt": CONFIG.prompt_version,
            "git": "local-deliverable",
            "llmProvider": llm_meta["provider"],
        },
    )


def qa_to_dict(result: QaResult) -> dict:
    data = asdict(result)
    data["intent"] = asdict(result.intent)
    return data
