# 数据字典（Data Dictionary）

知航 · 企业知识库工单助手 — MySQL 8.0 数据模型说明。数据源：`database/schema.sql`、`requirements/05-database-design.md` 与 SQLAlchemy 模型。

## 概览

| 项目 | 内容 |
|---|---|
| 数据库 | MySQL 8.0，字符集 `utf8mb4`，排序规则 `utf8mb4_0900_ai_ci` |
| 表数量 | 20 张业务表 + `alembic_version` |
| 主键规范 | `BIGINT AUTO_INCREMENT` |
| 外键策略 | **不建立物理外键**，逻辑关联由应用层校验与维护 |
| 命名规范 | 表名/字段 `snake_case`；时间统一 UTC `DATETIME` |
| 迁移管理 | Alembic（当前 head：`0004_user_avatar`） |

## 表清单

| # | 表名 | 中文名 | 字段数 | 说明 |
|---|---|---|---|---|
| 1 | `users` | 用户 | 12 | 用户账号、登录标识、密码摘要与状态 |
| 2 | `remember_tokens` | 记住登录令牌 | 8 | 记住登录令牌（仅保存 SHA-256 摘要） |
| 3 | `user_roles` | 用户全局角色 | 3 | 用户全局角色（RBAC） |
| 4 | `knowledge_bases` | 知识库 | 12 | 知识库主数据与回收站状态 |
| 5 | `knowledge_base_members` | 知识库成员 | 5 | 知识库成员及管理员标记 |
| 6 | `documents` | 文档 | 17 | 文档元数据、版本、状态与负责人 |
| 7 | `document_sections` | 文档章节 | 8 | 文档解析章节与页码 |
| 8 | `document_chunks` | 文档切片 | 9 | 文档切片及 Qdrant 点映射 |
| 9 | `processing_jobs` | 文档处理任务 | 10 | 文档处理任务状态与错误信息 |
| 10 | `qa_threads` | 问答会话 | 7 | 用户问答会话 |
| 11 | `qa_messages` | 会话消息 | 8 | 会话消息与回答载荷 |
| 12 | `qa_runs` | 问答执行/历史/分支日志 | 18 | 问答执行、回答、耗时与模型元数据 |
| 13 | `citation_snapshots` | 引用快照 | 15 | 回答引用快照（版本/片段/状态） |
| 14 | `tickets` | 工单 | 15 | 用户工单与状态流转 |
| 15 | `ticket_messages` | 工单消息 | 7 | 工单消息、客服回复与内部备注 |
| 16 | `ticket_attachments` | 工单附件 | 9 | 工单附件元数据 |
| 17 | `notifications` | 站内通知 | 6 | 站内通知与已读状态 |
| 18 | `feedbacks` | 反馈 | 7 | 回答点赞/点踩反馈 |
| 19 | `audit_logs` | 审计日志 | 9 | 关键操作审计日志 |
| 20 | `qa_clarifications` | 待澄清状态 | 12 | 待澄清问题与用户补充回答 |

## 实体关系图（逻辑关联）

> 下列关系均为逻辑关联，数据库层面不存在物理外键。

```mermaid
erDiagram
  USER ||--o{ USER_ROLE : has
  USER ||--o{ REMEMBER_TOKEN : remembers
  USER ||--o{ KNOWLEDGE_BASE_MEMBER : joins
  KNOWLEDGE_BASE ||--o{ KNOWLEDGE_BASE_MEMBER : contains
  KNOWLEDGE_BASE ||--o{ DOCUMENT : owns
  DOCUMENT ||--o{ DOCUMENT_SECTION : has
  DOCUMENT_SECTION ||--o{ DOCUMENT_CHUNK : splits
  DOCUMENT ||--o{ PROCESSING_JOB : processes

  USER ||--o{ QA_THREAD : owns
  QA_THREAD ||--o{ QA_MESSAGE : contains
  QA_THREAD ||--o{ QA_RUN : executes
  USER ||--o{ QA_RUN : asks
  USER ||--o{ QA_CLARIFICATION : requests
  QA_THREAD ||--o{ QA_CLARIFICATION : holds
  QA_RUN ||--o{ CITATION_SNAPSHOT : cites
  QA_RUN ||--o{ FEEDBACK : receives
  USER ||--o{ FEEDBACK : gives

  USER ||--o{ TICKET : creates
  TICKET ||--o{ TICKET_MESSAGE : contains
  QA_RUN ||--o{ TICKET_MESSAGE : links
  TICKET ||--o{ TICKET_ATTACHMENT : has
  TICKET_MESSAGE ||--o{ TICKET_ATTACHMENT : attaches
  TICKET ||--o{ CITATION_SNAPSHOT : carries
  USER ||--o{ NOTIFICATION : receives
  TICKET ||--o{ NOTIFICATION : triggers
  USER ||--o{ AUDIT_LOG : acts
```

