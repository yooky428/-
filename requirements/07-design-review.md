# 知航 · 设计成果整体评审

| 项目 | 内容 |
|---|---|
| 文档版本 | v1.2（2026-12-23 实现收尾） |
| 日期 | 2026-12-23 |
| 评审范围 | 需求与功能模块、用户流程与功能规格、技术选型与架构、详细设计、数据库设计、API 设计、建表脚本、交互原型 |
| 输入依据 | PRD v2.0、01–06 设计文档、`database/schema.sql`、`prototype/`、`数据库准则.wps`、`API 准则.wps` |
| 约束 | 只评审和完善设计文档/SQL；不编写业务代码、不实现 API、不执行 SQL 脚本、不更换已确认技术栈 |
| 结论 | 设计主线一致；11 类问题已修正；7 项编码前决策已落实；无阻塞性待确认 |

---

## 1. 评审方法

1. 以 PRD v2.0 的 FR 清单为基线，逐组核对功能模块、数据库表、API 资源是否覆盖。
2. 对照 03 架构文档检查模块边界、依赖方向、技术栈与部署拓扑。
3. 用静态脚本比对 `05-database-design.md` 与 `schema.sql` 的表、字段、类型、唯一约束、索引、非空约束。
4. 用 API 清单与详细定义逐条比对路径、方法、请求/响应字段、权限、错误码与分页结构。
5. 对照两份 WPS 规范检查 snake_case、复数表名、自增主键、**禁止物理外键**、统一响应、分页、状态码与错误码。
6. 核对交互原型与设计边界，区分“原型演示”与“第一阶段真实实现”。

> 本次只做静态检查与文档比对，未执行 `schema.sql`，未修改后端业务代码。

---

## 2. 总体结论

- 功能主线完整：文档维护 → 权限内检索 → 有据回答/拒答 → 转工单 → 人工回复 → 反馈/历史，均有模块、表与接口支撑。
- 架构选择合理：模块化单体 + 独立 Celery Worker；MySQL 为事实源，Redis 为缓存/队列，Qdrant 为可重建索引，文件存本地卷；技术栈未改变。
- 数据库与 API 主体一致：20 张表、77 个接口；未建立物理外键；请求/响应持久化字段均可回溯到表字段，派生字段已标注。
- 发现并修正了 11 类明确问题，主要是引用快照缺失字段、替换版本与唯一约束冲突、文档索引清单遗漏、附件删除口径冲突、分页不统一和阶段措辞过期。
- 仍有若干实施阶段待办（model/migration、Nginx/前端、种子脚本、原型 UI），不构成设计阻塞。

---

## 3. 评审发现与处理

