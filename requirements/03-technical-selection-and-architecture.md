# 云枢智学项目（产品名：知航）· 技术选型与整体架构设计

| 项目 | 内容 |
|---|---|
| 文档版本 | v1.2（2026-12-02 评审后修订） |
| 日期 | 2026-12-02 |
| 设计阶段 | 第三阶段：技术选型与整体架构 |
| 输入依据 | PRD v2.0、第一阶段《需求与功能模块梳理》v1.2、第二阶段《用户流程与功能规格》v0.3、原型 v2.0-preview |
| 状态 | 已审核通过；2026-12-02 按评审结果修正真实认证边界 |
| 项目名说明 | “云枢智学”为项目代号；正式产品与 UI 品牌保持“知航”（Q-ARCH-08 已确认） |

---

## 1. 设计目标与已知约束

### 1.1 设计目标

在满足现有 PRD 与功能模块设计的前提下，确定一套适合 1–10 人、少于 200 份文档、少于 100 次提问/日的单机演示级系统，同时保持后续扩展到真实 RAG、完整数据持久化的空间；第一阶段已包含最小真实账号/JWT、知识库/成员与文档处理。

### 1.2 必须遵循的既有约束

| 约束 | 来源 | 对架构的影响 |
|---|---|---|
| MySQL 数据库 | PRD FR-OPS-06 | 业务主数据使用 MySQL，不以 PostgreSQL 替代 |
| Redis 缓存 | PRD FR-OPS-02/06 | 答案缓存、限流、异步任务队列基础设施 |
| 向量库 | PRD FR-OPS-06 | 需要独立向量库或等价的向量检索组件 |
| Nginx + Docker Compose | PRD FR-OPS-06 | 单机部署，Nginx 作为统一入口 |
| JWT 鉴权 | PRD FR-OPS-01 | API 使用 JWT，不引入 SSO/OAuth 登录 |
| LangGraph | PRD FR-FLOW-01 | 问答编排优先使用 Python LangGraph |
| 文档处理真实化 | D-04 / PRD v2.0 | 解析、OCR、表格、切片、向量化和 300 页校验不能只做前端模拟 |
| 其余模块先演示级 | D-04 / PRD v2.0 | 架构需支持全部模块，但第一阶段实现按模块分期 |
| 外部模型 API 可用 | PRD NFR-06 | LLM 可调用外部 API；需要可配置的模型适配层 |
| 演示数据合规 | PRD NFR-06 | 仅使用公开文档、自编手册和合成工单 |
| 数据库准则 | `数据库准则.wps` | 自增 BIGINT 主键、禁止物理外键、snake_case、UTC、唯一约束 |

### 1.3 架构原则

1. **模块化单体优先**：1–10 人、单机部署，不拆微服务；按业务模块分层，保持可拆分边界。
2. **权限前置**：所有检索在查询条件中带知识库权限过滤，不能只在前端隐藏。
3. **MySQL 为事实源**：业务状态以 MySQL 为准；Qdrant 是可重建的派生索引；Redis 是可失效的缓存/队列。
4. **异步处理**：文档解析、OCR、切片、向量化必须异步执行，上传接口快速返回。
5. **分阶段真实化**：先用真实文档流水线打通，再逐步替换问答、工单、历史等演示层。
6. **厂商可替换**：LLM、OCR、Embedding、Reranker 都通过适配层隔离，不把业务代码绑定到单一供应商。
7. **可回退**：索引失败、模型超时、缓存故障都应可降级或重试，不阻断已就绪文档的问答。

---

## 2. 技术选型

### 2.1 推荐技术栈总览

> 2026-12-01 用户已确认采用全部推荐方案；仍需确认的细节集中列在第 8 节。

