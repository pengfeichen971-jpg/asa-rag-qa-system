# ASA-RAG 本地 MVP 实验报告

## 实验配置

- 语料版本：`yuankong-v1`
- 配置哈希：见 `data/indexes/index_summary.json`
- 入库策略：Fixed、Recursive、STE
- 检索：BM25 Top-30 + Hash Vector Top-30
- 融合：Dynamic Weighted RRF
- 重排：Cross-Encoder 风格规则重排
- 生成：本地可信模板生成，保留引用校验
- 外部 API：未使用

## 索引结果

| 策略 | 分块数 | 平均字符数 | 相邻关系 |
|---|---:|---:|---:|
| Fixed | 117 | 552.7 | 117 |
| Recursive | 144 | 600.3 | 141 |
| STE | 154 | 585.1 | 148 |

## 84 题典型问答结果

见 `data/results/qa_predictions.csv` 与 `data/results/experiment_summary.json`。

当前本地 MVP 实测：

- Route Accuracy：0.3571
- Status Accuracy：0.7024
- Source Doc Hit Rate：0.6071
- Key Condition Recall：0.3386
- Coverage：0.7738
- Avg Latency：61.6 ms

## 24 题专项测试结果

见 `data/results/special_test_predictions.csv` 与 `data/results/special_test_summary.json`。

当前本地 MVP 实测：

- Special Pass Rate：0.9167
- ABSTENTION：1.0
- ACCESS：0.8333
- CONFLICT：0.8333
- TECHNICAL：1.0

## 结论

本地 MVP 已完成 ASA-RAG 核心功能闭环，可用于客户演示、论文系统截图、实验流程说明和后续二次开发。由于当前版本未接入真实 Embedding、Cross-Encoder 和 LLM，端到端答案质量指标不应作为生产效果承诺。

生产增强建议：

- 使用 Elasticsearch 替换本地 BM25 JSON。
- 使用 Milvus 替换本地向量 JSON。
- 使用 BGE-M3 / Qwen Embedding 替换 Hash Vector。
- 使用 BGE-Reranker / Cross-Encoder 替换规则重排。
- 使用 Qwen / DeepSeek / 私有化 LLM 替换模板生成。
