# 部署说明

Docker Compose 单机部署，包含 MySQL、Redis、Qdrant、FastAPI API、Celery Worker、Vue 前端与 Nginx 统一入口。

```text
浏览器 → Nginx（frontend 容器）
          ├── /             → Vue SPA 静态资源
          ├── /api/         → FastAPI（关闭缓冲，支持 SSE）
          └── /health       → FastAPI 存活检查
```

## 启动

```bash
cd deploy
cp .env.example .env
# 修改 .env：MySQL 密码、JWT_SECRET_KEY、内部 LLM 网关等
docker compose up -d mysql redis qdrant
docker compose up -d --build api worker frontend
docker compose exec api alembic upgrade head
docker compose exec api python -m app.scripts.seed
docker compose exec api python -m app.scripts.reindex_documents
```

演示管理员默认为 `admin@zhihang.local`（或手机号 `13800138000`）/ `Admin@123456`（可用 `SEED_ADMIN_EMAIL`、`SEED_ADMIN_PHONE`、`SEED_ADMIN_PASSWORD` 覆盖；生产环境务必修改）。登录必须输入页面上的图形验证码。登录页的“最近登录”使用服务端 remember token（默认 30 天，`REMEMBER_TOKEN_DAYS` 可调），浏览器不保存明文密码，可在最近登录中一键清空并撤销。

首次启动后确认：

```bash
curl http://localhost:8000/api/v1/health
curl http://localhost:8081/api/v1/health
curl -I http://localhost:8081/home          # SPA 深链接应返回 200 text/html
```

## 服务端口

- 前端入口（Nginx）：`http://localhost:8081`（`8080` 保留给 `start-preview.sh` 原型预览）
- API：`http://localhost:8000`，文档 `http://localhost:8000/docs`
- MySQL：`localhost:3307`（避免与本机 3306 冲突）
- Redis：`localhost:6379`
- Qdrant：`http://localhost:6333`

## 前端镜像说明

- 构建上下文为仓库根目录，`frontend/Dockerfile` 为多阶段构建（Node 构建 → Nginx 运行）。
- Nginx 配置在 `deploy/nginx/nginx.conf`：`/api/` 关闭 `proxy_buffering` 以支持 SSE，上传上限 52 MiB。
- `VITE_*` 变量在构建期写入产物；修改后需重新构建：

```bash
docker compose build --no-cache frontend
docker compose up -d frontend
```

- `VITE_AUTH_MOCK=true` 仅用于无后端时联调（模拟全局管理员），默认 `false`，生产必须关闭。

## 运维

- 日志：`APP_ENV=production` 时默认 JSON 结构化日志，带 `request_id`；可用 `LOG_JSON=false` 或 `LOG_LEVEL` 调整。
- 生产环境请修改所有默认密码，并设置 `REFRESH_COOKIE_SECURE=true`（需 HTTPS）。
- 数据卷：`mysql_data`、`redis_data`、`qdrant_data`、`uploads_data`。
- `worker` 镜像包含文档处理/OCR/Embedding 依赖，体积较大。
- 本目录不包含真实文档与模型文件。
- 默认 `EMBEDDING_PROVIDER=auto`：未配置本地 BGE-M3 权重时使用确定性哈希向量保证离线可运行；配置 `EMBEDDING_MODEL_PATH` 或设为 `bge_m3` 后需重新执行 `reindex_documents`。
- 配置 `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY` 后问答走 OpenAI-compatible 流式生成；留空时使用引用片段抽取式回答。
- 切换 Embedding 或修复 Qdrant 后执行 `docker compose exec api python -m app.scripts.reindex_documents` 重建切片与向量索引。