| 层次 | 推荐方案 | 状态 | 主要依据 |
|---|---|---|---|
| 前端 | Vue 3 + TypeScript + Vite + Pinia + Vue Router | 已确认（2026-12-01） | 现有原型有完整交互和自定义设计系统，Vue 组件化适合后续多模块维护 |
| 前端 UI | 保留原型自定义 CSS 设计系统；复杂表格/日期控件按需引入组件库 | 已确认保留设计系统 | 原型已有深色模式、焦点管理与响应式；避免重做视觉 |
| 后端语言 | Python 3.12 | 已确认 | RAG、LangGraph、OCR、文档解析生态最完整 |
| 后端框架 | FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic | 已确认 | 异步 API、SSE、类型校验、OpenAPI 生态；与 Python AI 工具链一致 |
| 关系数据库 | MySQL 8.0（InnoDB，utf8mb4） | 已约束 | PRD 明确要求；承载业务主数据与状态 |
| 缓存/队列 | Redis 7 | 已约束 | 缓存、限流、Celery 队列；单机部署简单 |
| 向量数据库 | Qdrant 1.x | 已确认 | 单机轻量、payload 过滤、支持 dense + sparse 混合检索 |
| 异步任务 | Celery 5 + Redis | 已确认 | 成熟的重试/状态/任务模型，适合文档解析与索引任务 |
| 文档解析 | PyMuPDF、pdfplumber、python-docx、Markdown 解析库 | 已确认（工具细节可替换） | PDF 页数/文本、表格、DOCX、MD 分别使用合适工具 |
| OCR | PaddleOCR | 已确认（本地 CPU，8C16GB+） | 中文扫描 PDF 识别效果好，可本地部署 |
| Embedding | BGE-M3（dense + sparse） | 已确认本地 CPU（服务器 8C16GB+） | 中文/多语种、统一 dense+sparse，适合混合检索 |
| Reranker | bge-reranker-v2-m3 | 第一版关闭，feature flag | PRD 将 reranker 定为可选；避免首版延迟 |
| Chat LLM | OpenAI-compatible 内部 API 网关 | 已确认（模型/地址待配置） | 公司内部网关统一出口，密钥不下发前端；保留适配层 |
| 流式传输 | HTTP SSE（或 fetch 流式响应） | 已确认 | 回答单向下行，SSE 比 WebSocket 简单；Nginx 需关闭缓冲 |
| 鉴权 | JWT + Argon2id | 已确认（刷新策略待定） | PRD 要求 JWT；密码不明文保存 |
| 文件存储 | 本地 Docker Volume + 存储抽象 | 已确认 | 200 份文档规模下成本最低；后续可替换 MinIO/S3 |
| 反向代理 | Nginx | 已约束 | 静态资源、API 代理、SSE、上传大小限制 |
| 部署 | Docker Compose 单机 | 已约束 | PRD 要求一键启动 |
| 日志 | 结构化 JSON 日志 + request_id | 推荐 | 满足 FR-OPS-05；后续可接集中日志 |
| 测试 | pytest + Vitest/Playwright | 推荐 | 后端/前端/端到端测试分层 |

### 2.2 前端选型分析

#### 推荐：Vue 3 + TypeScript + Vite

**依据**

- 现有原型是多页面/多角色/多弹层的 SPA；Vue 的组件化、响应式状态和路由能力更适合后续扩展。
- 项目包含知识库、文档、工单、反馈、历史、账号等模块，按模块拆目录后维护成本低于继续扩写单个 `app.js`。
- TypeScript 可以在前后端协作时约束模型、角色权限和状态。
- Vite 开发体验好，构建产物可由 Nginx 直接托管。
- Pinia 管理跨页面的登录态、通知、筛选和当前会话；Vue Router 管理页面与深链接。
- 保留原型中的设计 token、CSS 变量和交互规范，避免重做视觉。

**替代方案**

| 方案 | 优点 | 代价 | 结论 |
|---|---|---|---|
| 继续使用原生 HTML/CSS/JS | 无迁移成本，当前原型可继续迭代 | 单文件过大、组件复用差、状态与权限逻辑难维护 | 适合短期演示，不建议作为长期架构 |
| React + TypeScript | 生态大、组件库多 | 同样需要重写现有原型；团队偏好未知 | 可选，但当前无 React 既有资产 |
| Vue 3 + TypeScript | 组件化、中文资料多、迁移路径清晰 | 需要把原型 JS 重写为组件 | 推荐 |

**迁移策略（建议）**

1. 原型冻结为交互与视觉参考，不再继续堆叠业务逻辑。
2. 新前端按模块逐步迁移：登录/壳层 → 首页 → 文档/知识库 → 工单/反馈/历史 → 问答。
3. 先保持相同的视觉和路由，再接入真实 API；避免大爆炸式重写。

> 这是推荐方案，不是既定事实。若希望最大限度复用现有原型，也可保留原生前端，后端先行；但会承担后续迁移成本。