## 表结构明细

### 4.1 users（用户）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 用户 ID |
| name | VARCHAR(80) | NOT NULL | 姓名 |
| email | VARCHAR(255) | NOT NULL, UNIQUE `uq_users_email` | 登录邮箱 |
| phone | VARCHAR(20) | NULL, UNIQUE `uq_users_phone` | 登录手机号；未设置时为 NULL |
| avatar_key | VARCHAR(32) | NULL | 头像键：预设头像或 `custom:<令牌>`；未设置为 NULL |
| password_hash | VARCHAR(255) | NOT NULL | Argon2 等密码摘要 |
| token_version | INTEGER | NOT NULL | 令牌版本；禁用/改密/重置密码时递增，应用默认 0 |
| status | VARCHAR(20) | NOT NULL | `active` / `disabled` |
| disabled_at | DATETIME | NULL | 禁用时间 |
| disabled_by_user_id | BIGINT | NULL | 执行禁用的全局管理员 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |
| updated_at | DATETIME | NOT NULL | UTC 更新时间 |

索引：唯一约束 `uq_users_email`、`uq_users_phone` 同时提供登录字段唯一索引；另有 `ix_users_status`、`ix_users_disabled_by`。MySQL 唯一索引允许多个 NULL，未绑定手机号的账号不冲突。
**SQL 索引/唯一约束**：唯一约束 `uq_users_email` (`email`)；唯一约束 `uq_users_phone` (`phone`)；索引 `ix_users_disabled_by` (`disabled_by_user_id`)；索引 `ix_users_status` (`status`)。

### 4.1.1 remember_tokens（记住登录令牌）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 记录 ID |
| user_id | BIGINT | NOT NULL, INDEX `ix_remember_tokens_user` | 所属用户 |
| token_hash | VARCHAR(64) | NOT NULL, UNIQUE `uq_remember_tokens_hash` | 令牌 SHA-256 十六进制摘要 |
| user_token_version | INTEGER | NOT NULL | 签发时的 `users.token_version`；版本变化后令牌失效 |
| expires_at | DATETIME | NOT NULL, INDEX `ix_remember_tokens_expires` | 到期时间（UTC），默认签发后 30 天 |
| last_used_at | DATETIME | NULL | 最近一次通过该令牌切换成功的时间 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |
| updated_at | DATETIME | NOT NULL | UTC 更新时间 |

索引：`uq_remember_tokens_hash` 用于按摘要查找并保证唯一；`ix_remember_tokens_user` 支持按用户撤销/清理；`ix_remember_tokens_expires` 支持清理过期记录。签发新令牌时会顺手删除同一用户的过期记录，令牌数量按用户与到期时间控制。
**SQL 索引/唯一约束**：唯一约束 `uq_remember_tokens_hash` (`token_hash`)；索引 `ix_remember_tokens_user` (`user_id`)；索引 `ix_remember_tokens_expires` (`expires_at`)。

### 4.2 user_roles（用户全局角色）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 关系 ID |
| user_id | BIGINT | NOT NULL, INDEX | 用户 ID |
| role_code | VARCHAR(32) | NOT NULL | `user` / `kb_admin` / `agent` / `global_admin` |

