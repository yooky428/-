# 知航· 详细设计
## 概念数据模型、API 资源、文档流水线与前端迁移

| 项目 | 内容 |
|---|---|
| 文档版本 | v1.1（2026-12-02 评审后修订） |
| 日期 | 2026-12-02 |
| 设计阶段 | 第四阶段：详细设计（数据/API/流水线/迁移计划） |
| 输入依据 | PRD v2.0、01 功能模块设计 v1.2、02 用户流程与功能规格 v0.3、03 技术选型与架构 v1.2、原型 v2.0-preview |
| 状态 | 已评审；接口 schema 已在 06-api-design.md 冻结 |

---

## 1. 本阶段范围与原则

### 1.1 本阶段目标

把已确认的技术架构落到可实施的详细设计：

1. 建立概念数据模型、实体职责与状态流转；
2. 划分 API 资源与 SSE 流式事件；
3. 细化文档上传、解析、OCR、切片、向量化、失败重试与回收站；
4. 给出 Vue 前端从原型迁移的模块、路由和阶段计划；
5. 明确数据库迁移、部署、安全与可观测性约束。

### 1.2 明确不做

- 不输出最终建表 SQL / 字段长度 / 索引定义；
- 不输出完整 API 请求/响应 JSON Schema；
- 不编写 FastAPI/Vue/Celery 业务代码；
- 不实现真实模型调用；
- 不在本阶段冻结 RAG 阈值、chunk size、reranker 参数等算法配置。

### 1.3 已继承的关键约束

- 后端：Python 3.12 + FastAPI + SQLAlchemy 2 + Alembic。
- 前端：Vue 3 + TypeScript + Vite + Pinia + Vue Router。
- MySQL 8、Redis 7、Qdrant、Celery Worker、Nginx、Docker Compose。
- 本地 CPU：PaddleOCR + BGE-M3；服务器 8 核 / 16GB 以上。
- 外部 LLM：公司内部 OpenAI-compatible API 网关。
- PDF 精确 300 页校验；DOCX/Markdown 仅 50MB 限制。
- 第一阶段真实化最小鉴权 + KB/文档 + 流水线；问答、工单、历史、反馈仍先演示级。
- 正式产品名“知航”；“云枢智学”为项目代号。
- 部署环境：Linux + Docker Compose，8 核 / 16GB+，数据盘 ≥200GB。
- 内部 LLM 网关已具备；Base URL、模型名、鉴权与额度待部署配置。
- API 统一前缀 `/api/v1`。
- JWT：短时 access token + HttpOnly Secure refresh cookie。

---

## 2. 概念数据模型

> 本节是概念模型，不是最终 DDL。字段只表达业务含义；具体类型、索引、约束在数据库设计评审后确定。
>
> 依据 `数据库准则.wps`，实际表统一使用 `BIGINT AUTO_INCREMENT` 主键、`snake_case` 命名、**不建立物理外键**；ER 图中的关系是逻辑关系，由应用层维护。

### 2.1 核心实体

| 实体 | 业务职责 | 关键关系 |
|---|---|---|
| User | 登录账号、姓名、邮箱、密码摘要、状态 | 多角色；可创建会话、历史、工单、反馈 |
| UserRole | 用户拥有的全局角色：user / kb_admin / agent / global_admin | 多对多 |
| KnowledgeBase | 知识库、状态、删除/恢复信息、版本 epoch | 成员、文档、工单引用 |
| KBMember | 用户与知识库关系；`is_admin` 标识知识库管理员 | 用户 ↔ 知识库 |
| Document | 文档元数据（含来源）、文件存储引用、版本、解析状态、负责人 | 属于一个知识库；多个章节/切片/任务 |
| DocumentSection | 章节标题、页码、顺序 | 属于文档；包含切片 |
| DocumentChunk | 切片文本、哈希、Qdrant 点 ID、版本 | 属于章节/文档；用于检索和引用 |
| DocumentProcessingJob | 解析/索引任务、尝试次数、状态、错误 | 属于文档 |
| QAThread | 用户会话线程、标题、置顶、最近更新 | 属于用户；包含消息/运行记录 |
| QAMessage | 用户或助手的消息、消息类型、关联运行 | 属于会话 |
| QARun | 一次问答执行：request_id、分类、澄清、检索、证据判断、分支结果、耗时 |
| QAClarification | 待澄清状态：request_id、原问题、澄清问题、选项、状态、过期时间 | 属于用户/会话；最终回答才产生历史与引用 |
| CitationSnapshot | 回答时的引用快照：标题、KB、章节、片段、版本、最后更新时间、时间、文档状态 | 关联 QARun / Ticket |
| Ticket | 工单：问题、来源、状态、创建人、KB 名称快照、原因、时间 | 创建人、消息、引用、通知 |
| TicketMessage | 工单消息：用户/客服/系统、是否内部备注 | 属于工单；可关联附件与问答运行 |
| TicketAttachment | 工单附件元数据：文件名、大小、类型、存储键、上传人 | 属于工单/消息 |
| Notification | 站内通知：用户、工单、事件类型、已读时间 | 属于用户和工单 |
| Feedback | 对回答的评价：类型、原因、关联 QARun/引用 | 属于用户与 QARun |
| AuditLog | 账号/角色/知识库删除恢复等敏感操作审计 | 操作者、实体、时间 |
| UserPreference | 可选：后续真实持久化的用户偏好 | 第一阶段仍本地 |

