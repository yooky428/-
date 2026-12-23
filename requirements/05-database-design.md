# 云枢智学项目（产品名：知航）· 数据库设计

| 项目 | 内容 |
|---|---|
| 文档版本 | v0.4（2026-12-23 实现收尾同步） |
| 日期 | 2026-12-23 |
| 设计阶段 | 数据库设计 |
| 输入依据 | PRD v2.0、01 功能模块设计 v1.2、02 用户流程与功能规格 v0.3、03 技术架构 v1.2、04 详细设计 v1.1 |
| 规范依据 | `数据库准则.wps` |
| 建表脚本 | `database/schema.sql` |
| 状态 | 待评审；本文不定义 API 和业务代码 |

---

## 1. 规范遵循说明

已按《数据库准则》执行以下约束：

| 准则 | 本设计的执行方式 |
|---|---|
| 小写英文 + snake_case | 全部库、表、字段使用 snake_case |
| 表名单复数风格统一 | 全部使用复数形式，例如 `users`、`documents`、`qa_runs` |
| 主键统一使用自增主键 | 所有表使用 `BIGINT` 自增主键，字段名统一为 `id` |
| 主键唯一、非空、稳定 | 每张表只有 `id` 一个主键；不使用业务字段作为主键 |
| 禁止物理外键 | 所有表**不创建 FOREIGN KEY 约束**；通过应用层校验逻辑关联 |
| 关联字段命名 | 使用 `user_id`、`knowledge_base_id`、`document_id` 等关联实体名 + `_id` |
| 唯一业务值使用唯一约束 | 邮箱、知识库名、文件哈希、请求 ID、用户角色组合等使用 UNIQUE |
| 必填字段 NOT NULL | 核心标识、关联、状态、内容和时间字段均设置 NOT NULL；仅业务允许缺失时使用 NULL |
| 默认值有业务含义 | 应用层写入 `active`、`pending`、`queued` 等明确默认值；不用空字符串掩盖缺失状态 |
| 日期时间统一 | 全部按 UTC 存 `DATETIME`，展示层转换；脚本设置 `time_zone='+00:00'` |
| 状态字段有限取值 | 各状态值在本文第 6 节统一定义 |
| 不拼接独立业务值 | 需要结构化存储的 payload/workflow/审计变更使用 JSON，不做字符串拼接 |
| 服务端校验 + 数据库约束 | 数据库保留唯一、非空、长度约束；业务关系和删除级联由服务层保证 |

> 由于明确规定禁止物理外键，数据库不能依赖 FK 级联删除；删除策略必须由应用服务在同一事务中执行，详见第 5 节。应用层还需要定期执行孤儿数据检查。

---

## 2. 设计约定

### 2.1 命名

- 表名：`users`、`knowledge_bases`、`documents`、`tickets` 等，全部复数。
- 主键：`id`。
- 逻辑关联：`user_id`、`knowledge_base_id`、`document_id`、`section_id`、`thread_id`、`ticket_id`、`qa_run_id`。
- 时间：`created_at`、`updated_at`、`deleted_at`、`purge_at`、`started_at`、`finished_at`、`read_at`。
- 避免保留字：不使用 `role` 作为字段；全局角色使用 `role_code`，消息角色使用 `message_role`。

### 2.2 数据类型

- `BIGINT`：主键、关联 ID、文件大小。
- `VARCHAR(n)`：有上限且可索引的文本；长度按业务含义设置。
- `TEXT`：问答内容、文档切片、消息正文、错误信息等长文本。
- `MEDIUMTEXT`：仅用于 `document_sections.content`，容纳长章节（上限约 16MB）。
- `JSON`：结构化 payload、workflow、token 使用量、审计前后值；不把多个独立业务值拼成字符串。
- `DATETIME`：UTC 时间。
- `BOOL`：布尔状态。
- `INTEGER`：页码、切片序号、耗时、重试次数等。

### 2.3 应用层默认值

数据库字段保持 NOT NULL，默认值由服务层在写入时设置：

- `status`：`active` / `pending` / `queued` 等业务明确值。
- `created_at`、`updated_at`：服务层写入 UTC 当前时间。
- `joined_at`、`captured_at`、`read_at`：服务层写入。
- 默认值不得用于掩盖未计算或无效状态。

---

## 3. 核心实体与逻辑关系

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

> 图中关系是**逻辑关联**，不是数据库物理外键。服务层负责校验关联对象存在、权限和删除顺序。

---

## 4. 表结构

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

### 4.1.1 remember_tokens（记住登录令牌）

账号快速切换用的服务端令牌；与 `users` 逻辑关联，不建物理外键。前端只保存不透明令牌明文，数据库只保存摘要。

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

### 4.2 user_roles（用户全局角色）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | BIGINT | PK, AUTO_INCREMENT | 关系 ID |
| user_id | BIGINT | NOT NULL, INDEX | 用户 ID |
| role_code | VARCHAR(32) | NOT NULL | `user` / `kb_admin` / `agent` / `global_admin` |

唯一约束：`(user_id, role_code)` `uq_user_roles_user_role`。  
索引：`ix_user_roles_user_id`。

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

