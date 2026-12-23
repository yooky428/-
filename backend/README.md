# 知航后端

FastAPI + SQLAlchemy 2 + Alembic 后端工程，按既定技术架构实现认证、账号、知识库/文档、文档流水线、问答、搜索、工单、通知、历史、反馈与首页聚合。

当前已完成：

- 统一响应体、错误码、异常处理与分页模型；请求级 `X-Request-ID` 与 structlog JSON 日志；
- JWT access token、Argon2id 密码哈希、刷新令牌工具与基于 Redis 的撤销名单（Redis 故障时降级放行）；
- 认证 API：`GET /auth/captcha`、`POST /auth/login`、`POST /auth/switch`、`POST /auth/forget`、`POST /auth/refresh`、`POST /auth/logout`、`GET /auth/me`、`PATCH /auth/me`、`POST /auth/me/avatar`、`POST /auth/change-password`；支持邮箱或手机号 + 密码登录、图形验证码、自定义头像、最近账号快速切换；密码登录签发 30 天 remember token（服务端仅存 SHA-256 摘要），可单独撤销；refresh Cookie 轮换、重放检测、CSRF 同源校验、登录限流；
- 账号与角色、知识库/成员/回收站、文档上传与处理流水线、问答 SSE、文档搜索、工单/通知、历史、反馈、首页聚合 API；
- 角色/能力矩阵与 FastAPI 依赖（`get_current_user`、`require_roles`、`require_capability`）；
- `/health` 存活检查与 `/api/v1/health` 就绪检查（MySQL / Redis / Qdrant）；
- 与 `database/schema.sql` 对齐的 SQLAlchemy 模型与 `0001`–`0004` Alembic 迁移；
- 演示管理员初始化脚本 `python -m app.scripts.seed`；
- Celery Worker、文档处理任务与 Docker 镜像；
- 文档流水线：解析章节 → 章节感知切片（大小/重叠可配）→ Embedding → Qdrant dense+sparse 写入；替换/重建索引失败保留旧版本，成功后清理旧向量；删除文档同步清理向量；
- 混合检索问答：Qdrant dense + sparse 召回 → RRF 融合 → 词项重排（可选本地 BGE reranker）→ MySQL 二次权限校验 → OpenAI-compatible LLM 流式生成；LLM 未配置时回退为引用原文抽取式回答，Qdrant 不可用时回退 MySQL 关键词检索；
- pytest 用例（单元测试 + 可选的 MySQL/Redis/Qdrant 集成冒烟测试）与 Ruff 配置。

### RAG 配置

关键环境变量（完整列表见 `deploy/.env.example`）：

- `EMBEDDING_PROVIDER=auto|hash|bge_m3`：`auto` 在配置了本地 BGE-M3 权重（`EMBEDDING_MODEL_PATH`）时加载模型，否则使用确定性哈希向量（离线可运行）。
- `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY`：OpenAI-compatible `/chat/completions` 网关；留空时使用引用抽取式回答。
- `CHUNK_SIZE_CHARS` / `CHUNK_OVERLAP_CHARS`：切片大小与重叠。
- `RETRIEVAL_DENSE_TOP_K` / `RETRIEVAL_SPARSE_TOP_K` / `RETRIEVAL_FINAL_TOP_K` / `RETRIEVAL_RRF_K`：召回与融合参数。
- `RETRIEVAL_DENSE_MIN_SCORE` / `RETRIEVAL_MIN_CONFIDENCE` / `RAG_WEAK_THRESHOLD`：弱证据与拒答阈值。
- `RERANK_ENABLED` / `RERANK_MODEL_PATH`：可选 bge-reranker 重排。

首次启动或切换 Embedding 提供方后需重建索引：

```bash
docker compose exec api python -m app.scripts.reindex_documents
```

`app/modules` 与 `app/rag` 按模块组织，约定见 `app/modules/README.md`。

## 目录