### 2.3 后端选型分析

#### 推荐：Python + FastAPI

**依据**

- 项目核心是文档解析、OCR、Embedding、混合检索、LangGraph 编排和 LLM 调用，Python 生态最直接。
- FastAPI 原生支持异步、Pydantic 校验和 OpenAPI；适合 SSE 流式回答。
- SQLAlchemy 2 + Alembic 可管理 MySQL 数据模型和迁移。
- 单机、1–10 人规模不需要 Spring Cloud 等重型基础设施。

**替代方案**

| 方案 | 优点 | 代价 | 结论 |
|---|---|---|---|
| Django + DRF | 成熟、Admin 方便 | 异步/流式/LangGraph 集成不如 FastAPI 自然；Admin 对本项目帮助有限 | 不推荐 |
| Spring Boot | 企业生态成熟、强类型 | LangGraph/RAG/OCR 需要跨语言服务；首版成本高 | 不推荐 |
| FastAPI | 与 AI/文档工具链一致、异步、轻量 | 需要团队熟悉 Python 类型和异步 | 推荐 |

**推荐组成**

- Web: FastAPI + Uvicorn。
- 数据访问: SQLAlchemy 2.0 + Alembic。
- 校验/序列化: Pydantic v2。
- 鉴权: JWT + Argon2id；不引入 SSO。
- 异步任务: Celery 5 + Redis。
- 流式: SSE / Fetch stream。

### 2.4 数据存储选型

#### MySQL 8.0

- 承载用户、角色、知识库成员、文档元数据、解析状态、工单、反馈、历史、通知等业务主数据。
- 字符集使用 `utf8mb4`；不使用 PostgreSQL 替代，避免违反既有约束。
- 第一版规模小，业务查询以主键、状态、知识库、时间为主；历史/反馈的文本关键词搜索可先用数据库能力，后续再评估全文索引。
- 迁移工具使用 Alembic；不在本阶段定义表结构。

#### Redis 7

- 答案/检索结果缓存：按“归一化问题 + 可访问知识库集合 + 知识库版本”组织。
- 模型接口限流：滑动窗口或令牌桶。
- Celery broker/result backend。
- 文档索引状态/任务进度可使用短 TTL 键。
- 缓存不可作为权限事实源；权限仍由业务数据计算。

#### Qdrant（推荐）

**选择理由**

- 单机 Docker 部署轻量，适合 200 份文档。
- 支持 payload 过滤，可按知识库 ID/状态过滤，直接满足权限前置。
- 支持 dense + sparse 向量，可实现稠密语义检索 + 关键词检索的混合召回。
- Python 客户端成熟，和 LangGraph/FastAPI 集成简单。

**替代方案**

| 方案 | 结论 |
|---|---|
| Milvus | 功能强但部署/资源开销更高，首版过重 |
| Weaviate | 功能完整但团队学习和运维成本更高 |
| pgvector | 需要额外 PostgreSQL，与 MySQL 约束冲突；不推荐 |
| Elasticsearch/OpenSearch | 适合大规模全文检索，但首版增加一套重型服务；暂不采用 |

### 2.5 文档处理与 RAG 选型

| 环节 | 推荐 | 说明 |
|---|---|---|
| PDF 文本/页数 | PyMuPDF | 快速读取页数、文本、元数据；300 页校验可在入队前完成 |
| PDF 表格 | pdfplumber | 表格按文本提取；复杂表格结构不做还原 |
| DOCX | python-docx | 提取段落与标题；按 Q-ARCH-07 只限制 50MB，PDF 才精确校验 300 页 |
| Markdown | markdown-it-py / 解析库 | 保留标题层级与章节结构 |
| 扫描 PDF OCR | PaddleOCR | 仅扫描页使用；独立图片不在第一版范围 |
| 切片 | 章节感知切片 | 保留文档/章节/页码元数据，供引用定位 |
| Embedding | BGE-M3 | dense + sparse；可通过本地模型或外部 API |
| 混合检索 | Qdrant dense + sparse | 对应 PRD 的向量 + 关键词混合检索 |
| Reranker | bge-reranker-v2-m3（可选） | 先以 feature flag 关闭或按需启用，避免首版延迟 |
| 编排 | LangGraph | 分类 → 澄清 → 改写 → 检索 → 证据判断 → 回答/拒答/转人工 |
| LLM | OpenAI-compatible 适配层 | 不写死供应商；配置 base URL、模型名、超时和重试 |

