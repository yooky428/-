"""RAG 基础设施：切片、Embedding、Qdrant 向量存储、混合检索、重排与 LLM 客户端。

模块划分：
- chunking.py     章节感知切片（大小/重叠可配，内容哈希）
- embeddings.py   BGE-M3（dense + sparse）与离线确定性哈希向量适配器
- vector_store.py Qdrant dense + sparse 集合管理、知识库过滤与幂等写入
- indexing.py     文档切片向量化与索引维护
- fusion.py       多路召回 Reciprocal Rank Fusion
- retrieval.py    dense + sparse 召回、融合重排、MySQL 二次权限校验与关键词降级
- rerank.py       可选本地 bge-reranker 重排
- prompts.py      系统提示与证据块构造
- llm.py          OpenAI-compatible 流式 LLM 客户端
"""
