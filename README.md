# ASA-RAG 企业智能知识库问答系统

本项目仿照 `kevinten-ai/rag-learning-platform` 的可视化体验，结合 ASA-RAG 需求文档实现企业制度、业务流程与 IT 运维文档的可信知识库问答系统。

## 已实现能力

- 文档接入：支持 DOCX、PDF、HTML、MD、TXT、XLSX、CSV。
- 三种入库策略：Fixed、Recursive、STE。
- 结构感知索引：保留 `section_path`、`source_locator`、`prev_chunk_id`、`next_chunk_id`、`chunk_id`。
- 双路检索：本地 BM25 + 哈希向量语义检索。
- 自适应权重：根据 EXACT、SEMANTIC、MULTI_STEP 动态调整 BM25 与 Vector 权重。
- 融合与重排：Weighted RRF 融合 + Cross-Encoder 风格规则重排。
- 可信问答：技术健康门、空证据门、版本冲突门、证据充分度判断、一次补检索、拒答与引用校验。
- 实验复现：读取 84 道 benchmark，生成 `qa_predictions.csv` 和 `experiment_summary.json`。
- 可视化界面（Glass Box 透明链路风格）：总览、文档摄入、知识库、RAG 问答、策略实验室、评测报告六个视图。
- 文档清单：`/api/documents` 按 manifest 元数据展示入库文档编号、版本、分类与分块规模。
- 逐题评测报告：`/api/predictions` 支持状态筛选与关键词搜索，CSV 原始数据可直接下载。

## 快速启动

```powershell
cd asa-rag-app
.\build_index.ps1
.\run_benchmark.ps1
.\run.ps1
```

浏览器打开：

```text
http://127.0.0.1:8015
```

## 启用 DeepSeek API

默认使用本地可信模板生成，不需要外部 API。若要调用 DeepSeek：

```powershell
$env:DEEPSEEK_API_KEY="你的 DeepSeek API Key"
$env:DEEPSEEK_MODEL="deepseek-chat"
.\start_deepseek_demo.ps1
```

接口默认使用 DeepSeek 官方 OpenAI 兼容地址：`https://api.deepseek.com/chat/completions`。

## 目录说明

```text
app/core/       RAG 核心算法：解析、分块、索引、检索、生成、评测
app/static/     前端可视化界面
data/raw/       客户资料包
data/indexes/   Fixed / Recursive / STE 三套索引
data/results/   逐题实验结果与汇总
scripts/        命令行脚本
```

## 生产部署说明

当前版本是离线可运行交付版，不强制依赖 Elasticsearch、Milvus 或外部大模型，便于演示和验收。生产环境可替换：

- `core/indexer.py` 中的 JSON 存储替换为 MySQL 控制面 + Elasticsearch 文本索引 + Milvus 向量库。
- `core/retrieval.py` 中的哈希向量替换为 BGE-M3 或 Qwen Embedding。
- `core/retrieval.py` 中的规则重排替换为 BGE-Reranker / Cross-Encoder。
- `core/generator.py` 中的模板生成替换为 Qwen / DeepSeek / 私有化 LLM，并保留引用校验。

## 演示建议

1. 打开总览，说明 ASA-RAG 四条核心能力。
2. 点击“一键导入 / 重建索引”，展示资料入库和三种策略分块数量。
3. 进入知识库页，展示 chunk_id、章节路径、来源定位和 prev/next。
4. 进入 RAG 问答页，依次演示普通回答、补检索、冲突提示和证据不足拒答。
5. 进入策略实验室，运行评测并展示逐题实验结果文件。


## 数据说明

- `data/raw/` 为客户企业制度原始文档，涉及保密内容，未包含在公开仓库中；
- `data/indexes/` 为构建产物，运行 `build_index.ps1` 或 `python -m app.core.indexer` 即可重建；
- `data/results/` 保留 84 题 benchmark 与 24 题专项测试的评测结果，可直接查看。