### 2.6 异步任务与流式回答

- **文档任务**使用 Celery Worker；上传接口只负责校验、落库、写文件、投递任务。
- 任务幂等键使用文档 ID + 版本/哈希；失败重试 2 次，保留错误信息。
- **回答流式**使用 SSE 或 Fetch 流式响应；不采用 WebSocket，首版只有服务端到客户端的单向 token/status 流。
- Nginx 对 SSE 关闭响应缓冲；后端检测客户端断开，停止后续模型调用。
- 停止生成、重新生成、引用侧栏、历史写入由同一个问答请求生命周期管理。

### 2.7 部署与运维

Docker Compose 服务建议：

```text
nginx          # 统一入口、静态资源、API/SSE 代理
frontend       # 构建产物（也可直接由 nginx 托管）
api            # FastAPI/Uvicorn
worker-doc     # Celery：解析、OCR、切片、向量化
mysql          # MySQL 8
redis          # 缓存 + broker
qdrant         # 向量库
```

可选服务：

- `model`：如果 Embedding/OCR 需要独立 GPU 或大内存进程，单独拆出模型服务；
- `minio`：文件量增长后再替换本地存储；
- `prometheus/grafana`：后续可观测性增强，不作为第一版必须项。

日志要求：

- 每个请求生成 `request_id`，API 与 Worker 日志都携带。
- 记录接口耗时、模型调用耗时、token 使用量、错误、文档任务 ID。
- 第一版可使用 Docker 日志 + 结构化 JSON；不引入 ELK。

---

## 3. 整体架构设计

### 3.1 架构风格：模块化单体 + 独立 Worker

不采用微服务，原因：

- 1–10 人、单机部署，微服务的网络、部署、追踪成本高于收益。
- 文档处理需要 CPU/内存隔离，用独立 Worker 进程即可，不需要拆成多个服务。
- 模块边界通过目录和领域服务保持，未来可按模块拆分。

### 3.2 分层架构

```mermaid
flowchart TB
  subgraph P[表现层]
    SPA[Vue SPA / 静态资源]
    NG[Nginx 入口]
  end
  subgraph A[应用层]
    API[FastAPI REST + SSE]
    AUTH[鉴权与权限依赖]
    VAL[Pydantic 校验 / 限流]
  end
  subgraph D[领域模块层]
    M01[M01 身份与权限]
    M02[M02 首页聚合]
    M03[M03 知识库与文档]
    M04[M04 文档处理流水线]
    M05[M05 问答与会话]
    M06[M06 工单与通知]
    M07[M07 反馈洞察]
    M08[M08 历史与搜索]
    M09[M09 个性化设置]
    M10[M10 演示与运行支撑]
  end
  subgraph I[基础设施层]
    DB[(MySQL)]
    RD[(Redis)]
    QD[(Qdrant)]
    FS[(文件存储 Volume)]
    LLM[外部 LLM API]
  end
  subgraph W[异步处理]
    WK[Celery Worker]
    PARSE[解析 / OCR / 切片]
    EMB[Embedding / 索引]
  end
  SPA --> NG --> API
  API --> AUTH
  API --> VAL
  API --> D
  D --> DB
  D --> RD
  D --> QD
  D --> FS
  D --> LLM
  WK --> RD
  WK --> DB
  WK --> QD
  WK --> FS
  WK --> PARSE
  WK --> EMB
```

### 3.3 部署拓扑

```mermaid
flowchart LR
  B[Browser] --> N[Nginx]
  N --> ST[前端静态资源]
  N --> API[FastAPI]
  API --> M[(MySQL 8)]
  API --> R[(Redis 7)]
  API --> Q[(Qdrant)]
  API --> F[(Uploads Volume)]
  API --> L[外部 LLM API]
  R --> W[Celery Worker]
  W --> M
  W --> Q
  W --> F
  W --> O[PaddleOCR]
  W --> E[Embedding model]
```

### 3.4 文档处理流程