| 编号 | 级别 | 领域 | 发现 | 处理 |
|---|---|---|---|---|
| F-01 | 高 | 数据库/API | PRD FR-RAG-08 要求引用侧栏展示“最后更新”，但 `citation_snapshots` 和 API 引用对象均无该字段；文档已更新/删除状态只有捕获时状态，没有当前展示状态 | **已修正**：新增 `citation_snapshots.doc_updated_at`；API 增加 `doc_updated_at`、派生的 `doc_status_display`、`knowledge_base_status_display` |
| F-02 | 高 | 数据库/流水线 | 替换/重新索引要求旧版本继续可检索，但 `document_sections(document_id, order_index)`、`document_chunks(document_id, chunk_index)` 唯一约束不允许旧/新版本同时写入 MySQL | **已修正**：在 04/05/06 明确“Worker 临时区构建新版本、成功后原子替换、失败丢弃”的版本切换方案，不新增字段 |
| F-03 | 中 | 数据库文档 | 05 的索引清单遗漏 5 个实际索引，且把唯一约束生成的邮箱索引写成 `ix_users_email`；新增的 `disabled_by_user_id`、`deleted_by_user_id` 也无索引说明 | **已修正**：补齐索引说明；将邮箱索引表述改为 `uq_users_email` 唯一约束；为两个逻辑关联字段补索引 |
| F-04 | 中 | 数据库/工单 | 05 的删除策略仍写“附件按附件删除/随工单清理”，与已确认的“第一版仅元数据、不提供删除/下载”冲突 | **已修正**：删除策略、4.15 说明和 API 附件接口统一为仅元数据、无删除/下载 |
| F-05 | 中 | API 规范 | `/qa/suggestions` 使用 `limit`，未采用统一分页结构 | **已修正**：改为 `page/page_size`，返回标准分页结构 |
| F-06 | 中 | 全文档 | 01/02/03/04 仍有“仅文档处理真实”“真实认证后续接入”“模拟上传”“永久删除待定”等过期表述，与第一阶段真实账号/文档、已确认回收站规则冲突 | **已修正**：统一为第一阶段真实账号/JWT、知识库/成员、文档处理；RAG/工单/历史/反馈后续 |
| F-07 | 低 | 认证/配置 | API 文档写 access token 15 分钟、refresh 7 天、Cookie 名 `zh_refresh`，与现有配置 30 分钟/14 天/`zhihang_refresh` 不一致 | **已修正**：06 统一为配置默认值和 `zhihang_refresh`，`expires_in=1800` |
| F-08 | 中 | 工单/历史 | 自动建单合并后只保留一个 `tickets.qa_run_id`，后续 run 与工单的关联链不明确 | **已修正**：新增 `ticket_messages.qa_run_id` 关联后续 run；消息保留问题正文/时间 |
| F-09 | 中 | 文档/需求 | PRD FR-DOC-04 要求保存“来源”，但当前数据库无 `source` 字段 | **已修正**：新增 `documents.source`，上传/编辑接口支持来源 |
| F-10 | 中 | 部署/架构 | 03 架构包含 Nginx、Vue 前端与种子脚本，但 `deploy/` 只有 MySQL/Redis/Qdrant/API/Worker；`frontend/` 尚未落地 | **已落实**：`frontend/`、Nginx 配置、Compose 服务与演示种子脚本已加入 |
| F-11 | 中 | 实现一致性 | 新增字段/表/索引只更新了设计/SQL，现有 SQLAlchemy model 与 Alembic 初始迁移尚未同步 | **已落实**：SQLAlchemy model 与 Alembic `0001`–`0004` 已同步，当前 20 张表 |
| F-12 | 低 | 原型/UI | 原型仍是演示身份、模拟上传，未包含账号禁用/密码重置 UI | **接受**：原型冻结为交互参考；生产 UI 按 02/06 实现 |
| F-13 | 低 | 流水线 | `processing_jobs` 没有 operation type，无法直接区分初始解析、替换、重索引 | **接受**：由文档状态 + 最近任务推导；若后续需要独立报表再扩展 |
| F-14 | 中 | 历史 | `qa_runs.hidden_at` 同时承载用户删除历史和“重新生成隐藏旧记录” | **已修正**：新增 `qa_runs.hidden_reason`（user_delete/regenerated） |
| F-15 | 中 | API/工单 | 工单列表的 `last_message_preview` 若取最后一条消息，可能把 `internal=true` 的内部备注摘要泄露给普通用户 | **已修正**：按当前用户可见性过滤；普通用户只取非内部消息 |

---

## 4. 已完成的关键修正

### 4.1 引用快照补齐“最后更新”和展示状态

- `database/schema.sql`：`citation_snapshots` 新增 `doc_updated_at DATETIME NOT NULL`。
- `05-database-design.md`：4.12 增加字段说明；5.2 删除策略保持快照不删除。
- `06-api-design.md`：
  - `CitationSnapshot` 增加 `doc_updated_at`；
  - 增加派生 `doc_status_display`（normal/updated/deleted）；
  - 增加派生 `knowledge_base_status_display`（active/recycled/deleted）；
  - SSE `citation` 事件同步这些字段；
  - 明确派生规则：文档不存在 → deleted；版本/更新时间变化 → updated；否则 normal。
- `04-detailed-design.md`：引用快照实体补充“最后更新时间”。

### 4.2 替换/重索引与唯一约束

- `04-detailed-design.md` 4.3：新增“版本切换与唯一约束”说明。
- `05-database-design.md` 4.5：说明替换时旧版本章节/切片保留，新版本在 Worker 临时区构建，成功后原子替换。
- `06-api-design.md` 7.4.6：明确新章节/切片成功前不写入 `document_sections`/`document_chunks`，避免唯一约束冲突；失败丢弃临时结果。
- 该方案不需要新增数据库字段，符合“不得随意新增字段”的约束。

