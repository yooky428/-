# 知航 · 企业知识库工单助手

[![CI](https://img.shields.io/badge/CI-GitHub%20Actions%20ready-2088FF?logo=githubactions&logoColor=white)](.github/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3.5-4FC08D?logo=vuedotjs&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.0-4479A1?logo=mysql&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-1.12-DC244C)
![Docker](https://img.shields.io/badge/Docker%20Compose-ready-2496ED?logo=docker&logoColor=white)

> 面向企业内部的知识库问答与工单协同系统：把散落在 PDF / DOCX / Markdown 中的制度与手册，变成**有引用、可追溯、可转人工**的问答与工单闭环。

项目采用 **Python 3.12 + FastAPI + SQLAlchemy 2 + MySQL 8 + Redis 7 + Qdrant 1.12 + Celery 5 + Vue 3 + TypeScript + Nginx + Docker Compose**，包含完整的需求/设计文档、真实混合检索 RAG 链路、前端页面、CI 与演示数据。

![首页工作台（Dashboard）](docs/assets/dashboard-home-full.png)

## 目录

- [亮点](#亮点)
- [系统架构](#系统架构)
- [核心功能](#核心功能)
- [RAG 链路](#rag-链路)
- [技术栈](#技术栈)
- [仓库结构](#仓库结构)
- [快速开始](#快速开始)
- [演示身份](#演示身份)
- [数据字典](#数据字典)
- [界面截图](#界面截图)
- [示例日报](#示例日报)
- [测试与 CI](#测试与-ci)
- [文档导航](#文档导航)
- [说明与外部依赖](#说明与外部依赖)

## 亮点

- **真实混合检索 RAG**：Qdrant `dense + sparse` 双路召回、RRF 融合、词项/可选 cross-encoder 重排、MySQL 二次权限校验、置信度阈值与拒答。
- **可追溯引用**：`citation_snapshots` 固化回答当时的文档版本、章节、页码与片段；文档更新后旧回答仍可追溯。
- **知识库级权限隔离**：RBAC（普通用户 / 知识库管理员 / 客服 / 全局管理员）+ 知识库成员关系；检索过滤与 MySQL 二次校验双保险。
- **完整业务闭环**：提问 → 有据回答/拒答 → 自动建单/合并 → 客服回复/关单 → 通知 → 反馈洞察。
- **文档异步流水线**：Celery 解析 MD/DOCX/PDF，章节感知切片，写入 Qdrant；替换/重建失败回滚保留旧版本，成功后清理旧向量与旧文件。
- **流式体验**：SSE 逐 token 输出、停止生成、重新生成、追问上下文、引用侧栏与全局搜索（`Ctrl/Cmd + K`）。
- **工程化**：统一响应/错误/分页、Request-ID、structlog、Alembic、Docker Compose、Nginx、GitHub Actions CI、单元 + 集成测试。

## 系统架构

![系统架构图](docs/assets/architecture.svg)

- **访问层**：Vue 3 SPA 通过 Nginx 托管，`/api` 反向代理到 FastAPI，SSE 关闭缓冲并支持后端容器重建后的动态 upstream 解析。
- **应用层**：12 个 FastAPI 业务模块（认证、账号、知识库、文档、问答、搜索、工单、通知、历史、反馈、首页等），统一 JWT 鉴权与权限依赖。
- **RAG 层**：切片/Embedding 适配 → Qdrant 双路召回 → RRF 融合与重排 → MySQL 权限二次校验 → LLM 流式生成或抽取式回退。
- **异步层**：Celery Worker 消费 `documents` 队列，执行解析、切片、向量化与索引写入，失败回滚并保留旧版本。
- **数据层**：MySQL 8 为事实源（20 张表、无物理外键）；Redis 承载会话/验证码/限流/消息队列；Qdrant 为可重建派生索引；本地 Volume 保存原始文件。

更详细的检索与生成说明见 [`docs/rag-architecture.md`](docs/rag-architecture.md)。

## 核心功能

| 模块 | 能力 |
|---|---|
| 认证与账号 | 邮箱/手机号 + 密码 + 图形验证码登录、JWT + refresh Cookie、记住登录、头像、修改密码、账号禁用与 `token_version` 全端失效、登录限流 |
| 知识库与成员 | 知识库创建/编辑、成员与管理员管理、删除进回收站（30 天）、恢复；知识库级权限隔离 |
| 文档管理 | 拖拽/多选上传、MD/DOCX/PDF 解析、状态轮询、失败重试、替换、重新索引、删除、负责人/来源/版本、下载 |
| 文档流水线 | 章节解析、章节感知切片、Embedding、Qdrant 写入、幂等 point ID、失败回滚保留旧版本、删除清理向量 |
| 智能问答 | SSE 流式回答、停止生成、重新生成、多会话管理、追问上下文、引用快照、相关问推荐、查询文档片段 |
| 文档搜索 | 按标题/章节/正文关键词搜索，严格按知识库权限过滤 |
| 工单协同 | 拒答自动建单、24 小时内相似问题合并、客服回复/关闭、用户取消、内部备注、时间线、通知中心 |
| 历史与反馈 | 按时间/关键词筛选历史问答、查看引用与反馈、点赞/点踩/撤销、反馈洞察 |
| 首页工作台 | 待处理/已回复工单、文档就绪率、回答好评率、最近问答、工单动态、知识库范围、快捷提问 |
| 前端体验 | 响应式布局、深色模式、全局搜索、空状态/加载状态、焦点陷阱与键盘可操作性 |

## RAG 链路

```text
文档上传 → Celery 解析章节 → 章节感知切片（600 字 / 80 重叠）
        → Embedding 适配（BGE-M3 dense+sparse 或离线确定性 Hash）
        → Qdrant 写入（kb_id / document_id / section_id / active / embedding_provider）
用户提问 → Embedding → Qdrant dense + sparse 双路召回（知识库过滤）
        → RRF 融合 → 词项重排（可选 bge-reranker）→ MySQL 二次权限校验
        → 置信度判断 → LLM 流式生成（OpenAI-compatible）或引用抽取式回答
        → 拒答/转人工（无证据）→ 落库 QARun + CitationSnapshot
```

- **降级策略**：未配置本地 BGE-M3 权重时自动使用确定性哈希向量；未配置 `LLM_BASE_URL / LLM_MODEL` 时使用引用片段抽取式回答；Qdrant 不可用时回退 MySQL 关键词检索。
- **幂等与一致性**：point ID 由 `document_id + version + chunk_index + content_hash` 确定性生成；替换/重建在事务内切换章节与切片，失败清理新向量并保留旧版本。
- **可观测**：`QARun.answer_payload_json` 记录引擎、置信度与召回来源（dense/sparse/keyword/rerank）。

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.12、FastAPI、Pydantic v2、SQLAlchemy 2、Alembic、PyJWT、Argon2id、httpx、structlog |
| 任务与检索 | Celery 5、Redis 7、Qdrant 1.12、FlagEmbedding（BGE-M3，可选）、PyTorch CPU、PaddleOCR（可选） |
| 数据库 | MySQL 8.0（20 张表、`BIGINT AUTO_INCREMENT`、无物理外键、UTC DATETIME） |
| 前端 | Vue 3.5、TypeScript、Vite 7、Pinia、Vue Router、Fetch SSE、Vitest |
| 部署 | Docker Compose（mysql / redis / qdrant / api / worker / frontend）、Nginx 1.27 |
| 质量 | pytest（56 单元 + 2 集成）、Ruff、ESLint、vue-tsc、GitHub Actions |

## 仓库结构

```text
.
├── README.md
├── backend/                      # FastAPI + Celery 后端
│   ├── app/
│   │   ├── api/                  # 依赖、路由聚合、健康检查
│   │   ├── core/                 # 配置、安全、权限、日志、响应、Redis
│   │   ├── db/                   # Base、Session
│   │   ├── models/               # 20 张表 SQLAlchemy 模型
│   │   ├── modules/              # auth/accounts/knowledge/documents/qa/search/tickets 等
│   │   ├── rag/                  # 切片、Embedding、Qdrant、融合检索、重排、LLM
│   │   ├── scripts/              # seed / reindex_documents
│   │   └── workers/              # Celery 入口与文档任务
│   ├── alembic/                  # 0001–0004 迁移
│   ├── tests/                    # 单元测试 + 真实依赖集成测试
│   ├── Dockerfile
│   └── Dockerfile.worker
├── frontend/                     # Vue 3 + TypeScript 前端
│   ├── src/                      # 页面、组件、API、Store、样式
│   ├── tests/                    # Vitest 测试
│   └── Dockerfile
├── database/
│   ├── schema.sql                # MySQL 8 建表脚本（20 张表）
│   └── README.md
├── deploy/
│   ├── docker-compose.yml
│   ├── nginx/nginx.conf
│   ├── .env.example
│   └── README.md
├── docs/
│   ├── assets/                   # 架构图（architecture.svg）与 dashboard 截图
│   ├── data-dictionary.md        # 数据字典
│   ├── rag-architecture.md       # RAG 架构说明
│   ├── demo-script.md            # 演示脚本
│   └── sample-daily-report.md    # 项目研发日报示例
├── requirements/                 # PRD、设计阶段 01–07 文档
├── prototype/                    # 纯前端交互原型
└── .github/workflows/ci.yml      # GitHub Actions CI
```

## 快速开始

### Docker Compose 一键启动

```bash
cd deploy
cp .env.example .env
# 修改 .env 中的 MySQL 密码、JWT_SECRET_KEY、LLM 网关等配置
docker compose up -d --build
docker compose exec api alembic upgrade head
docker compose exec api python -m app.scripts.seed
docker compose exec api python -m app.scripts.reindex_documents
```

启动后访问：

| 服务 | 地址 |
|---|---|
| 前端入口（Nginx） | <http://localhost:8081> |
| API 文档（OpenAPI） | <http://localhost:8000/docs> |
| 就绪检查 | <http://localhost:8000/api/v1/health> |
| MySQL | `localhost:3307` |
| Redis | `localhost:6379` |
| Qdrant | <http://localhost:6333> |

> `reindex_documents` 会为演示文档生成切片并写入 Qdrant；首次启动或切换 Embedding 方案后需执行一次。

### 本地开发

```bash
# 后端
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# 前端
cd frontend
npm ci
npm run dev
```

## 演示身份

| 账号 | 密码 | 角色 | 可访问知识库 |
|---|---|---|---|
| `admin@zhihang.local` / `13800138000` | `Admin@123456` | 全局管理员 | 全部 |
| `agent@zhihang.local` | `Agent@123456` | 客服人员 | 全部 |
| `user@zhihang.local` | `User@123456` | 普通用户 | 产品/客服等授权知识库 |

登录需输入页面上的图形验证码；演示账号可通过 `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` 等环境变量覆盖，生产环境务必修改。

## 数据字典

- 完整数据字典：[`docs/data-dictionary.md`](docs/data-dictionary.md)
- 建表脚本：[`database/schema.sql`](database/schema.sql)
- 包含 20 张表的字段、类型、约束、说明、索引、逻辑关联、ER 图与状态值字典，与 SQLAlchemy 模型和 Alembic 迁移保持一致。

## 界面截图

### 首页工作台（Dashboard）

![Dashboard 全页](docs/assets/dashboard-home-full.png)

### 首屏视图

![Dashboard 首屏](docs/assets/dashboard-home.png)

> 截图来自本地运行的演示环境（管理员工号登录后的 `/home` 工作台）。

## 示例日报

- [`docs/sample-daily-report.md`](docs/sample-daily-report.md)：基于演示环境真实数据整理的项目研发日报示例，包含工作台指标、当日完成、验证记录、风险与明日计划，可与 dashboard 截图对照查看。
- 演示脚本与面试讲解要点见 [`docs/demo-script.md`](docs/demo-script.md)。

## 测试与 CI

```bash
# 后端单元测试与静态检查
cd backend
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check app tests
.venv/bin/python -m ruff format --check app tests

# 前端
cd frontend
npm test && npm run typecheck && npm run lint && npm run build
```

- 默认运行 **72 项单元测试**（后端 56 项 + 前端 16 项），以及可选的 **2 项真实依赖集成测试**（`RUN_INTEGRATION=1`，连接 MySQL/Redis/Qdrant 验证登录 → 搜索 → SSE 混合检索问答 → 校验 Qdrant 召回来源）。
- 集成测试运行前需完成迁移、seed 与 `reindex_documents`。
- `.github/workflows/ci.yml` 在 GitHub Actions 中启动 MySQL 8 / Redis 7 / Qdrant 1.12 服务，执行迁移、seed、索引重建、全部测试与前端检查。

## 文档导航

| 文档 | 说明 |
|---|---|
| [`docs/rag-architecture.md`](docs/rag-architecture.md) | RAG 架构、召回/重排/生成流程、配置项与降级策略 |
| [`docs/data-dictionary.md`](docs/data-dictionary.md) | 数据字典（20 张表） |
| [`docs/demo-script.md`](docs/demo-script.md) | 3 分钟演示脚本与讲解要点 |
| [`docs/sample-daily-report.md`](docs/sample-daily-report.md) | 示例日报 |
| [`requirements/`](requirements) | PRD 与设计阶段 01–07 文档 |
| [`deploy/README.md`](deploy/README.md) | 部署、端口、运维说明 |
| [`backend/README.md`](backend/README.md) | 后端结构、RAG 配置与集成测试 |
| [`prototype/README.md`](prototype/README.md) | 纯前端交互原型说明 |

## 说明与外部依赖

- **模型权重与 LLM 网关**：仓库不内置 BGE-M3/PaddleOCR 权重与内部 LLM 网关密钥。默认 `EMBEDDING_PROVIDER=auto` 在未配置本地权重时使用离线确定性哈希向量；设置 `EMBEDDING_MODEL_PATH` 或 `EMBEDDING_PROVIDER=bge_m3` 后切换 BGE-M3 并重新执行索引重建。配置 `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY` 后启用 OpenAI-compatible 流式生成；未配置时使用引用片段抽取式回答。
- **原型说明**：`prototype/` 为需求阶段的纯前端交互原型（本地演示数据）；生产工程（`backend/` + `frontend/`）使用真实数据库、Celery 流水线与 Qdrant 混合检索。
- **安全**：生产环境请修改默认密码、设置 `REFRESH_COOKIE_SECURE=true`（HTTPS）并妥善保管 `deploy/.env`（已加入 `.gitignore`）。

## 推送至 GitHub

本目录已初始化为 Git 仓库并包含完整提交历史，添加远程仓库后即可推送：

```bash
git remote add origin git@github.com:<your-account>/zhihang.git
git push -u origin main
```