```mermaid
sequenceDiagram
  participant U as 知识库管理员
  participant API as FastAPI
  participant FS as 文件存储
  participant DB as MySQL
  participant Q as Redis/Celery
  participant W as Worker
  participant V as Qdrant
  U->>API: 上传文件 + 目标知识库
  API->>API: 校验格式/大小/页数/同库哈希
  API->>FS: 保存原件
  API->>DB: 创建文档记录（等待解析）
  API->>Q: 投递解析任务
  API-->>U: 立即返回上传成功
  Q->>W: 执行解析/OCR/切片
  W->>W: 生成章节与切片
  W->>W: Embedding + sparse 向量
  W->>V: upsert 切片向量
  W->>DB: 更新状态/失败原因
  W->>Q: 失败重试（最多 2 次）
  U->>API: 查询文档状态
  API-->>U: 返回状态与错误
```

### 3.5 问答流程

```mermaid
sequenceDiagram
  participant U as 用户
  participant API as FastAPI
  participant G as LangGraph
  participant R as Redis
  participant Q as Qdrant
  participant L as LLM
  participant DB as MySQL
  U->>API: 提问（SSE）
  API->>API: JWT + 角色/知识库权限
  API->>R: 查权限感知缓存
  alt 缓存命中
    R-->>API: 回答 + 引用
  else 未命中
    API->>G: 分类/澄清/改写
    G->>Q: dense+sparse 检索（KB 过滤）
    Q-->>G: 候选片段
    G->>G: 证据判断/可选 rerank
    alt 证据充分
      G->>L: 基于证据生成
      L-->>G: 流式 token
      G->>DB: 记录历史/引用快照
      G->>R: 写缓存
    else 弱/无证据
      G->>DB: 记录拒答/工单上下文
    end
  end
  G-->>API: token/status/citations/done
  API-->>U: SSE 流
```

### 3.6 权限与缓存的一致性

- 请求进入 API 后先计算当前用户的全局角色与可访问知识库集合。
- Qdrant 查询必须带知识库 ID 过滤；全局管理员使用全部知识库集合。
- 服务端对返回的 citation 再次校验来源知识库权限；不能只依赖前端过滤。
- 缓存键包含权限集合与知识库版本；文档新增/替换/删除/回收站/永久删除时失效对应知识库缓存。
- Redis 故障时降级为直接检索/回答，不返回越权内容。

### 3.7 第一阶段实现边界（已确认）

| 模块 | 目标架构 | 第一阶段已确认 | 说明 |
|---|---|---|---|
| M01 身份权限 | 真实 JWT/账号/KB 成员 | **最小真实切片（已确认）** | 文档 API 必须被鉴权；完整账号体验逐步补齐 |
| M02 首页 | 聚合 API | 复用 UI，部分数据真实 | 文档健康可读真实数据 |
| M03 知识库/文档 | 真实后端 | **真实** | 文档元数据、上传、回收站 |
| M04 处理流水线 | 真实 Worker | **真实** | 解析、OCR、切片、向量化 |
| M05 问答/会话 | 真实 RAG + 会话 | 先演示级 | 真实 RAG 在后续阶段接入；不把演示结果当作生产回答 |
| M06 工单/通知 | 真实后端 | 先演示级 | 后续替换本地数据 |
| M07 反馈 | 真实后端 | 先演示级 | 后续替换本地数据 |
| M08 历史/搜索 | 真实后端 | 先演示级 | 后续替换本地数据 |
| M09 设置 | 前端偏好 | 本地持久化 | 用户级服务端偏好后续再做 |
| M10 演示支撑 | 种子脚本/演示层 | 保留 | 演示数据不入生产 |

> 已确认采用“最小真实链路”：真实 JWT + 账号/角色 + 知识库/成员 + 文档 + 流水线；问答、工单、历史、反馈仍先演示级。

---

## 4. 模块架构设计

### 4.1 模块与技术映射