### 2.2 概念 ER 图

```mermaid
erDiagram
  USER ||--o{ USER_ROLE : has
  USER ||--o{ KB_MEMBER : joins
  KNOWLEDGE_BASE ||--o{ KB_MEMBER : contains
  KNOWLEDGE_BASE ||--o{ DOCUMENT : owns
  DOCUMENT ||--o{ DOCUMENT_SECTION : has
  DOCUMENT_SECTION ||--o{ DOCUMENT_CHUNK : splits
  DOCUMENT ||--o{ PROCESSING_JOB : processes

  USER ||--o{ QA_THREAD : owns
  USER ||--o{ QA_CLARIFICATION : requests
  QA_THREAD ||--o{ QA_CLARIFICATION : holds
  QA_THREAD ||--o{ QA_MESSAGE : contains
  QA_THREAD ||--o{ QA_RUN : executes
  USER ||--o{ QA_RUN : asks
  QA_CLARIFICATION ||--o| QA_RUN : resolves_to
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

  USER {
    string id
    string name
    string email
    string password_hash
  }
  KNOWLEDGE_BASE {
    string id
    string name
    string status
    datetime purge_at
    int version_epoch
  }
  DOCUMENT {
    string id
    string kb_id
    string title
    string version
    string status
    string file_key
    string file_hash
    int page_count
  }
  QA_RUN {
    string id
    string request_id
    string outcome
    string workflow_json
    int latency_ms
  }
  TICKET {
    string id
    string status
    string source
    string creator_id
  }
  FEEDBACK {
    string id
    string rating
    string reason
  }
```

### 2.3 关键关系与约束

- 用户与角色是多对多；权限取并集。
- 知识库成员与知识库管理员使用同一 `KBMember` 关系，以 `is_admin` 区分；全局管理员不依赖 KB 成员关系。
- 文档必须有知识库；文档删除/替换不删除历史引用快照。
- 引用快照不对文档外键强依赖，以保证文档删除后仍可追溯。
- 工单可关联知识库/引用快照，但不依赖文档仍然存在。
- 待澄清状态写入 QAClarification；最终回答/拒答才写入 QARun 与历史。
- 反馈关联 QARun 和用户；同一用户对同一回答最多一条有效反馈（切换更新原记录）。
- 通知按用户生成，打开工单或全部已读更新已读时间。
- 审计日志不可被普通业务删除。

### 2.4 知识库状态

```text
active → recycled（删除，保留 30 天）→ purged（永久删除）
recycled → active（恢复）
```

- `recycled`：检索/问答/文档列表默认排除；成员关系保留但不可用于检索。
- `purged`：文档、切片、任务、文件访问入口清理；引用快照保留。
- 名称在 `recycled` 期间保留。

### 2.5 文档状态

```text
pending → parsing → success
              ↘ failed → (重试) → parsing
success → (替换/重新索引，处理任务进行中) → success（新版本原子切换）
```

- `failed` 保留错误原因；重试次数由任务记录。
- 文档删除为不可检索；引用快照保留。
- 替换/重新索引期间，旧版本章节、切片、向量继续可检索；`documents.status` 保持 `success`，`processing_jobs` 表示更新中。
- 新版本成功后在事务中切换文档元数据与切片；失败保留旧版本，`processing_jobs` 记录错误。

---

## 3. API 资源划分与 SSE 协议

> 本节只确定资源边界和通信方式，不冻结完整请求/响应 schema。

### 3.1 API 资源地图

统一前缀：`/api/v1`（已确认）。