唯一约束：`(user_id, role_code)` `uq_user_roles_user_role`。
索引：`ix_user_roles_user_id`。
**SQL 索引/唯一约束**：唯一约束 `uq_user_roles_user_role` (`user_id, role_code`)；索引 `ix_user_roles_user_id` (`user_id`)。

### 4.3 knowledge_bases（知识库）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 知识库 ID |
| name | VARCHAR(120) | NOT NULL, UNIQUE `uq_knowledge_bases_name` | 名称，回收站期间保留；永久删除后随行释放 |
| description | TEXT | NOT NULL | 描述 |
| color | VARCHAR(16) | NOT NULL | 主题色 |
| status | VARCHAR(20) | NOT NULL | `active` / `recycled` / `purged` |
| created_by_user_id | BIGINT | NOT NULL, INDEX | 创建人 |
| deleted_by_user_id | BIGINT | NULL | 删除人 |
| deleted_at | DATETIME | NULL | 删除时间 |
| purge_at | DATETIME | NULL | 30 天后永久删除时间 |
| version_epoch | INTEGER | NOT NULL | 缓存版本；文档/KB 变更递增 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |
| updated_at | DATETIME | NOT NULL | UTC 更新时间 |

唯一：名称。
索引：`ix_knowledge_bases_status`、`ix_knowledge_bases_created_by`、`ix_knowledge_bases_deleted_by`。
**SQL 索引/唯一约束**：唯一约束 `uq_knowledge_bases_name` (`name`)；索引 `ix_knowledge_bases_created_by` (`created_by_user_id`)；索引 `ix_knowledge_bases_deleted_by` (`deleted_by_user_id`)；索引 `ix_knowledge_bases_status` (`status`)。

### 4.4 knowledge_base_members（知识库成员）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 关系 ID |
| knowledge_base_id | BIGINT | NOT NULL, INDEX | 知识库 ID |
| user_id | BIGINT | NOT NULL, INDEX | 用户 ID |
| is_admin | BOOL | NOT NULL | 是否知识库管理员 |
| joined_at | DATETIME | NOT NULL | 加入时间 |

唯一：`(knowledge_base_id, user_id)` `uq_kb_members_kb_user`。
索引：`ix_kb_members_kb_id`、`ix_kb_members_user_id`。
**SQL 索引/唯一约束**：唯一约束 `uq_kb_members_kb_user` (`knowledge_base_id, user_id`)；索引 `ix_kb_members_kb_id` (`knowledge_base_id`)；索引 `ix_kb_members_user_id` (`user_id`)。

### 4.5 documents（文档）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 文档 ID |
| knowledge_base_id | BIGINT | NOT NULL, INDEX | 所属知识库 |
| title | VARCHAR(255) | NOT NULL | 文档标题 |
| source | VARCHAR(255) | NOT NULL | 来源（上传/外部系统/自编等），应用默认空字符串 |
| doc_type | VARCHAR(16) | NOT NULL | PDF / DOCX / MD |
| version | VARCHAR(32) | NOT NULL | 文档版本 |
| file_key | VARCHAR(500) | NOT NULL | 文件存储 key，不直接暴露 |
| file_hash | VARCHAR(64) | NOT NULL | SHA-256 哈希 |
| size_bytes | BIGINT | NOT NULL | 文件大小 |
| page_count | INTEGER | NULL | PDF 实际页数；DOCX/MD 可为空 |
| owner_user_id | BIGINT | NOT NULL, INDEX | 负责人 |
| created_by_user_id | BIGINT | NOT NULL, INDEX | 上传人 |
| status | VARCHAR(20) | NOT NULL | `pending` / `parsing` / `success` / `failed` |
| error_message | TEXT | NULL | 解析/索引错误 |
| indexed_at | DATETIME | NULL | 索引完成时间 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |
| updated_at | DATETIME | NOT NULL | UTC 更新时间 |