| 模块 | 前端模块 | 后端领域模块 | 主要数据/基础设施 | 依赖 |
|---|---|---|---|---|
| M01 身份权限 | `modules/auth`, `modules/accounts` | `auth`, `accounts` | MySQL、Redis、JWT | 无 |
| M02 首页 | `modules/home` | `home`（聚合查询） | MySQL 读模型 | M01/M03/M04/M05/M06/M07/M08 |
| M03 知识库/文档 | `modules/knowledge`, `modules/documents` | `knowledge`, `documents` | MySQL、文件存储、Qdrant | M01 |
| M04 文档流水线 | 文档状态/队列组件 | `pipeline` + Worker | MySQL、Redis/Celery、Qdrant、OCR/Embedding | M03 |
| M05 问答/会话 | `modules/qa` | `qa`, `rag`, `workflow` | MySQL、Redis、Qdrant、LLM | M01/M03/M04 |
| M06 工单/通知 | `modules/tickets`, `modules/notifications` | `tickets`, `notifications` | MySQL、Redis | M01/M05 |
| M07 反馈 | `modules/feedback` | `feedback` | MySQL | M05 |
| M08 历史/搜索 | `modules/history`, `modules/search` | `history`, `search` | MySQL、Qdrant | M05/M03 |
| M09 个性化设置 | `modules/settings` | `preferences`（后续） | 浏览器本地；后续 MySQL | M01 |
| M10 演示支撑 | 演示壳层/指南 | scripts/seed | MySQL、文件存储 | 全部 |

### 4.2 模块依赖关系

```mermaid
flowchart LR
  M01[M01 身份权限] --> M02[M02 首页]
  M01 --> M03[M03 知识库/文档]
  M01 --> M05[M05 问答/会话]
  M01 --> M06[M06 工单/通知]
  M03 --> M04[M04 文档流水线]
  M04 --> M05
  M05 --> M06
  M05 --> M07[M07 反馈]
  M05 --> M08[M08 历史/搜索]
  M03 --> M08
  M06 --> M08
  M09[M09 设置] -.偏好.-> M02
  M09 -.偏好.-> M05
  M10[M10 演示支撑] -.种子/重置.-> M01
  M10 -.种子/重置.-> M03
  M10 -.种子/重置.-> M06
  M10 -.种子/重置.-> M08
```

### 4.3 模块内部职责建议

- **API 层**只做鉴权、校验、路由和响应转换，不承载复杂业务规则。
- **领域服务层**承载权限、文档状态、问答分支、工单状态等规则。
- **仓储层**隔离 MySQL/Qdrant/文件存储的具体访问；便于测试和替换。
- **RAG 层**只负责检索、证据、编排与模型调用，不直接处理工单页面逻辑。
- **Worker**复用领域服务和仓储，不复制业务规则。
- **前端模块**只负责展示与交互状态；权限判断以 API 返回为准，前端隐藏只是体验优化。

---

## 5. 项目目录设计

### 5.1 推荐仓库结构

```text
project1/
├── README.md
├── requirements/
│   ├── enterprise-kb-ticket-assistant-prd.md
│   ├── 01-requirements-module-design.md
│   ├── 02-user-flows-functional-spec.md
│   └── 03-technical-selection-and-architecture.md
├── frontend/                         # 生产前端（推荐 Vue 3）
│   ├── src/
│   │   ├── app/                      # 启动、路由、全局 provider
│   │   ├── modules/                  # 按业务模块组织
│   │   │   ├── auth/
│   │   │   ├── home/
│   │   │   ├── qa/
│   │   │   ├── documents/
│   │   │   ├── knowledge/
│   │   │   ├── tickets/
│   │   │   ├── feedback/
│   │   │   ├── history/
│   │   │   ├── accounts/
│   │   │   └── settings/
│   │   ├── components/               # 通用 UI/布局组件
│   │   ├── api/                      # API client、SSE client、类型
│   │   ├── stores/                   # Pinia 跨模块状态
│   │   ├── router/
│   │   ├── styles/                   # 设计 token/深色主题/响应式
│   │   ├── types/
│   │   └── utils/
│   ├── tests/                        # 组件、页面、E2E
│   ├── index.html
│   ├── vite.config.ts
│   └── package.json
├── backend/                          # FastAPI + Worker
│   ├── app/
│   │   ├── main.py
│   │   ├── core/                     # 配置、安全、日志、依赖
│   │   ├── api/                      # REST/SSE 路由与依赖
│   │   ├── modules/                  # 领域模块（按业务分包）
│   │   │   ├── auth/
│   │   │   ├── accounts/
│   │   │   ├── knowledge/
│   │   │   ├── documents/
│   │   │   ├── pipeline/
│   │   │   ├── qa/
│   │   │   ├── search/
│   │   │   ├── tickets/
│   │   │   ├── notifications/
│   │   │   ├── feedback/
│   │   │   └── history/
│   │   ├── rag/                      # 检索、Embedding、LangGraph、Prompt
│   │   ├── workers/                  # Celery app 与任务
│   │   ├── db/                       # 连接、迁移入口
│   │   ├── models/                   # SQLAlchemy 模型
│   │   └── schemas/                  # Pydantic schema
│   ├── alembic/                      # 数据库迁移
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
├── deploy/
│   ├── docker-compose.yml
│   ├── nginx/
│   │   └── nginx.conf
│   ├── env.example
│   └── scripts/                      # 初始化、种子数据
├── prototype/                        # 现有交互原型（冻结为参考）
│   ├── index.html
│   ├── app.js
│   ├── styles.css
│   ├── data.js
│   └── README.md
└── docs/                             # 可选的架构图/接口说明（后续）
```