| 资源 | 主要能力 | 权限 |
|---|---|---|
| `/auth` | 登录、刷新、退出、当前用户、修改密码 | 匿名/登录 |
| `/accounts` | 账号列表、创建、角色编辑、启用/禁用、重置密码 | 全局管理员 |
| `/knowledge-bases` | 列表、创建、详情、成员、删除、回收站、恢复 | 全局管理员/知识库管理员 |
| `/knowledge-bases/{id}/documents` | 文档列表、单文件上传（批量由前端并发调用） | 全局管理员/知识库管理员 |
| `/documents/{id}` | 详情、状态、替换、删除、重新索引、负责人转交 | 全局管理员/知识库管理员 |
| `/documents/{id}/sections` | 文档章节预览（只读） | 有权限用户/客服 |
| `/qa/threads` | 会话列表、创建、重命名、置顶、删除 | 登录用户 |
| `/qa/ask` | 发起问答（SSE 流式） | 登录用户 |
| `/qa/requests/{request_id}/stop` | 停止生成 | 登录用户 |
| `/qa/runs/{run_id}/regenerate` | 重新生成 | 登录用户 |
| `/qa/runs/{run_id}/feedback` | 提交/取消反馈 | 登录用户 |
| `/search` | 文档搜索、问答案入口 | 登录用户（按 KB 过滤） |
| `/tickets` | 列表、创建、详情、消息、取消、关闭、内部备注 | 按角色 |
| `/notifications` | 列表、全部已读、标记已读 | 当前用户 |
| `/qa/runs/{id}/feedback` | 提交、取消反馈 | 登录用户 |
| `/feedback` | 管理端反馈列表、详情、统计 | 客服/知识库管理员/全局管理员 |
| `/history` | 列表、详情、删除、清空、导出 | 当前用户；全局管理员全部只读 |
| `/home` | 首页聚合数据 | 登录用户 |
| `/preferences` | 后续服务端偏好；本阶段无 API，偏好存浏览器 | 登录用户 |
| `/health` | 健康检查 | 内部 |

### 3.2 SSE 问答协议

使用 `POST /api/v1/qa/ask`，通过 `fetch` 读取 `text/event-stream`（不使用浏览器 EventSource，便于带 Authorization 头和请求体）。

建议事件类型：

| 事件 | 含义 |
|---|---|
| `run_started` | 返回 request_id、会话 ID |
| `status` | 当前阶段：分类/澄清/检索/判断/生成 |
| `token` | 增量回答文本 |
| `citation` | 引用片段/来源快照（可多次） |
| `clarify` | 需要补充信息 |
| `ticket` | 自动建单/合并结果 |
| `final` | 最终回答类型、引用摘要、历史 ID |
| `error` | 可读错误、是否可重试 |
| `done` | 流结束 |

规则：

- 鉴权在任何 token 生成前完成；权限不足直接返回错误，不建立检索。
- 客户端断开/点击停止时，服务端停止后续模型调用并保存已生成内容。
- 回答完成后写入 QARun、历史、引用快照；是否缓存由服务端决定。
- Nginx 对问答路径关闭 buffering，保证流式可见。
- SSE 事件字段为概念级，具体 JSON 在 API 设计评审时冻结。

### 3.3 文件上传

- 使用 multipart/form-data；服务端流式接收，不将完整文件读入内存。
- 上传阶段校验：格式、50MB、PDF 页数（精确）、同知识库哈希重复。
- 上传成功返回文档 ID 和初始状态；解析通过 Worker 异步执行。
- 上传进度由前端读取上传事件/轮询任务状态，不把大文件 base64 放入 JSON。

### 3.4 错误约定

- 业务错误返回可读中文信息与稳定错误码。
- 权限不足、限流、模型超时、解析失败区分错误类型。
- `request_id` 在响应头和 SSE `run_started` 中返回，供日志追踪。

---

## 4. 文档处理流水线详细设计

### 4.1 流程

```mermaid
sequenceDiagram
  participant U as 管理员
  participant API as FastAPI
  participant FS as 文件存储
  participant DB as MySQL
  participant Q as Redis/Celery
  participant W as Worker
  participant V as Qdrant
  U->>API: 上传文件 + 目标知识库
  API->>API: 格式/50MB/PDF页数/哈希校验
  alt 校验失败
    API-->>U: 明确错误，不进入队列
  else 通过
    API->>FS: 保存文件
    API->>DB: 创建文档（pending）+ 任务记录
    API->>Q: 投递解析任务
    API-->>U: 返回文档ID与状态
    Q->>W: 执行任务
    W->>FS: 读取文件
    W->>W: 解析/OCR/清洗/章节切片
    W->>W: dense+sparse Embedding
    W->>V: 幂等 upsert 向量点
    W->>DB: 写章节/切片元数据，更新 success
    W->>Q: 失败重试（最多2次）
    W->>DB: failed + 错误原因
  end
  U->>API: 查询文档状态
  API-->>U: 状态/错误/版本
```