> 替换/重新索引时，旧版本章节与切片保留可检索；新版本必须先放入 Worker 临时区，成功后在同一事务内替换 `document_sections`/`document_chunks`，否则会与两表的 `(document_id, order_index)`、`(document_id, chunk_index)` 唯一约束冲突。失败时丢弃临时结果，旧版本不变。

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

> 第一阶段前端会话仍本地持久化；此表为后端化目标表，后续接入。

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
保留策略：默认保留 180 天，由定时清理任务删除更早记录；审计记录本身不可由业务层修改。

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

---

## 5. 关系、唯一约束与删除策略

### 5.1 逻辑关联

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

**所有关联均无物理外键**，由应用层在写入前检查目标存在，并在删除时按策略处理。

### 5.2 删除策略

| 对象 | 删除方式 | 依赖处理 |
|---|---|---|
| 用户 | 不物理删除；支持 `active/disabled` 状态 | 禁用仅阻止登录，不级联删除历史、工单、反馈；保留审计 |
| 知识库 | 软删除 `active → recycled` | 文档/索引保留但检索排除；30 天后 `purged`，应用删除文档/切片/任务/文件/向量及知识库行；引用快照保留，名称释放 |
| 文档 | 永久删除 | 应用按 `document_id` 删除 sections/chunks/jobs，删除 Qdrant 点与文件；citation snapshots 保留 |
| 文档章节 | 随文档删除 | 应用删除 chunks；历史快照保留 |
| 文档切片 | 随文档/替换删除 | 应用删除 Qdrant 点；citation snapshots 保留 |
| 处理任务 | 随文档删除/保留历史可选 | 失败任务可保留错误记录；文档删除时应用清理 |
| 会话 | 用户删除会话 | 应用删除 qa_messages；qa_runs.thread_id 置 NULL，历史保留 |
| 会话消息 | 随会话删除 | 应用删除；qa_runs 保留 |
| 问答执行 | 不物理删除 | 作为历史/审计记录保留；用户删除历史写 `hidden_at` + `hidden_reason=user_delete`；重新生成隐藏旧记录写 `hidden_reason=regenerated`；会话删除仅置空 thread_id |
| 提问历史 | 用户删除/清空 | 应用写入 `qa_runs.hidden_at` 与 `hidden_reason`；反馈、引用快照与运行日志保留；全局管理员不能删除他人记录 |
| 待澄清记录 | 过期/完成后清理 | 应用按 TTL 清理；最终结果写入 qa_runs |
| 工单 | 不物理删除 | 取消/关闭保留；消息与快照保留 |
| 工单消息 | 随工单删除（暂不提供） | 当前不删除工单，故不级联 |
| 工单附件 | 第一版不提供删除/下载 | 仅保存元数据，随工单保留；真实文件存储、删除与文件卷清理在后续版本定义 |
| 通知 | 可清理 | 保留事件；可按保留策略清理 |
| 反馈 | 用户取消评价时删除 | 不删除 qa_run；不级联删除历史 |
| 引用快照 | 不删除 | 文档/知识库/工单删除后仍保留，用于追溯 |
| 审计日志 | 不删除；保留 180 天 | 定时任务清理更早记录；业务层不可修改 |

> 没有物理外键后，删除操作必须在服务层事务中明确执行顺序，并运行孤儿数据检查。任何“数据库自动级联”都不存在。

### 5.3 唯一约束汇总

| 表/约束 | 字段 |
|---|---|
| `users.uq_users_email` | email |
| `users.uq_users_phone` | phone |
| `remember_tokens.uq_remember_tokens_hash` | token_hash |
| `user_roles.uq_user_roles_user_role` | user_id, role_code |
| `knowledge_bases.uq_knowledge_bases_name` | name |
| `knowledge_base_members.uq_kb_members_kb_user` | knowledge_base_id, user_id |
| `documents.uq_documents_kb_hash` | knowledge_base_id, file_hash |
| `document_sections.uq_sections_document_order` | document_id, order_index |
| `document_chunks.uq_chunks_document_index` | document_id, chunk_index |
| `document_chunks.uq_chunks_qdrant_point` | qdrant_point_id |
| `qa_runs.uq_qa_runs_request_id` | request_id |
| `qa_clarifications.uq_qa_clarifications_request` | request_id |
| `feedbacks.uq_feedbacks_user_run` | user_id, qa_run_id |

### 5.4 索引汇总

- 所有 `*_id` 逻辑关联字段均有索引（除证据快照的少量可空关联外，也建立索引）。
- 高频状态/时间查询字段有组合索引：文档 KB+状态、工单创建人+状态、工单 KB+状态、通知用户+已读、审计实体。
- 唯一约束同时提供唯一性索引。
- 详细索引定义见 `database/schema.sql`。

---

## 6. 状态值字典