### 5.2 目录职责说明

| 目录 | 职责 |
|---|---|
| `frontend/src/modules` | 每个业务模块的页面、组件、状态与 API 调用；与第一阶段 M01–M09 对应 |
| `frontend/src/components` | 跨模块复用的布局、弹窗、空态、表格、Toast、主题控件 |
| `frontend/src/styles` | 原型设计 token、深色主题、响应式与可访问性样式 |
| `backend/app/api` | HTTP/SSE 接入层，只做鉴权、校验、路由 |
| `backend/app/modules` | 领域服务/仓储/规则；按业务模块分包 |
| `backend/app/rag` | LangGraph、Embedding、检索、证据判断、Prompt |
| `backend/app/workers` | Celery 任务、文档解析/OCR/索引、重试 |
| `backend/alembic` | 数据库迁移，不手写生产表变更 |
| `deploy` | Compose、Nginx、环境变量模板、初始化脚本 |
| `prototype` | 现有页面原型和视觉参考，不直接作为生产前端 |
| `requirements` | PRD、功能规格、架构文档 |

### 5.3 原型与生产前端的关系

- 现有 `prototype/` 是**交互基线**，不是生产代码。
- 若确认使用 Vue，新建 `frontend/`，按原型逐渐迁移，不直接改原型承担后端接入。
- 若决定继续使用原生前端，可把 `prototype/` 升级为 `frontend/`，但需要模块化拆分，避免 `app.js` 继续膨胀。

---

## 6. 关键设计决策

| 编号 | 决策 | 依据 | 状态 |
|---|---|---|---|
| D-ARCH-01 | 模块化单体 + 独立 Worker，不拆微服务 | 1–10 人、单机部署、低运维成本 | 已确认 |
| D-ARCH-02 | MySQL 为业务事实源，Qdrant 为可重建索引 | PRD 约束、文档索引生命周期 | 已确认 |
| D-ARCH-03 | 权限过滤下沉到检索查询 | PRD 权限不越界；不能只靠前端 | 确定 |
| D-ARCH-04 | 文档解析/OCR/索引异步处理，失败重试 2 次 | PRD FR-PIPE；上传不阻塞 | 确定 |
| D-ARCH-05 | SSE/Fetch 流式回答，不使用 WebSocket | 单向下行；首版简单 | 已确认 |
| D-ARCH-06 | Redis 缓存按问题 + 权限集合 + 知识库版本失效 | PRD FR-RAG-07 | 确定 |
| D-ARCH-07 | LLM 通过 OpenAI-compatible 适配层接入 | 避免供应商锁定；外部 API 约束 | 已确认 |
| D-ARCH-08 | 文件存储先用本地 Volume + 存储抽象 | 200 份文档、单机；后续可换对象存储 | 已确认 |
| D-ARCH-09 | 前端采用 Vue 3 + TypeScript + Vite | 组件化、维护性；原型需迁移 | 已确认 |
| D-ARCH-10 | 第一阶段真实化最小鉴权 + KB/文档 + 流水线，问答/工单/历史仍先演示 | D-04 与安全现实约束 | 已确认 |
| D-ARCH-11 | 不引入 Elasticsearch、MinIO、Prometheus 作为第一版必需项 | 规模小，减少运维面 | 已确认 |

---

