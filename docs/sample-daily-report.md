# 项目研发日报（示例）

> 示例日期：2026-12-23　项目：知航 · 企业知识库工单助手  
> 说明：本文件是基于演示环境真实数据整理的项目交付/研发日报示例，可与首页工作台截图（`docs/assets/dashboard-home-full.png`）对照查看。

## 一、今日结论

- 项目主线功能已完整闭环：认证与权限、知识库/文档、文档异步流水线、混合检索 RAG 问答、工单/通知、历史/反馈、搜索与首页工作台。
- 真实 RAG 链路已落地并完成端到端验证：文档上传 → 切片 → Embedding → Qdrant dense/sparse 写入 → 混合召回 → 引用问答 → 删除清理。
- 工程化收尾完成：Git 仓库、CI、单元/集成测试、Docker Compose 部署、RAG 架构与演示文档均已齐备。

## 二、工作台关键指标

| 指标 | 当日数值 | 说明 |
|---|---|---|
| 待处理工单 | 1 | 共 4 张工单（含演示数据） |
| 已回复工单 | 1 | 等待用户确认或关闭 |
| 文档就绪率 | 80% | 4 / 5 篇可检索（1 篇为失败重试演示样例） |
| 回答好评率 | 33% | 1 好评 / 2 差评（种子反馈样例） |
| 可访问知识库 | 4 个 | 产品使用、客户服务、治理规范、部署运维 |
| 启用账号 | 3 个 | 普通用户 / 客服 / 全局管理员等演示身份 |
| 切片与向量点 | 18 个 | 4 篇就绪文档重建后的 Qdrant point 数 |

## 三、今日完成

1. **RAG 核心**
   - 文档章节感知切片（`CHUNK_SIZE_CHARS=600`、`CHUNK_OVERLAP_CHARS=80`）与内容哈希；
   - Embedding 适配层：本地 BGE-M3（dense + sparse）与离线确定性哈希回退；
   - Qdrant 双向量集合与 payload 过滤（`kb_id` / `document_id` / `active` / `embedding_provider`）；
   - 混合检索：dense + sparse 双路召回、RRF 融合、词项重排、可选 cross-encoder 重排；
   - MySQL 二次权限校验、置信度阈值、弱证据提示、无证据拒答并自动建单；
   - OpenAI-compatible LLM 流式生成客户端，未配置或失败时回退引用抽取式回答。
2. **文档流水线**
   - 解析 → 切片 → Embedding → Qdrant 写入 → MySQL 章节/切片事务切换；
   - 替换/重建失败回滚并保留旧版本；成功后清理旧向量与旧文件；删除文档同步清理向量；
   - 新增全量重建脚本 `app/scripts/reindex_documents.py`，已在容器内验证 4 篇文档重建成功。
3. **工程化与质量**
   - 后端 56 项单元测试 + 2 项真实依赖集成测试通过，Ruff 检查/格式通过；
   - 前端 16 项 Vitest、类型检查、ESLint、生产构建通过；
   - GitHub Actions CI 配置完成（MySQL 8 / Redis 7 / Qdrant 1.12 服务）；
   - API/Worker 镜像依赖层缓存优化、Nginx 动态 upstream 解析、RAG 与演示文档补齐。

## 四、验证记录

```text
后端: 58 passed（含集成）；默认运行 56 passed, 2 skipped
前端: 16 passed；vue-tsc / eslint / vite build 通过
容器: mysql / redis / qdrant / api / frontend / worker 全部运行
端到端: 上传 Markdown → 3 章节 2 切片 → Qdrant 18→20 → 引用问答命中新文档 → 删除后 Qdrant 回到 18
```

## 五、风险与阻塞

| 事项 | 状态 | 说明 / 下一步 |
|---|---|---|
| 本地 BGE-M3 模型权重 | 待外部提供 | 当前默认使用确定性哈希向量保证离线可运行；配置 `EMBEDDING_MODEL_PATH` 后切换并重建索引 |
| 内部 LLM 网关 | 待部署配置 | 代码已实现 OpenAI-compatible 流式客户端；配置 `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY` 后启用 |
| 演示失败文档 | 可重试 | “移动端接入补充说明”为失败重试演示样例，可在文档管理页重试恢复 |
| 反馈好评率偏低 | 样例数据现象 | 当前为种子演示反馈（1 好评 / 2 差评），用于展示反馈洞察页面 |

## 六、明日计划

1. 接入本地 BGE-M3 权重与内部 LLM 网关，使用 20–30 条业务问答样例校准召回阈值与重排参数。
2. 补充客户知识库真实文档与 OCR 样例，验证 PDF/扫描件解析与失败重试链路。
3. 根据反馈洞察补齐“引用不相关 / 步骤缺失”类差评的检索评测与回归测试。
4. 将仓库推送至 GitHub 并完善演示截图与发布说明。

## 七、数据口径

- 指标来自首页工作台接口 `GET /api/v1/home/summary` 与演示种子数据；
- 截图见 [`docs/assets/dashboard-home-full.png`](assets/dashboard-home-full.png)；
- 数据结构说明见 [`docs/data-dictionary.md`](data-dictionary.md)。