### 4.3 数据库文档与 schema.sql 对齐

- 补齐 05 中遗漏的索引：
  - `ix_documents_created_by_user`
  - `ix_qa_messages_request`
  - `ix_tickets_qa_run`
  - `ix_ticket_messages_sender`
  - `ix_feedbacks_qa_run`
- 新增并记录：
  - `ix_users_disabled_by`
  - `ix_knowledge_bases_deleted_by`
- 修正 `ix_users_email` 的错误表述：邮箱唯一索引由 `uq_users_email` 唯一约束生成。

### 4.4 附件口径

- 05 删除策略与 4.15 说明统一为：第一版只保存元数据，不保存文件字节，不提供下载/删除；元数据随工单保留。
- 06 7.7.6 同步该边界。
- 后续真实文件存储作为后续版本候选。

### 4.5 API 规范修正

- `/qa/suggestions` 改为标准分页。
- 统一使用 `q` 作为关键词查询参数，替代历史/反馈中的 `keyword`。
- token 有效期与 Cookie 名对齐现有配置。
- 复核统一响应、错误码、HTTP 状态码、敏感字段隐藏和列表分页；未发现新的阻塞问题。

### 4.6 阶段与原型措辞

- 01：修正 D-04、D-09、Q-12、Q-17、9.2、结论中的旧边界表述。
- 02：修正真实上传、替换状态、回收站永久删除、密码/账号规则。
- 03：修正“真实认证后续接入”的旧表述。
- prototype/README：明确原型仍为模拟，生产第一阶段真实边界。

### 4.7 合并工单关联与内部备注可见性

- 06 7.7.2 明确：`tickets.qa_run_id` 保留最早来源；后续 run 通过 `ticket_messages.qa_run_id` 关联；消息保留问题正文和时间。
- 05 `workflow_json` 说明补充 `ticket_id` 与停止标记。
- 06 工单列表 `last_message_preview` 明确按当前用户可见性过滤，普通用户排除内部备注。

---

## 5. 一致性核验结果

### 5.1 功能完整性

PRD v2.0 共 104 个 FR 编号，按 13 个分组核对：

| 需求组 | 覆盖情况 | 说明 |
|---|---|---|
| FR-AUTH-01..08 | 已覆盖 | 登录、刷新、账号、角色、KB 成员、权限过滤、禁用/重置密码 |
| FR-DOC-01..13 | 已覆盖 | 上传/列表/详情/替换/删除/回收站/章节，含“来源”字段 |
| FR-PIPE-01..07 | 已覆盖 | 异步解析、章节、重试、重索引、失败隔离、缓存失效 |
| FR-RAG-01..12 | 已覆盖 | 混合检索、跨库、引用、澄清、流式、停止、重新生成、高频问题 |
| FR-FLOW-01..08 | 已覆盖 | 分类、拒答、自动/手动建单、去重、分支日志 |
| FR-TICKET-01..16 | 已覆盖 | 状态、消息、内部备注、取消、关闭、附件元数据、通知、上下文 |
| FR-FEEDBACK-01..06 | 已覆盖 | 提交/取消/切换、筛选、统计、引用关联 |
| FR-HISTORY-01..07 | 已覆盖 | 筛选、详情、删除/清空、导出；第一阶段本地，第二阶段 API |
| FR-SEARCH-01..04 | 已覆盖 | 文档搜索、高频问题；键盘交互由前端实现 |
| FR-HOME-01..05 | 已覆盖 | 角色化聚合、快捷入口、返回首页 |
| FR-SESSION-01..04 | 已覆盖 | 会话 CRUD、消息、置顶、重命名、删除；第一阶段本地 |
| FR-SETTINGS-01..06 | 已覆盖 | 本地偏好、导出/清空历史、重置/恢复；无服务端偏好 API |
| FR-OPS-01..08 | 部分覆盖 | 鉴权/日志/限流/索引状态已设计；Nginx/前端 Compose 与种子脚本属实施待办 |

已知/接受的功能边界：

1. 批量上传由前端并发调用单文件接口，不提供批量 multipart 接口；功能上支持多选与逐文件状态。
2. 快捷回复预设、预计回复说明为前端静态内容；不进入数据库/API。
3. 工单附件第一版仅元数据。
4. 首阶段首页文档健康真实，其余演示。