唯一：`(knowledge_base_id, file_hash)` `uq_documents_kb_hash`。
索引：`ix_documents_kb_status`、`ix_documents_status`、`ix_documents_owner_user`、`ix_documents_created_by_user`、`ix_documents_updated_at`。
**SQL 索引/唯一约束**：唯一约束 `uq_documents_kb_hash` (`knowledge_base_id, file_hash`)；索引 `ix_documents_created_by_user` (`created_by_user_id`)；索引 `ix_documents_kb_status` (`knowledge_base_id, status`)；索引 `ix_documents_owner_user` (`owner_user_id`)；索引 `ix_documents_status` (`status`)；索引 `ix_documents_updated_at` (`updated_at`)。

### 4.6 document_sections（文档章节）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 章节 ID |
| document_id | BIGINT | NOT NULL, INDEX | 文档 ID |
| title | VARCHAR(255) | NOT NULL | 章节标题 |
| page_from | INTEGER | NULL | 起始页 |
| page_to | INTEGER | NULL | 结束页 |
| order_index | INTEGER | NOT NULL | 章节顺序 |
| content | MEDIUMTEXT | NOT NULL | 章节文本（当前版本），支持长章节 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |

唯一：`(document_id, order_index)` `uq_sections_document_order`。
索引：`ix_sections_document_id`。
**SQL 索引/唯一约束**：唯一约束 `uq_sections_document_order` (`document_id, order_index`)；索引 `ix_sections_document_id` (`document_id`)。

### 4.7 document_chunks（文档切片）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 切片 ID |
| document_id | BIGINT | NOT NULL, INDEX | 文档 ID |
| section_id | BIGINT | NULL, INDEX | 所属章节 |
| chunk_index | INTEGER | NOT NULL | 文档内切片序号 |
| content | TEXT | NOT NULL | 当前版本切片文本 |
| content_hash | VARCHAR(64) | NOT NULL | 内容哈希 |
| qdrant_point_id | VARCHAR(80) | NOT NULL, UNIQUE | Qdrant 点 ID |
| active | BOOL | NOT NULL | 是否参与检索 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |

唯一：`(document_id, chunk_index)` `uq_chunks_document_index`、`qdrant_point_id` `uq_chunks_qdrant_point`。
索引：`ix_chunks_document_id`、`ix_chunks_section_id`、`ix_chunks_active`。
**SQL 索引/唯一约束**：唯一约束 `uq_chunks_document_index` (`document_id, chunk_index`)；唯一约束 `uq_chunks_qdrant_point` (`qdrant_point_id`)；索引 `ix_chunks_active` (`active`)；索引 `ix_chunks_document_id` (`document_id`)；索引 `ix_chunks_section_id` (`section_id`)。

### 4.8 processing_jobs（文档处理任务）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 任务 ID |
| document_id | BIGINT | NOT NULL, INDEX | 文档 ID |
| task_id | VARCHAR(80) | NULL, INDEX | Celery 任务 ID |
| status | VARCHAR(20) | NOT NULL | `queued` / `running` / `success` / `failed` |
| step | VARCHAR(40) | NOT NULL | 当前步骤：parse/ocr/chunk/embed/index |
| attempt | INTEGER | NOT NULL | 尝试次数（0–2 次重试） |
| error | TEXT | NULL | 错误摘要 |
| started_at | DATETIME | NULL | 开始时间 |
| finished_at | DATETIME | NULL | 结束时间 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |

索引：`ix_jobs_document_status`、`ix_jobs_task_id`。
**SQL 索引/唯一约束**：索引 `ix_jobs_document_status` (`document_id, status`)；索引 `ix_jobs_task_id` (`task_id`)。

### 4.9 qa_threads（问答会话）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 会话 ID |
| user_id | BIGINT | NOT NULL | 所属用户 |
| title | VARCHAR(80) | NOT NULL | 会话标题 |
| pinned | BOOL | NOT NULL | 是否置顶 |
| last_message_at | DATETIME | NULL | 最近消息时间 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |
| updated_at | DATETIME | NOT NULL | UTC 更新时间 |