### 4.2 解析策略

| 格式 | 策略 |
|---|---|
| 文本型 PDF | PyMuPDF 提取文本、页码、目录；pdfplumber 提取表格文本 |
| 扫描版 PDF | 按页判断文本层；无文本层页调 PaddleOCR |
| DOCX | python-docx 提取段落/标题；仅 50MB 限制 |
| Markdown | 按标题层级解析章节；保留内容结构 |
| 图片/公式/老式 .doc | 第一版不支持（按 PRD） |

### 4.3 切片与索引

- 章节感知切片：保留文档 ID、文档版本、章节标题、页码、切片序号。
- 每个切片生成 dense 与 sparse 表示；Qdrant payload 至少包含 `kb_id`、`document_id`、`section_id`、`version`、`active` 等检索过滤所需信息。
- 文档替换：新版本先构建并索引，成功后原子切换，再清理旧版本切片/向量/文件；失败保留旧版本；历史引用快照不变。
- **版本切换与唯一约束**：`document_sections(document_id, order_index)` 与 `document_chunks(document_id, chunk_index)` 有唯一约束，旧/新版本不能同时写入这两张表。替换/重新索引时，新版本章节与切片在 Worker 临时区构建，暂不写入 MySQL；Qdrant 新点以 `active=false`/版本 payload 暂存。成功后在同一事务内删除旧章节/切片、写入新行并更新 `documents`，再激活新向量；失败则丢弃临时结果，旧版本完全保留。新文件先写入临时存储 key，成功切换 `documents.file_key` 后清理旧文件，失败删除临时文件。
- 文档删除/知识库回收：检索过滤 `active`/KB 状态；永久删除时清理向量与文件。
- Qdrant 点 ID 使用确定性规则（文档 + 版本 + 切片序号），保证任务重试幂等。

### 4.4 失败与重试

- 自动重试 2 次；每次记录尝试、错误摘要、耗时。
- 失败原因可见；可手动重试/重新索引。
- 单篇文档失败不影响其他文档；队列任务隔离。
- 如果 Worker 中断，定时扫描 `pending/parsing` 超时任务并重新入队（reconciliation job）。

### 4.5 缓存失效

- 知识库维护 `version_epoch`；文档上传成功、替换、删除、重新索引、回收站/恢复时递增。
- 答案缓存键：归一化问题 + 可访问 KB ID 集合 + KB epoch。
- 缓存不存储越权内容；权限变化时按权限集合自然失效/隔离。
- 知识库恢复/永久删除同样递增 epoch。

### 4.6 知识库回收站与索引

- 删除：KB 状态 `recycled`，`purge_at = now + 30d`；检索排除；文档/索引保留但不可用。
- 恢复：状态 `active`，重新参与检索；文档/索引恢复可用；缓存失效。
- 到期：状态 `purged`；清理文档、章节、切片、任务、文件和向量；引用快照保留。
- 名称在回收站期间唯一。

---

## 5. 前端 Vue 迁移计划

### 5.1 路由与模块

| 路由 | 页面模块 | 权限 |
|---|---|---|
| `/login` | auth | 匿名 |
| `/home` | home | 登录 |
| `/qa` | qa | 登录 |
| `/tickets` | tickets | 登录；全局管理员只读 |
| `/history` | history | 登录；全局管理员全部只读 |
| `/knowledge` | knowledge | 全局/知识库管理员 |
| `/knowledge/recycle` | knowledge | 全局/知识库管理员 |
| `/docs` | documents | 全局/知识库管理员 |
| `/docs/browse` | documents | 客服只读 |
| `/feedback` | feedback | 客服/知识库管理员/全局管理员 |
| `/accounts` | accounts | 全局管理员 |
| `/settings` | settings | 登录 |

### 5.2 前端结构

- `modules/*`：页面、业务组件、模块 API hooks；与 M01–M09 对应。
- `components/ui`：按钮、表格、弹窗、抽屉、空态、Toast、分页。
- `styles/`：原型设计 token、深色主题、响应式与减少动效。
- `stores/`：auth、notifications、qa/session、filters、theme；不要把全部服务端数据塞进全局 store。
- `api/`：HTTP client、SSE client、错误标准化、请求 ID。
- 权限：路由守卫 + 页面级 API 返回；前端隐藏操作只作为体验优化。

### 5.3 迁移顺序

1. 壳层/登录/路由守卫/设计 token；
2. 首页 + 知识库/文档（与真实后端优先对齐）；
3. 问答/会话（先接演示数据，后端就绪后切换）；
4. 工单/通知；
5. 历史/搜索/反馈；
6. 账号与角色、设置与深色模式；
7. 端到端测试与移动端回归。