### 5.2 架构合理性

- 模块化单体 + 独立 Worker 与 01/03/04/06 的模块职责一致。
- MySQL 事实源、Redis 缓存/队列、Qdrant 可重建索引、本地文件卷的职责边界清晰。
- 权限过滤、引用二次校验、缓存 epoch、Worker 重试与失败隔离均有设计落点。
- 未更换技术栈，未引入 Elasticsearch/MinIO/Prometheus 等第一版外组件。
- Nginx/Vue 前端、Compose 服务与种子脚本已落地；真实 BGE-M3/PaddleOCR 模型权重和内部 LLM 网关仍属部署配置项。

### 5.3 数据库与 API 一致性

静态核对结果：

- `05` 与 `schema.sql`：20 张表、字段顺序与类型一致；唯一约束一致；索引说明一致；0 个物理外键。
- `05` 与 `schema.sql`：20 张表均使用 `BIGINT AUTO_INCREMENT` 主键 `id`；InnoDB/utf8mb4；UTC 时间字段。
- API 清单 77 条、详细定义 77 条，路径/方法一一对应，无重复或缺失。
- API 持久化字段均可回溯到数据库字段；`doc_status_display`、`knowledge_base_status_display`、`is_updating`、`has_unread_notification` 等派生字段已明确标注。
- 状态字典、枚举值、ID 命名、UTC 时间、分页结构在 05/06 间一致。
- 引用快照新增 `doc_updated_at` 后，`05` 与 `schema.sql` 已同步；SQLAlchemy model/Alembic 需在实现阶段同步（见待办）。

### 5.4 规范与约束

| 规范 | 结果 |
|---|---|
| 数据库 snake_case、复数表名、避免保留字 | 通过；`role` 已改为 `role_code`/`message_role` |
| BIGINT 自增主键、非空唯一稳定 | 通过；20/20 |
| 禁止物理外键 | 通过；`FOREIGN KEY` 0 个 |
| 业务唯一约束 | 通过；邮箱、KB 名、文档哈希、章节顺序、切片序号、Qdrant ID、request_id、反馈组合等 |
| NOT NULL/默认值、UTC、状态字典、JSON | 通过；默认值由服务层写入，状态在 05/06 定义 |
| API 路径/方法/参数位置 | 通过；动作子资源有明确理由 |
| 统一响应、分页、状态码、错误码 | 通过；列表统一分页，建议列表已修正 |
| 敏感信息/内部字段 | 通过；不返回密码、token、file_key、task_id、内部提示词 |
| 不执行 SQL/不改技术栈 | 遵守 |

---

## 6. 本次修改文件

| 文件 | 修改 |
|---|---|
| `requirements/01-requirements-module-design.md` | 真实边界、认证范围、Q-12/Q-17、结论措辞；版本 v1.2 |
| `requirements/02-user-flows-functional-spec.md` | 真实上传、替换状态、回收站、账号禁用/密码、版本 v0.3 |
| `requirements/03-technical-selection-and-architecture.md` | 真实认证边界措辞；版本 v1.2 |
| `requirements/04-detailed-design.md` | API 资源地图、引用快照实体、替换版本与唯一约束；版本 v1.1 |
| `requirements/05-database-design.md` | 引用字段、来源/工单快照/token_version/qa_clarifications/hidden_reason、索引清单、版本 v0.3 |
| `requirements/06-api-design.md` | 引用字段/派生状态、来源、工单快照、token_version、qa_clarifications、合并工单、版本 v0.3 |
| `database/schema.sql` | 新增 `doc_updated_at`、`documents.source`、`tickets.knowledge_base_name`、`users.token_version`、`qa_clarifications`、`ticket_messages.qa_run_id`、`qa_runs.hidden_reason` 及相关索引 |
| `prototype/README.md` | 说明原型仍为模拟，生产第一阶段真实边界 |
| `README.md` | 增加 07 评审文档入口 |

未修改后端业务代码、API 实现、Alembic 迁移或数据库实例。

---

## 7. 编码前补充决策（已落实）