索引：`ix_qa_threads_user_updated`。
**SQL 索引/唯一约束**：索引 `ix_qa_threads_user_updated` (`user_id, updated_at`)。

### 4.10 qa_messages（会话消息）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 消息 ID |
| thread_id | BIGINT | NOT NULL | 会话 ID |
| message_role | VARCHAR(16) | NOT NULL | 消息角色：`user` / `assistant` / `system`；避开保留字 `role` |
| message_type | VARCHAR(24) | NOT NULL | `text` / `answer` / `weak` / `refusal` / `clarify` / `ticket` |
| content | TEXT | NOT NULL | 消息正文 |
| payload_json | JSON | NULL | 结构化回答、引用、动作 |
| request_id | VARCHAR(64) | NULL, INDEX | 关联问答请求 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |

索引：`ix_qa_messages_thread_created`、`ix_qa_messages_request`。
**SQL 索引/唯一约束**：索引 `ix_qa_messages_request` (`request_id`)；索引 `ix_qa_messages_thread_created` (`thread_id, created_at`)。

### 4.11 qa_runs（问答执行/历史/分支日志）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 执行记录 ID |
| request_id | VARCHAR(64) | NOT NULL, UNIQUE | 请求追踪 ID |
| user_id | BIGINT | NOT NULL, INDEX | 提问用户 |
| thread_id | BIGINT | NULL, INDEX | 会话；会话删除后由应用置空 |
| question | TEXT | NOT NULL | 原问题 |
| clarification | TEXT | NOT NULL | 用户补充信息 |
| context_question | TEXT | NOT NULL | 追问参考的上一问 |
| classification | VARCHAR(40) | NULL | 问题分类 |
| outcome | VARCHAR(32) | NOT NULL | answer/weak/refusal/escalated |
| answer_text | TEXT | NOT NULL | 历史可独立回看的回答/拒答文本；不依赖会话消息 |
| answer_payload_json | JSON | NULL | 结构化回答数据（引用摘要/动作） |
| workflow_json | JSON | NULL | 分类、检索、证据判断、分支步骤；可含 ticket_id、停止标记 |
| latency_ms | INTEGER | NULL | 总耗时 |
| model | VARCHAR(120) | NULL | 模型标识 |
| token_usage_json | JSON | NULL | token 用量 |
| hidden_at | DATETIME | NULL | 用户从历史列表删除/清空或重新生成时隐藏旧记录的时间 |
| hidden_reason | VARCHAR(32) | NULL | user_delete / regenerated；区分隐藏原因 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |

唯一：`request_id` `uq_qa_runs_request_id`。
索引：`ix_qa_runs_user_created`、`ix_qa_runs_thread_created`。
**SQL 索引/唯一约束**：唯一约束 `uq_qa_runs_request_id` (`request_id`)；索引 `ix_qa_runs_thread_created` (`thread_id, created_at`)；索引 `ix_qa_runs_user_created` (`user_id, created_at`)。

### 4.12 citation_snapshots（引用快照）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 快照 ID |
| qa_run_id | BIGINT | NULL, INDEX | 来源问答运行 |
| ticket_id | BIGINT | NULL, INDEX | 关联工单 |
| document_id | BIGINT | NULL, INDEX | 原文档（可已删除） |
| doc_title | VARCHAR(255) | NOT NULL | 当时文档标题 |
| knowledge_base_id | BIGINT | NULL, INDEX | 当时知识库 |
| knowledge_base_name | VARCHAR(120) | NOT NULL | 当时知识库名 |
| section_title | VARCHAR(255) | NOT NULL | 章节 |
| page | INTEGER | NULL | 页码 |
| snippet | TEXT | NOT NULL | 原文片段 |
| doc_version | VARCHAR(32) | NOT NULL | 版本 |
| owner_name | VARCHAR(80) | NOT NULL | 当时负责人 |
| doc_status_at_capture | VARCHAR(20) | NOT NULL | 当时文档状态 |
| doc_updated_at | DATETIME | NOT NULL | 当时文档 `updated_at`，用于引用侧栏“最后更新” |
| captured_at | DATETIME | NOT NULL | 快照时间 |