| 字段 | 取值 |
|---|---|
| users.status | active, disabled |
| knowledge_bases.status | active, recycled, purged |
| documents.status | pending, parsing, success, failed |
| document_chunks.active | 0/1 |
| processing_jobs.status | queued, running, success, failed |
| processing_jobs.step | parse, ocr, chunk, embed, index |
| qa_threads.pinned | 0/1 |
| qa_messages.message_role | user, assistant, system |
| qa_messages.message_type | text, answer, weak, refusal, clarify, ticket |
| qa_runs.outcome | answer, weak, refusal, escalated |
| qa_runs.hidden_reason | user_delete, regenerated |
| qa_clarifications.status | pending, answered, skipped, expired |
| tickets.status | pending, replied, closed, cancelled |
| tickets.source | auto, manual |
| ticket_messages.internal | 0/1 |
| notifications.event_type | ticket_created, agent_replied, ticket_closed, ticket_cancelled |
| feedbacks.rating | up, down |
| user_roles.role_code | user, kb_admin, agent, global_admin |

---

## 7. 业务覆盖检查

| 业务需求 | 表/字段支撑 |
|---|---|
| 账号、全局角色、知识库成员 | users、user_roles、knowledge_base_members |
| 全局管理员全库管理/工单只读 | user_roles.role_code=global_admin；tickets 读取时由应用校验只读 |
| 知识库创建、成员、回收站 30 天 | knowledge_bases.status/deleted_at/purge_at；members |
| 文档上传、版本、负责人、页数、哈希 | documents 字段；唯一 KB+hash |
| 解析/OCR/切片/索引状态与重试 | documents.status、processing_jobs |
| 文档章节/切片/向量点 | document_sections、document_chunks |
| 问答、引用快照、历史、分支日志、待澄清 | qa_threads、qa_messages、qa_runs（含 answer_text/hidden_reason）、qa_clarifications、citation_snapshots |
| 工单、回复、内部备注、附件、通知 | tickets、ticket_messages、ticket_attachments、notifications |
| 用户反馈、取消/切换 | feedbacks 唯一用户+运行，取消删除记录 |
| 审计（删除/恢复/角色） | audit_logs |
| 全局管理员全部历史只读 | 应用按 role_code 判断；qa_runs 保留 |
| 文档删除后引用可追溯 | citation_snapshots 保留，无 FK 依赖 |

**结论**：覆盖 PRD v2.0 的核心业务；由于规范禁止物理外键，应用层完整性、删除顺序和孤儿数据检查是必须实现项。

---

## 8. 确认情况与风险

### 已确认决策

1. 用户账号第一版支持禁用；`users.status`、`disabled_at`、`disabled_by_user_id` 已落库。
2. 会话第一阶段仍本地持久化；`qa_threads`、`qa_messages` 表先预留。
3. 历史与分支日志使用 `qa_runs` 合并设计，并通过 `answer_text` 保证会话删除后历史可回看；用户删除历史采用 `hidden_at` 软删除，保留运行日志与反馈关联。
4. 新增 `ticket_attachments`；第一版只登记附件元数据，不保存文件字节，不提供下载/删除，真实文件存储后续接入。
5. 文档章节使用 `MEDIUMTEXT`，切片使用 `TEXT`。
6. 审计日志保留 180 天，每日 UTC 03:00 由定时任务清理更早记录，记录删除条数与失败原因。
7. 禁用账号后已有 access token 与 refresh 会话立即失效（Redis 会话/失效时间实现，不新增字段）；重新启用后旧 token 不可复用。
8. 用户已隐藏的历史，全局管理员在“全部用户”视图可见但只读，避免审计断链。
9. 文档增加 `source`；工单增加 `knowledge_base_name` 快照；用户增加 `token_version`；问答增加 `qa_clarifications` 表；工单消息增加 `qa_run_id`；问答运行增加 `hidden_reason`。

### 后续版本候选（不阻塞当前）

当前无阻塞性待确认事项。附件真实文件存储、文件卷清理、附件删除、文档“来源”字段属于后续版本候选，不影响当前建表脚本。

### 风险

| 风险 | 说明 | 缓解 |
|---|---|---|
| 无物理外键导致孤儿数据 | 关联仅靠应用 | 服务层事务 + 定时孤儿检查 + 集成测试 |
| 删除顺序错误 | KB/文档/向量/快照关系复杂 | 明确删除服务与顺序；快照不删 |
| 共享表历史/分支语义重叠 | qa_runs 同时用于历史与日志 | 在 API 层明确查询条件；必要时再拆表 |
| 文本容量 | 章节 MEDIUMTEXT、切片 TEXT | 监控长章节；切片异常时再评估 |

---

## 9. 建表脚本

- 路径：[database/schema.sql](database/schema.sql)
- MySQL 8.0，`utf8mb4` / `utf8mb4_0900_ai_ci`
- 全部表 `ENGINE=InnoDB`
- 全部主键 `BIGINT AUTO_INCREMENT`
- **无 FOREIGN KEY**
- 执行顺序：先创建数据库，再按脚本顺序建表；脚本无 FK，表顺序不影响。
- 后续 schema 变更使用 Alembic 增量迁移，不直接改生产库。

> 当前脚本是初始设计脚本；正式部署前需在 MySQL 8.0 测试库执行并核对所有索引、唯一约束与字符集。
