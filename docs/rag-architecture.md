# 知航 RAG 架构说明

本文档说明生产工程（`backend/` + `frontend/`）中真实实现的检索增强问答链路，便于代码评审与面试讲解。

## 总体流程

```mermaid
flowchart LR
  U[用户提问] --> API[FastAPI /qa/ask SSE]
  API --> RET[混合检索]
  RET --> EMB[Embedding]
  EMB --> D[Qdrant dense 召回]
  EMB --> S[Qdrant sparse 召回]
  D --> RRF[RRF 融合 + 词项重排]
  S --> RRF
  RRF --> CHK[MySQL 二次权限校验]
  CHK -->|有证据| LLM[OpenAI-compatible LLM 流式生成]
  CHK -->|LLM 未配置/失败| EXT[引用片段抽取式回答]
  CHK -->|无证据| REF[拒答 + 自动建单]
  LLM --> SSE[token / citation / final 事件]
  EXT --> SSE
  REF --> SSE
```

## 文档索引流水线

1. 上传文件经 Celery Worker 解析为章节（MD / DOCX / PDF）。
2. 章节感知切片：按段落/句子聚合，支持 `CHUNK_SIZE_CHARS` 与 `CHUNK_OVERLAP_CHARS`；切片内容生成 SHA-256。
3. Embedding 适配层生成 dense + sparse 向量：
   - `bge_m3`：本地 BGE-M3（`FlagEmbedding`），输出 dense 向量与 lexical weights；
   - `hash`：离线确定性特征哈希（dense 1024 维 + sparse 词项权重），用于无模型权重的开发/演示环境；
   - `auto`：有本地权重时用 BGE-M3，否则降级为 hash。
4. 写入 Qdrant：point ID 按 `document_id + version + chunk_index + content_hash` 确定性生成，重试幂等；payload 包含 `kb_id`、`document_id`、`section_id`、`doc_version`、`active`、`embedding_provider`。
5. 数据库事务内替换章节与切片，成功后提交并清理旧版本向量；失败回滚并删除本次新写入向量，替换失败保留旧版本可用。
6. 删除文档同步删除 Qdrant 中对应 point。

## 检索与回答

- **混合召回**：Qdrant 按 `kb_id ∈ 当前用户可访问知识库`、`active=true`、`embedding_provider=当前提供方` 过滤，分别执行 dense（余弦）与 sparse 检索。
- **融合**：Reciprocal Rank Fusion（`RETRIEVAL_RRF_K`，默认 60）。
- **重排**：词项覆盖率与标题命中加权；`RERANK_ENABLED=true` 且配置本地 bge-reranker 时叠加 cross-encoder 分数。
- **权限二次校验**：候选 point 回查 MySQL，仅保留 active 知识库、success 文档、active 切片，防止 Qdrant 残留数据越权。
- **置信度**：`max(词项覆盖率, 0.6 × dense 相似度 + 0.4 × 词项覆盖率)`；低于 `RETRIEVAL_MIN_CONFIDENCE` 丢弃，低于 `RAG_WEAK_THRESHOLD` 标记弱证据，无证据拒答并自动建单。
- **生成**：配置 `LLM_BASE_URL` / `LLM_MODEL` 后调用 OpenAI-compatible `/chat/completions` 流式接口，Prompt 强制仅基于编号证据回答并标注 `[1][2]`；未配置或调用失败时回退为引用原文抽取式回答。支持客户端停止生成并在断开时落库。
- **降级**：Qdrant 不可用或集合为空时回退 MySQL 关键词检索，保证问答可用。
- **落库**：`QARun.answer_payload_json` 记录 `engine`、置信度与召回来源；`CitationSnapshot` 保存回答当时的文档版本、章节、页码与片段快照。

## 关键配置

| 变量 | 默认值 | 说明 |
|---|---|---|
| `EMBEDDING_PROVIDER` | `auto` | `auto` / `hash` / `bge_m3` |
| `EMBEDDING_MODEL_PATH` | 空 | 本地 BGE-M3 权重目录 |
| `EMBEDDING_DIMENSION` | `1024` | dense 维度，需与 Qdrant 集合一致 |
| `CHUNK_SIZE_CHARS` | `600` | 切片最大字符数 |
| `CHUNK_OVERLAP_CHARS` | `80` | 相邻切片重叠字符数 |
| `RETRIEVAL_DENSE_TOP_K` | `20` | dense 召回数 |
| `RETRIEVAL_SPARSE_TOP_K` | `20` | sparse 召回数 |
| `RETRIEVAL_FINAL_TOP_K` | `3` | 最终证据数（引用数上限） |
| `RETRIEVAL_MIN_CONFIDENCE` | `0.22` | 低于该值不进入证据集 |
| `RAG_WEAK_THRESHOLD` | `0.32` | 低于该值标记弱证据 |
| `RERANK_ENABLED` | `false` | 是否启用 cross-encoder 重排 |
| `LLM_BASE_URL` / `LLM_MODEL` | 空 | OpenAI-compatible 网关 |

## 测试

- 单元测试：切片、哈希向量、RRF、提示词、SSE 解析、LLM MockTransport 流式调用、召回打分。
- 集成冒烟测试：真实 MySQL/Redis/Qdrant 下验证登录、文档搜索、SSE 混合检索问答及 `engine/retrieval_sources` 落库。