索引：`ix_citation_run`、`ix_citation_ticket`、`ix_citation_document`、`ix_citation_kb`。
说明：不设物理外键；文档/知识库删除后快照仍保留。
**SQL 索引/唯一约束**：索引 `ix_citation_document` (`document_id`)；索引 `ix_citation_kb` (`knowledge_base_id`)；索引 `ix_citation_run` (`qa_run_id`)；索引 `ix_citation_ticket` (`ticket_id`)。

### 4.13 tickets（工单）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 工单 ID |
| subject | VARCHAR(255) | NOT NULL | 标题 |
| question | TEXT | NOT NULL | 原始问题 |
| status | VARCHAR(20) | NOT NULL | pending/replied/closed/cancelled |
| source | VARCHAR(16) | NOT NULL | auto/manual |
| creator_user_id | BIGINT | NOT NULL, INDEX | 创建人 |
| knowledge_base_id | BIGINT | NULL, INDEX | 关联知识库 |
| knowledge_base_name | VARCHAR(120) | NOT NULL | 创建时的知识库名称快照，应用默认空字符串 |
| qa_run_id | BIGINT | NULL, INDEX | 来源问答 |
| reason | VARCHAR(80) | NOT NULL | 转人工原因 |
| scope_text | VARCHAR(255) | NOT NULL | 检索范围 |
| closed_at | DATETIME | NULL | 关闭时间 |
| cancelled_at | DATETIME | NULL | 取消时间 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |
| updated_at | DATETIME | NOT NULL | UTC 更新时间 |

索引：`ix_tickets_creator_status`、`ix_tickets_kb_status`、`ix_tickets_qa_run`、`ix_tickets_updated`。
**SQL 索引/唯一约束**：索引 `ix_tickets_creator_status` (`creator_user_id, status`)；索引 `ix_tickets_kb_status` (`knowledge_base_id, status`)；索引 `ix_tickets_qa_run` (`qa_run_id`)；索引 `ix_tickets_updated` (`updated_at`)。

### 4.14 ticket_messages（工单消息）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 消息 ID |
| ticket_id | BIGINT | NOT NULL, INDEX | 工单 |
| qa_run_id | BIGINT | NULL, INDEX | 合并工单时关联的后续问答运行 |
| sender_user_id | BIGINT | NULL, INDEX | 发送人；系统消息可为空 |
| body | TEXT | NOT NULL | 消息正文 |
| internal | BOOL | NOT NULL | 内部备注，用户不可见 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |

索引：`ix_ticket_messages_ticket_created`、`ix_ticket_messages_sender`、`ix_ticket_messages_qa_run`。
**SQL 索引/唯一约束**：索引 `ix_ticket_messages_qa_run` (`qa_run_id`)；索引 `ix_ticket_messages_sender` (`sender_user_id`)；索引 `ix_ticket_messages_ticket_created` (`ticket_id, created_at`)。

### 4.15 ticket_attachments（工单附件）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 附件 ID |
| ticket_id | BIGINT | NOT NULL, INDEX | 所属工单 |
| ticket_message_id | BIGINT | NULL, INDEX | 关联消息；可为空 |
| uploader_user_id | BIGINT | NOT NULL, INDEX | 上传人 |
| file_name | VARCHAR(255) | NOT NULL | 文件名 |
| file_size_bytes | BIGINT | NULL | 文件大小；第一版可为空 |
| content_type | VARCHAR(120) | NULL | MIME/类型 |
| file_key | VARCHAR(500) | NULL | 文件存储 key；第一版可只记录元数据 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |

索引：`ix_ticket_attachments_ticket`、`ix_ticket_attachments_message`、`ix_ticket_attachments_uploader`。
说明：第一版只记录元数据，不保存文件字节，不提供下载/删除；后续接入真实文件存储时使用 `file_key`，不直接暴露存储路径。
**SQL 索引/唯一约束**：索引 `ix_ticket_attachments_message` (`ticket_message_id`)；索引 `ix_ticket_attachments_ticket` (`ticket_id`)；索引 `ix_ticket_attachments_uploader` (`uploader_user_id`)。