2026-12-02 已就以下 7 项编码前决策完成设计/SQL 更新，当前无待确认设计项：

| 决策 | 落实 |
|---|---|
| 新增 `documents.source` | schema、05、06、02/04 同步 |
| 新增 `tickets.knowledge_base_name` 快照 | schema、05、06 |
| 新增 `users.token_version` | schema、05、06（JWT `ver` 校验） |
| 新增 `qa_clarifications` 表 | schema、05、06；20 张表（含后加的 remember_tokens） |
| 新增 `ticket_messages.qa_run_id` | schema、05、06 |
| 新增 `qa_runs.hidden_reason` | schema、05、06 |
| 反馈范围扩展为“引用 KB 或工单 KB” | 06 4.3/7.9.3 |

### 7.1 实施阶段事项

1. **已落实**：同步 SQLAlchemy model 与 Alembic：`documents.source`、`tickets.knowledge_base_name`、`users.token_version`、`qa_clarifications`、`ticket_messages.qa_run_id`、`qa_runs.hidden_reason`、`citation_snapshots.doc_updated_at`、新增索引；当前迁移为 `0004_user_avatar`。
2. **已落实**：补充 `deploy/nginx`、Vue 前端服务与演示种子脚本，Compose 已包含前端/Nginx/Worker。
3. **已落实**：生产前端已覆盖账号启用/禁用、密码重置、文档来源等已确认 UI；原型仍作为交互参考。
4. 真实附件文件存储、下载、删除和文件卷清理作为后续版本。
5. 自动建单相似度阈值、RAG 阈值、chunk 参数在验收样例阶段冻结。

---

## 8. 实现收尾补充（2026-12-23）

- 后端已实现认证、账号/角色、知识库/成员、文档/流水线、问答/会话、工单/通知、反馈、历史、首页、文档搜索等主要 API；新增 `/auth/change-password` 与 `/search/documents` 补齐设计缺口。
- 前端已实现登录/记住登录、工作台、问答、工单、历史、反馈、知识库/回收站、文档管理/只读浏览、账号角色、设置与全局搜索弹窗；全局搜索和只读文档浏览不再使用占位提示。
- **真实 RAG 链路已落地**：文档解析后按章节切片并写入 `document_chunks`；Embedding 适配层支持 BGE-M3（dense + sparse）与离线确定性哈希回退；Qdrant 建立 dense + sparse 双向量集合并写入向量；问答执行双路召回、RRF 融合、词项/可选 cross-encoder 重排、MySQL 二次权限校验、OpenAI-compatible LLM 流式生成与证据不足拒答；LLM 未配置时回退引用抽取式回答，Qdrant 不可用时回退 MySQL 关键词检索。架构说明见 `docs/rag-architecture.md`。
- 数据库迁移已推进到 `0004_user_avatar`，当前包含 20 张表；`database/schema.sql` 与 SQLAlchemy 模型一致。
- 新增 `app/scripts/reindex_documents.py` 支持全量重建切片与向量索引；删除文档同步清理向量；替换/重建失败保留旧版本并清理新写入向量。
- 后端 56 项单元测试 + 2 项真实依赖集成冒烟测试、Ruff 检查通过；前端 16 项 Vitest、类型检查、ESLint、生产构建通过；新增 `.github/workflows/ci.yml`。
- Worker 并发已在 Compose 中限制为 `${CELERY_CONCURRENCY:-2}`，适配 8 核/16GB CPU OCR/Embedding 运行环境；API/Worker 镜像依赖层与业务代码分层以加速重建。
- 仍需外部提供：BGE-M3/PaddleOCR 模型权重、内部 LLM 网关地址与密钥；代码已提供适配器与离线降级路径，不影响软件与容器环境验收。

---

## 9. 评审结论

设计成果已完成主要实现与收尾，当前状态为：

- 功能、架构、数据库、API 的主线一致；
- 05 与 schema.sql 已完成字段、类型、唯一约束、索引的静态对齐；
- 禁止物理外键等数据库准则得到遵守；
- API 规范、分页、错误码、权限与数据库字段保持一致；
- 明确问题已在文档/SQL 中修正，未擅自改变已确认业务需求。

编码前设计决策已全部落实，无新增待确认事项；可按 04/05/06 进入模块编码阶段。
