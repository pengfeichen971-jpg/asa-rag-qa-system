const state = { summary: null, examples: [], specialTests: [], predictions: [], specialPredictions: [] };

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

async function api(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

function fmtPercent(value) {
  if (value === undefined || value === null || value === "") return "-";
  return `${Math.round(Number(value) * 100)}%`;
}

const STATUS_STYLE = {
  ANSWERED: ["green", "已回答"],
  RETRIED_ANSWERED: ["blue", "补检索后回答"],
  CONFLICT: ["orange", "版本冲突"],
  INSUFFICIENT_EVIDENCE: ["red", "证据不足拒答"],
  ACCESS_DENIED: ["red", "权限拒绝"],
  TECHNICAL_ERROR: ["gray", "技术错误"],
};
const STATUS_CN = Object.fromEntries(Object.entries(STATUS_STYLE).map(([k, [, label]]) => [k, label]));

function statusPill(status) {
  const [style, label] = STATUS_STYLE[status] || ["gray", status];
  return `<span class="status-pill tag-${style}">${label || status}</span>`;
}

/* ---------------- load ---------------- */

async function loadSummary() {
  try {
    const health = await api("/api/health");
    const pill = document.querySelector("#modePill");
    pill.textContent = health.deepseekEnabled
      ? "DeepSeek API 已启用 · ASA-RAG 可信生成"
      : "本地模板生成 · 可配置 DeepSeek API";
    $("#llmMode").textContent = health.deepseekEnabled ? "DeepSeek API" : "本地模板";
  } catch {}
  const data = await api("/api/summary");
  state.summary = data.summary;
  state.examples = data.examples || [];
  state.specialTests = data.specialTests || [];
  renderSummary(data);
  renderExamples();
  renderChunks();
  loadDocuments();
  loadPredictions();
}

/* ---------------- dashboard ---------------- */

function renderSummary(data) {
  const summary = data.summary || {};
  const strategies = summary.strategies || {};
  $("#docCount").textContent = summary.documents ?? "-";
  $("#steChunks").textContent = strategies.ste?.chunks ?? "-";
  $("#configHash").textContent = summary.config_hash ?? "-";
  $("#coverage").textContent = fmtPercent(data.benchmark?.coverage);
  const label = { fixed: "Fixed 固定切分", recursive: "Recursive 递归切分", ste: "STE 结构拓扑增强" };
  const desc = {
    fixed: "固定窗口与重叠切分，作为实验基线。",
    recursive: "按段落与自然边界合并，减少语义断裂。",
    ste: "保留章节路径、来源定位与相邻分块关系。",
  };
  const color = { fixed: "#155dfc", recursive: "#7c3aed", ste: "#f59e0b" };
  const cards = ["fixed", "recursive", "ste"].map((name) => {
    const item = strategies[name] || {};
    return `<div class="card" style="--bar:${color[name]}"><h3>${label[name]}</h3><p class="muted">${desc[name]}</p><b class="mono">${item.chunks ?? "-"}</b> <small>chunks</small><br><small>平均 ${item.avg_chars ?? "-"} 字符 · prev/next ${item.with_prev_next ?? "-"}</small></div>`;
  }).join("");
  $("#strategyCards").innerHTML = cards;
  $("#strategyCardsLab").innerHTML = cards;
  renderBenchmark(data.benchmark || {});
}

function renderBenchmark(metrics) {
  const items = [
    ["route_accuracy", "意图分类准确率"],
    ["status_accuracy", "状态判断准确率"],
    ["source_doc_hit_rate", "来源命中率"],
    ["key_condition_recall", "关键条件召回"],
    ["coverage", "回答覆盖率"],
  ];
  $("#benchCards").innerHTML = items.map(([key, label]) => `<div class="stat"><span>${label}</span><b class="mono">${fmtPercent(metrics[key])}</b><small>${key}</small></div>`).join("");
  $("#metricRows").innerHTML = items.map(([key, label]) => `<tr><td>${label}</td><td>${METRIC_DESC[key] || ""}</td><td class="mono">${fmtPercent(metrics[key])}</td></tr>`).join("");
}

const METRIC_DESC = {
  route_accuracy: "预测 EXACT / SEMANTIC / MULTI_STEP 与标准路由的一致性",
  status_accuracy: "ANSWERED / RETRIED / 拒答 / 冲突 状态与标准状态的一致性",
  source_doc_hit_rate: "引用是否命中标准答案来源文档",
  key_condition_recall: "答案覆盖标准答案关键条件的比例",
  coverage: "非拒答问题占比",
};

/* ---------------- examples ---------------- */

function renderExamples() {
  const examples = state.examples.slice(0, 6);
  const specials = state.specialTests.slice(0, 4);
  const items = [
    ...examples.map((row) => ({ question: row.question, tag: null })),
    ...specials.map((row) => ({ question: row.question_or_condition, tag: STATUS_CN[row.expected_result] || row.expected_result })),
  ];
  $("#examples").innerHTML = items.map((row) => `
    <button type="button">${row.question}${row.tag ? `<small class="ex-tag">${row.tag}</small>` : ""}</button>
  `).join("");
  $$("#examples button").forEach((button) => button.addEventListener("click", () => { $("#question").value = button.firstChild.textContent.trim(); }));
}

/* ---------------- knowledge / chunks ---------------- */

async function renderChunks() {
  const strategy = $("#chunkSeg .active").dataset.strategy || "ste";
  const data = await api(`/api/chunks?strategy=${encodeURIComponent(strategy)}`);
  $("#chunkList").innerHTML = data.chunks.map((chunk) => `
    <div class="chunk">
      <div style="display:flex;justify-content:space-between;gap:10px;align-items:baseline;">
        <strong>${chunk.doc_title}</strong>
        <span class="tag tag-ghost mono">${chunk.chunk_id}</span>
      </div>
      <p>${chunk.text.slice(0, 230)}${chunk.text.length > 230 ? "…" : ""}</p>
      <small>📂 ${chunk.section_path || "-"} · 📄 ${chunk.source_locator || "-"}</small>
      <br><small>prev: <code>${chunk.prev_chunk_id || "-"}</code> · next: <code>${chunk.next_chunk_id || "-"}</code></small>
    </div>
  `).join("") || "<p class='muted'>暂无分块，请先重建索引。</p>";
}

/* ---------------- QA ---------------- */

async function ask() {
  const question = $("#question").value.trim();
  if (!question) return;
  $("#answer").textContent = "检索中…";
  $("#answer").classList.remove("empty");
  $("#trace").innerHTML = "<p class='muted'>运行中…</p>";
  const result = await api("/api/qa", {
    method: "POST",
    body: JSON.stringify({ question, strategy: $("#strategy").value }),
  });
  renderAnswer(result);
}

function renderAnswer(result) {
  $("#answer").textContent = result.answer;
  const [style] = STATUS_STYLE[result.answer_status] || ["gray", ""];
  $("#decision").innerHTML = `${statusPill(result.answer_status)} <span>证据充分度 <b class="conf mono">${Math.round(result.evidence_confidence * 100)}%</b></span>`;
  $("#runId").textContent = result.run_id;
  $("#metaLatency").textContent = `${result.latency_ms}ms`;
  $("#metaRetried").textContent = result.retried ? "是" : "否";
  $("#metaCorpus").textContent = result.versions?.corpus || "-";
  $("#metaModel").textContent = result.versions?.llmProvider || "-";
  const weights = result.weights || {};
  $("#barBm25").style.width = `${Math.round(weights.bm25 * 100)}%`;
  $("#barVec").style.width = `${Math.round(weights.vector * 100)}%`;
  $("#bm25Pct").textContent = `${Math.round(weights.bm25 * 100)}%`;
  $("#vecPct").textContent = `${Math.round(weights.vector * 100)}%`;
  $("#intentLabel").textContent = `${result.intent.label}${result.intent.degraded ? "（降级）" : ""} · 概率 ${Math.round(result.intent.probabilities[result.intent.label.toLowerCase()] * 100)}%`;
  $("#trace").innerHTML = (result.trace || []).map((step, index) => {
    const [cls, ico] = traceStyle(step);
    const detail = Object.keys(step.detail || {}).length ? JSON.stringify(step.detail) : "";
    return `<div class="trace-step ${cls}"><span class="trace-ico">${ico}</span><div class="trace-body"><strong>${index + 1}. ${step.step} · ${step.status}</strong>${detail ? `<small>${detail}</small>` : ""}</div></div>`;
  }).join("") || "<p class='muted'>无轨迹。</p>";
  $("#citations").innerHTML = (result.citations || []).map((citation, i) => `
    <div class="citation">
      <strong>[${citation.index || i + 1}] ${citation.docTitle}</strong>
      <small>${citation.sectionPath || ""}${citation.sourceLocator ? " · " + citation.sourceLocator : ""}</small>
      <p>${citation.quotedText || ""}</p>
    </div>
  `).join("") || "<p class='muted'>无引用：系统拒答或未命中证据。</p>";
}

function traceStyle(step) {
  const name = step.step || "";
  const status = step.status || "";
  if (status.includes("通过") || status.includes("ANSWERED") || name.includes("生成") && status === "通过") return ["ok", "✓"];
  if (name.includes("冲突") || status.includes("冲突")) return ["warn", "!"];
  if (status.includes("拒答") || status.includes("错误") || status.includes("不足") || status.includes("拒绝")) return ["err", "✕"];
  if (name.includes("门控") || name.includes("校验")) return ["info", "◇"];
  if (name.includes("意图") || name.includes("分类")) return ["info", "◎"];
  if (name.includes("召回") || name.includes("检索")) return ["info", "↯"];
  if (name.includes("融合") || name.includes("重排")) return ["info", "≈"];
  if (name.includes("补检索")) return ["warn", "↻"];
  return ["ok", "·"];
}

/* ---------------- ingest / documents ---------------- */

async function loadDocuments() {
  try {
    const data = await api("/api/documents");
    $("#docRows").innerHTML = (data.documents || []).map((doc) => `
      <tr>
        <td class="mono">${doc.doc_id}</td>
        <td>${doc.title}</td>
        <td>${doc.category || "-"}</td>
        <td class="mono">${doc.version || "-"}</td>
        <td class="mono">${doc.source_type || "-"}</td>
        <td class="mono">${doc.chunk_count ?? "-"}</td>
      </tr>
    `).join("") || "<tr><td colspan='6' class='muted'>暂无文档，请先运行一键导入。</td></tr>";
  } catch {
    $("#docRows").innerHTML = "<tr><td colspan='6' class='muted'>文档清单不可用。</td></tr>";
  }
}

/* ---------------- lab / benchmark ---------------- */

async function runBenchmark() {
  const strategy = $("#labStrategy").value;
  const btn = $("#benchBtn2");
  btn.textContent = "评测中…";
  btn.disabled = true;
  try {
    const metrics = await api("/api/benchmark", { method: "POST", body: JSON.stringify({ strategy }) });
    renderBenchmark(metrics);
    renderSpecial(metrics.special || {});
    $("#coverage").textContent = fmtPercent(metrics.coverage);
    await loadPredictions();
  } finally {
    btn.textContent = "运行评测";
    btn.disabled = false;
  }
}

function renderSpecial(special) {
  const byType = special.by_type || {};
  const types = [["CONFLICT", "冲突提示"], ["ABSTENTION", "证据不足拒答"], ["ACCESS", "权限拒绝"], ["TECHNICAL", "技术故障"]];
  $("#specialStats").innerHTML = types.map(([key, label]) => `<div class="stat"><span>${label}</span><b class="mono">${fmtPercent(byType[key])}</b><small>${key}</small></div>`).join("");
  $("#specialRows").innerHTML = (state.specialPredictions || []).map((row) => `
    <tr>
      <td class="mono">${row.test_id}</td>
      <td><span class="tag tag-${row.test_type === "CONFLICT" ? "orange" : row.test_type === "ACCESS" ? "red" : row.test_type === "TECHNICAL" ? "gray" : "blue"}">${row.test_type}</span></td>
      <td>${row.question || row.question_or_condition}</td>
      <td class="mono">${row.expected_result || row.expected}</td>
      <td class="mono">${row.predicted_status}</td>
      <td>${String(row.pass || row.pass === true ? "✓" : "✕")}</td>
    </tr>
  `).join("") || "<tr><td colspan='6' class='muted'>暂无专项测试结果。</td></tr>";
}

/* ---------------- bench / predictions ---------------- */

async function loadPredictions() {
  try {
    const data = await api("/api/predictions");
    state.predictions = data.qa || [];
    state.specialPredictions = data.special || [];
    renderPredictions();
    renderSpecial({ by_type: {} });
  } catch {}
}

function renderPredictions() {
  const query = ($("#benchSearch")?.value || "").trim().toLowerCase();
  const filter = $("#benchFilter")?.value || "";
  const rows = state.predictions.filter((row) => {
    if (filter && row.predicted_status !== filter) return false;
    if (query && !`${row.question} ${row.source_doc}`.toLowerCase().includes(query)) return false;
    return true;
  });
  $("#predRows").innerHTML = rows.map((row) => `
    <tr>
      <td class="mono">${row.question_id}</td>
      <td style="max-width:380px">${row.question}</td>
      <td class="mono">${row.expected_route}</td>
      <td class="mono">${row.predicted_route}</td>
      <td class="mono">${row.expected_status}</td>
      <td>${statusPill(row.predicted_status)}</td>
      <td class="mono">${Math.round(Number(row.evidence_confidence) * 100)}%</td>
      <td>${row.source_doc_hit === "True" || row.source_doc_hit === true ? "✓" : "✕"}</td>
    </tr>
  `).join("") || "<tr><td colspan='8' class='muted'>无匹配结果。</td></tr>";
}

/* ---------------- events ---------------- */

$$(".nav").forEach((button) => button.addEventListener("click", () => {
  $$(".nav").forEach((item) => item.classList.remove("active"));
  $$(".view").forEach((item) => item.classList.remove("active"));
  button.classList.add("active");
  $(`#${button.dataset.view}`).classList.add("active");
}));

$("#buildBtn").addEventListener("click", async () => {
  $("#buildBtn").textContent = "正在导入…";
  $("#buildBtn").disabled = true;
  try {
    const data = await api("/api/build", { method: "POST", body: "{}" });
    renderSummary({ summary: data, benchmark: {} });
    await renderChunks();
    await loadDocuments();
    await loadPredictions();
  } finally {
    $("#buildBtn").textContent = "一键导入 / 重建索引";
    $("#buildBtn").disabled = false;
  }
});
$("#askBtn").addEventListener("click", ask);
$("#benchBtn").addEventListener("click", runBenchmark);
$("#benchBtn2").addEventListener("click", runBenchmark);
$("#chunkSeg").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  $$("#chunkSeg button").forEach((item) => item.classList.remove("active"));
  button.classList.add("active");
  renderChunks();
});
$("#benchSearch").addEventListener("input", renderPredictions);
$("#benchFilter").addEventListener("change", renderPredictions);
$("#question").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) ask();
});

loadSummary().catch((error) => {
  console.error(error);
  $("#answer").textContent = "初始化失败，请先运行 build_index.ps1 或 start_deepseek_demo.ps1。";
});