### 4.16 notifications（站内通知）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 通知 ID |
| user_id | BIGINT | NOT NULL, INDEX | 接收人 |
| ticket_id | BIGINT | NULL, INDEX | 关联工单 |
| event_type | VARCHAR(40) | NOT NULL | 事件类型 |
| read_at | DATETIME | NULL | 已读时间 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |

索引：`ix_notifications_user_read`、`ix_notifications_ticket`。
**SQL 索引/唯一约束**：索引 `ix_notifications_ticket` (`ticket_id`)；索引 `ix_notifications_user_read` (`user_id, read_at`)。

### 4.17 feedbacks（反馈）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 反馈 ID |
| user_id | BIGINT | NOT NULL | 用户 |
| qa_run_id | BIGINT | NOT NULL, INDEX | 回答运行 |
| rating | VARCHAR(8) | NOT NULL | up/down |
| reason | VARCHAR(120) | NOT NULL | 原因 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |
| updated_at | DATETIME | NOT NULL | UTC 更新时间 |

唯一：`(user_id, qa_run_id)` `uq_feedbacks_user_run`。
索引：`ix_feedbacks_created`、`ix_feedbacks_rating`、`ix_feedbacks_qa_run`。
**SQL 索引/唯一约束**：唯一约束 `uq_feedbacks_user_run` (`user_id, qa_run_id`)；索引 `ix_feedbacks_created` (`created_at`)；索引 `ix_feedbacks_qa_run` (`qa_run_id`)；索引 `ix_feedbacks_rating` (`rating`)。

### 4.18 audit_logs（审计日志）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 审计 ID |
| actor_user_id | BIGINT | NULL, INDEX | 操作者；系统为空 |
| action | VARCHAR(60) | NOT NULL | 操作类型 |
| entity_type | VARCHAR(40) | NOT NULL | 实体类型 |
| entity_id | BIGINT | NULL | 实体 ID，多态关联 |
| before_json | JSON | NULL | 变更前 |
| after_json | JSON | NULL | 变更后 |
| request_id | VARCHAR(64) | NULL | 请求追踪 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |

索引：`ix_audit_entity`、`ix_audit_actor`、`ix_audit_created`。
**SQL 索引/唯一约束**：索引 `ix_audit_actor` (`actor_user_id`)；索引 `ix_audit_created` (`created_at`)；索引 `ix_audit_entity` (`entity_type, entity_id`)。

### 4.19 qa_clarifications（待澄清状态）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 澄清 ID |
| request_id | VARCHAR(64) | NOT NULL, UNIQUE `uq_qa_clarifications_request` | 关联问答请求 |
| user_id | BIGINT | NOT NULL, INDEX | 提问用户 |
| thread_id | BIGINT | NULL, INDEX | 会话；可为空 |
| question | TEXT | NOT NULL | 原问题 |
| clarify_question | TEXT | NOT NULL | 澄清问题 |
| options_json | JSON | NULL | 快捷选项 |
| status | VARCHAR(20) | NOT NULL | pending / answered / skipped / expired |
| answer_text | TEXT | NULL | 用户补充内容 |
| expires_at | DATETIME | NOT NULL | 过期时间（建议 10 分钟） |
| answered_at | DATETIME | NULL | 回答/跳过时间 |
| created_at | DATETIME | NOT NULL | UTC 创建时间 |

唯一：`request_id` `uq_qa_clarifications_request`。
索引：`ix_qa_clarifications_user_status`、`ix_qa_clarifications_thread`。
说明：最终回答仍写 `qa_runs`；澄清状态可在服务重启后恢复；过期记录由定时任务清理。
**SQL 索引/唯一约束**：唯一约束 `uq_qa_clarifications_request` (`request_id`)；索引 `ix_qa_clarifications_user_status` (`user_id, status`)；索引 `ix_qa_clarifications_thread` (`thread_id`)。

