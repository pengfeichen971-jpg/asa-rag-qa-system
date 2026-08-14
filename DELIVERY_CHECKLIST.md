# ASA-RAG 交付检查清单

## 源码与脚本

- [x] RAG 核心源码
- [x] 本地启动脚本 `run.ps1`
- [x] 索引构建脚本 `build_index.ps1`
- [x] 实验运行脚本 `run_benchmark.ps1`
- [x] Dockerfile 与 docker-compose

## 数据与实验

- [x] 企业制度、业务流程、IT 运维资料包
- [x] Fixed / Recursive / STE 三套索引
- [x] 逐题实验结果 `data/results/qa_predictions.csv`
- [x] 实验汇总 `data/results/experiment_summary.json`

## 核心能力

- [x] 文档解析与结构感知分块
- [x] BM25 与向量双路召回
- [x] 动态权重与 Weighted RRF
- [x] 重排与 EvidenceBundle
- [x] 技术健康、空证据、冲突硬门控
- [x] 证据充分度、补检索、拒答、引用溯源

## 演示界面

- [x] 总览
- [x] 文档摄入
- [x] 知识库分块
- [x] RAG 问答
- [x] 策略实验室

## 注意事项

当前版本为可运行 MVP 和展示交付版。生产部署时建议接入真实 Elasticsearch、Milvus、Embedding、Cross-Encoder 与 LLM。