```text
backend/
├── app/
│   ├── main.py              # FastAPI 入口、CORS、中间件、异常处理
│   ├── api/
│   │   ├── deps.py          # 数据库会话、当前用户、角色/能力依赖
│   │   └── v1/              # 路由聚合与 health
│   ├── core/                # 配置、日志、上下文、安全、权限、分页、Redis
│   ├── db/                  # Base、Session
│   ├── models/              # SQLAlchemy 实体
│   ├── modules/             # 业务模块（auth/accounts/knowledge/documents/qa/search/tickets 等）
│   ├── rag/                 # 切片、Embedding、Qdrant 向量存储、混合检索、重排、Prompt 与 LLM 客户端
│   ├── schemas/             # Pydantic 公共模型
│   └── workers/             # Celery 入口与任务
├── alembic/                 # 迁移
├── tests/                   # pytest
├── pyproject.toml
├── Dockerfile
└── Dockerfile.worker
```

## 本地运行

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# 本地开发将 DATABASE_URL 指向 localhost:3307（Compose 暴露端口）
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

接口文档：`http://localhost:8000/docs`（OpenAPI JSON 为 `/openapi.json`）。

健康检查：

```bash
curl http://localhost:8000/health        # 存活，不查依赖
curl http://localhost:8000/api/v1/health # 就绪，检查 MySQL/Redis/Qdrant
```

成功响应统一为：

```json
{
  "success": true,
  "code": "OK",
  "message": "操作成功",
  "data": {},
  "request_id": "req_..."
}
```

失败响应为 `{ success: false, code, message, details, request_id }`，HTTP 状态码按 API 设计映射（401/403/404/409/413/415/422/429/500/503/504 等）。

## 测试与静态检查

```bash
cd backend
.venv/bin/python -m pytest -q
.venv/bin/ruff check app tests
.venv/bin/ruff format --check app tests
```

集成冒烟测试（真实 MySQL/Redis/Qdrant，需先迁移、seed 并重建索引）：

```bash
RUN_INTEGRATION=1 \
DATABASE_URL="mysql+pymysql://zhihang:<password>@127.0.0.1:3307/zhihang?charset=utf8mb4" \
REDIS_URL="redis://127.0.0.1:6379/0" QDRANT_URL="http://127.0.0.1:6333" \
UPLOAD_DIR="/tmp/zhihang-uploads" EMBEDDING_PROVIDER=hash \
.venv/bin/python -m pytest -q -m integration
```

> 生成式接口在测试中通过 `tests/conftest.py` 注入独立的 `JWT_SECRET_KEY`，不依赖真实 `.env`。

## 数据库迁移

模型遵循 `database/schema.sql` 与数据库设计文档：自增 BIGINT 主键、无物理外键、逻辑关联由应用层维护。

```bash
cd backend
alembic upgrade head
alembic revision --autogenerate -m "describe change"
```

`0001_initial` 使用 SQLAlchemy metadata 创建全部表；后续变更必须使用增量 migration。

## Docker Compose

```bash
cd deploy
cp .env.example .env
# 修改 MySQL/JWT/LLM 等配置
docker compose up -d mysql redis qdrant
docker compose up -d --build api worker frontend
docker compose exec api alembic upgrade head
docker compose exec api python -m app.scripts.seed
docker compose exec api python -m app.scripts.reindex_documents
```

演示管理员默认邮箱 `admin@zhihang.local`、手机号 `13800138000`、密码 `Admin@123456`，可通过 `SEED_ADMIN_EMAIL`、`SEED_ADMIN_PHONE`、`SEED_ADMIN_PASSWORD`、`SEED_ADMIN_NAME` 覆盖；脚本幂等，已存在的账号不会重置密码（仅补充空手机号）。

- API：`http://localhost:8000`
- 前端入口（Nginx）：`http://localhost:8081`
- 日志：生产环境默认 JSON；可通过 `LOG_JSON=false` 覆盖，`LOG_LEVEL` 控制级别。

> `worker` 镜像包含文档解析/OCR/Embedding 依赖，体积较大；首次构建前确认服务器资源与模型来源。