## 逻辑关联一览

- `user_roles.user_id` → `users.id`
- `knowledge_base_members.knowledge_base_id` → `knowledge_bases.id`
- `knowledge_base_members.user_id` → `users.id`
- `documents.knowledge_base_id` → `knowledge_bases.id`
- `documents.owner_user_id` / `created_by_user_id` → `users.id`
- `document_sections.document_id` → `documents.id`
- `document_chunks.document_id` → `documents.id`
- `document_chunks.section_id` → `document_sections.id`
- `processing_jobs.document_id` → `documents.id`
- `qa_threads.user_id` → `users.id`
- `qa_messages.thread_id` → `qa_threads.id`
- `qa_clarifications.user_id` → `users.id`
- `qa_clarifications.thread_id` → `qa_threads.id`
- `qa_runs.user_id` → `users.id`
- `qa_runs.thread_id` → `qa_threads.id`
- `citation_snapshots.qa_run_id` → `qa_runs.id`
- `citation_snapshots.ticket_id` → `tickets.id`
- `citation_snapshots.document_id` → `documents.id`（可已删除）
- `tickets.creator_user_id` → `users.id`
- `tickets.knowledge_base_id` → `knowledge_bases.id`
- `tickets.qa_run_id` → `qa_runs.id`
- `ticket_messages.ticket_id` → `tickets.id`
- `ticket_messages.qa_run_id` → `qa_runs.id`
- `ticket_attachments.ticket_id` → `tickets.id`
- `ticket_attachments.ticket_message_id` → `ticket_messages.id`
- `ticket_attachments.uploader_user_id` → `users.id`
- `ticket_messages.sender_user_id` → `users.id`
- `notifications.user_id` → `users.id`
- `notifications.ticket_id` → `tickets.id`
- `feedbacks.user_id` → `users.id`
- `feedbacks.qa_run_id` → `qa_runs.id`
- `audit_logs.actor_user_id` → `users.id`；`entity_id` 按 `entity_type` 多态解释

## 状态值字典

| 字段 | 取值 |
|---|---|
| `users.status` | active, disabled |
| `knowledge_bases.status` | active, recycled, purged |
| `documents.status` | pending, parsing, success, failed |
| `document_chunks.active` | 0/1 |
| `processing_jobs.status` | queued, running, success, failed |
| `processing_jobs.step` | parse, ocr, chunk, embed, index |
| `qa_threads.pinned` | 0/1 |
| `qa_messages.message_role` | user, assistant, system |
| `qa_messages.message_type` | text, answer, weak, refusal, clarify, ticket |
| `qa_runs.outcome` | answer, weak, refusal, escalated |
| `qa_runs.hidden_reason` | user_delete, regenerated |
| `qa_clarifications.status` | pending, answered, skipped, expired |
| `tickets.status` | pending, replied, closed, cancelled |
| `tickets.source` | auto, manual |
| `ticket_messages.internal` | 0/1 |
| `notifications.event_type` | ticket_created, agent_replied, ticket_closed, ticket_cancelled |
| `feedbacks.rating` | up, down |
| `user_roles.role_code` | user, kb_admin, agent, global_admin |

## 设计约定

- 所有 `*_id` 逻辑关联字段均建立索引；唯一约束同时提供唯一索引。
- `documents` 删除时应用层清理 `document_sections`、`document_chunks`、`processing_jobs`、Qdrant 点与原始文件；`citation_snapshots` 保留用于追溯。
- `knowledge_bases` 软删除进入回收站（30 天），回收站状态不参与检索；永久删除后清理文档、切片、任务、文件与向量。
- 问答执行（`qa_runs`）不物理删除；用户隐藏写入 `hidden_at` / `hidden_reason`。
- `citation_snapshots` 固化回答当时的文档标题、版本、章节、页码、片段与状态；文档更新后历史引用仍可追溯。
- 完整建表 SQL 见 [`database/schema.sql`](../database/schema.sql)，设计说明见 [`requirements/05-database-design.md`](../requirements/05-database-design.md)。