### 5.4 原型处理

- 保留 `prototype/` 作为视觉/交互参考。
- 新前端不直接复制整个 `app.js`；按模块重写为 Vue 组件与 Pinia store。
- 迁移前先冻结原型，避免同时维护两套业务逻辑。

---

## 6. 安全、缓存与可观测性

### 6.1 鉴权与权限

- 所有业务 API 使用 JWT；未认证拒绝。
- access token 短时有效，仅存内存；refresh token 使用 HttpOnly Secure Cookie，前端不持久化 token。
- 角色 + 知识库成员关系在服务端计算；全局管理员可越库管理/检索。
- Qdrant 查询与 SQL 查询都必须带权限条件；citation 返回前二次校验。
- 账号创建仅全局管理员；知识库成员由全局管理员/知识库管理员维护。

### 6.2 上传与文件安全

- 白名单格式、MIME/扩展名双重校验、50MB/页数限制。
- 文件存储不在 Web 根目录直接暴露；通过鉴权 API 访问。
- 文件 key 不使用原始用户路径；防止路径穿越。
- 演示环境仅使用公开/自编/合成文档。

### 6.3 缓存与限流

- Redis 缓存答案/检索结果；权限集合 + KB epoch 作为隔离/失效依据。
- 模型接口按用户/全局限流；限流超限返回可读提示。
- 缓存故障降级为实时检索/回答，不返回越权数据。

### 6.4 日志与审计

- 请求 ID 贯穿 API、LLM 调用、Worker。
- 记录耗时、错误、模型调用元数据（不记录完整敏感提示词）。
- 账号/角色/知识库删除恢复等写审计日志。
- 第一版使用结构化 JSON 日志 + Docker；后续再接集中日志。

---

## 7. 数据库迁移与部署

### 7.1 迁移

- 使用 Alembic 管理 MySQL 迁移；禁止手工修改生产表。
- 初始版本包含核心业务表；后续变更以增量 migration 提交。
- 演示种子数据通过独立脚本初始化，不混入生产迁移。
- 删除/回收站/角色变更等破坏性操作需审计记录。

### 7.2 部署顺序（建议）

1. 启动 MySQL/Redis/Qdrant，执行健康检查；
2. 执行 Alembic 迁移；
3. 启动 API；
4. 启动 Worker；
5. 启动 Nginx/前端；
6. 执行种子脚本（演示环境）；
7. 健康检查与冒烟测试。

### 7.3 备份

- MySQL 定期逻辑备份；上传文件 Volume 备份；Qdrant 快照可选。
- Qdrant 索引可从 MySQL + 文件重建，但重建耗时；保留快照更稳。

---

## 8. 风险与待确认

### 8.1 风险

| 风险 | 缓解 |
|---|---|
| MySQL 与 Qdrant 不一致 | 状态机 + 幂等任务 + 定时核对/重建索引 |
| PDF/OCR 质量 | 固定验收样例；OCR 失败可重试；展示失败原因 |
| 本地 CPU 资源压力 | Worker 并发限制；BGE-M3 可选更小模型；监控任务队列 |
| SSE 被 Nginx 缓冲 | 关闭 proxy_buffering，设置合理超时 |
| 权限过滤遗漏 | 统一权限上下文 + 服务层二次校验 + 权限测试 |
| HttpOnly refresh cookie 的跨域/CSRF 配置 | 明确 SameSite、CORS 白名单与 CSRF 防护；SSE 使用同源代理 |
| 前端迁移周期 | 按模块迁移，保留原型参考与视觉回归 |

### 8.2 剩余实施参数

1. **内部 LLM 网关配置**：Base URL、模型名、鉴权、限流配额，部署时填写。
2. **服务器数据盘挂载/备份周期**：已确认 Linux + 200GB+，具体路径与备份策略待运维配置。
3. **API 具体资源命名**：前缀 `/api/v1` 已确认，资源命名在 API 设计评审中冻结。
4. **算法参数**：chunk size/overlap、检索阈值、相似问题判定、OCR 验收样例，用真实样例校准。

> 当前不再有待用户选择的技术架构方向问题。

---

## 9. 下一步

本文件评审通过后，进入：

1. 数据库表结构、索引与迁移脚本设计；
2. API 请求/响应 schema 与错误码；
3. 前端 Vue 工程脚手架与模块迁移；
4. 文档解析/OCR/Embedding 的服务拆分与性能基线；
5. 验收测试与真实样例集。

本文件不写业务代码。