## 7. 主要风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| OCR/表格质量不稳定 | 真实文档索引质量差 | PaddleOCR + pdfplumber；准备固定验收样例；失败可重试 |
| CPU/内存不足 | Embedding/OCR 慢或 OOM | 确认服务器规格；BGE-M3 可换小模型或外部 Embedding API |
| LLM API 超时/限流 | 回答失败 | 超时、有限重试、Redis 限流、可理解错误提示、缓存 |
| 向量库与 MySQL 不一致 | 文档状态成功但检索不到/旧向量残留 | 文档状态机 + 幂等任务 + 重建索引命令 |
| 权限过滤遗漏 | 跨知识库泄露 | 查询层强制 KB 过滤 + 服务端 citation 二次校验 + 测试 |
| 缓存旧答案 | 文档更新后返回旧引用 | 知识库版本 epoch；文档变更立即失效 |
| 前端重写成本 | 原型到生产前端周期变长 | 按模块迁移；保留设计 token；先冻结原型 |
| DOCX/MD 页数语义 | 300 页限制无法一致执行 | 确认计量口径；PDF 精确，其它格式按转换/大小策略 |
| Prompt 注入 | 文档内容诱导模型越权/编造 | 证据约束、系统提示、引用校验、拒绝工具调用 |
| 单机故障 | 服务不可用 | Compose 重启策略、数据卷备份、健康检查；不做高可用 |

---

## 8. 已确认选型与剩余待确认事项

### 8.1 已确认（2026-12-01，全部按推荐）

| 编号 | 决策 | 备注 |
|---|---|---|
| Q-ARCH-01 | 前端采用 Vue 3 + TypeScript + Vite + Pinia + Vue Router | 原型冻结为参考，按模块迁移；保留现有设计系统 |
| Q-ARCH-02 | 第一阶段采用“最小真实链路”：JWT/账号/角色 + 知识库/成员 + 文档 + 流水线 | 问答、工单、历史、反馈仍先演示级 |
| Q-ARCH-03 | Embedding/OCR 采用本地 CPU（PaddleOCR + BGE-M3） | 已确认服务器 8 核 / 16GB 及以上 |
| Q-ARCH-04 | 向量数据库采用 Qdrant | dense+sparse、payload 权限过滤 |
| Q-ARCH-05 | 异步任务采用 Celery 5 + Redis | 独立 Worker 容器 |
| Q-ARCH-06 | 文件存储采用本地 Docker Volume + 存储抽象 | 后续可替换 MinIO/S3 |
| Q-ARCH-09 | Reranker 第一版关闭，保留 feature flag | 先用 dense+sparse；后续按样例评估 |
| Q-ARCH-07 | PDF 精确校验 300 页；DOCX/Markdown 仅限制 50MB | 不引入 LibreOffice 依赖 |
| Q-ARCH-08 | “云枢智学”为项目代号；正式产品与 UI 品牌保持“知航” | 不修改现有 UI 品牌 |
| Q-ARCH-11 | 部署服务器按 8 核 / 16GB 及以上规划 | 本地 CPU OCR/Embedding 资源前提 |
| Q-ARCH-12 | 外部 LLM 通过公司内部 OpenAI-compatible API 网关接入 | 网关已具备；Base URL、模型名、密钥待部署配置 |
| Q-ARCH-10 | JWT 刷新采用短时 access token + HttpOnly Secure refresh cookie | access 不落前端持久存储；刷新接口在 API 设计阶段细化 |
| Q-ARCH-11A | 部署环境为 Linux + Docker Compose，数据盘 ≥200GB | 与 8 核 / 16GB+ 服务器配套 |

### 8.2 剩余实施参数（不阻塞整体架构）

以下不是方案选择，而是部署/算法阶段需要填写或校准的参数：

1. 内部 LLM 网关的 Base URL、模型名、鉴权方式、限流/超时配额。
2. 服务器数据盘挂载路径、备份周期与保留策略。
3. chunk size/overlap、检索阈值、相似问题判定阈值、OCR 验收样例。
4. API 具体资源命名以 `/api/v1` 为前缀，最终以 API 评审文档为准。

> 当前不再有待用户选择的技术架构方向问题。

---

## 9. 下一步

本文件已审核通过；详细设计见：

- `requirements/04-detailed-design.md`

后续根据详细设计评审结果进入数据库表结构、API schema、Vue 工程脚手架与文档流水线实现。本阶段不写业务代码、不定义最终表结构或完整接口。
