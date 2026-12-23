# 企业知识库工单助手 · 项目资料

本目录集中存放「企业知识库工单助手」的需求文档与可交互原型，方便后续查看、演示和继续迭代。

## 目录结构

```text
project1/
├── README.md                                      # 本文件：项目总览与快速入口
├── start-preview.sh                               # 一键启动原型预览
├── server.py                                      # 本地预览服务（禁用缓存）
├── backend/                                       # FastAPI + Celery 后端工程
├── frontend/                                      # Vue 3 + TypeScript 前端工程
├── database/                                      # MySQL 建表脚本
├── deploy/                                        # Docker Compose、Nginx 与部署配置
├── docs/                                          # RAG 架构说明与演示脚本
├── .github/workflows/ci.yml                       # GitHub Actions 持续集成
├── requirements/
│   ├── enterprise-kb-ticket-assistant-prd.md      # 正式需求文档（PRD v2.0）
│   ├── 01-requirements-module-design.md           # 第一阶段：需求与功能模块梳理（已评审）
│   ├── 02-user-flows-functional-spec.md           # 第二阶段：用户流程与功能规格（实施中）
│   ├── 03-technical-selection-and-architecture.md # 第三阶段：技术选型与整体架构（已评审）
│   ├── 04-detailed-design.md                      # 第四阶段：数据/API/流水线/迁移详细设计（已评审）
│   ├── 05-database-design.md                      # 数据库设计 v0.4（已同步实现）
│   ├── 06-api-design.md                           # API 接口设计 v0.4（已同步实现）
│   └── 07-design-review.md                        # 设计成果整体评审 v1.2（已收尾）
└── prototype/
    ├── index.html
    ├── styles.css
    ├── app.js
    ├── data.js
    └── README.md                                  # 原型说明与演示路径
```

## 快速开始

### 1. 查看需求文档

直接打开：

- [需求文档（PRD）](requirements/enterprise-kb-ticket-assistant-prd.md)（v2.0）
- [第一阶段：需求与功能模块梳理](requirements/01-requirements-module-design.md)（已评审）
- [第二阶段：用户流程与功能规格](requirements/02-user-flows-functional-spec.md)（实施中）
- [第三阶段：技术选型与整体架构](requirements/03-technical-selection-and-architecture.md)（已评审）
- [第四阶段：详细设计](requirements/04-detailed-design.md)（已评审，实施中）
- [数据库设计](requirements/05-database-design.md)（v0.4，已同步实现）
- [API 接口设计](requirements/06-api-design.md)（v0.4，已同步实现）
- [设计成果整体评审](requirements/07-design-review.md)（v1.2，已收尾）
- [建表脚本](database/schema.sql)

或在终端查看：

```bash
cd project1
less requirements/enterprise-kb-ticket-assistant-prd.md
```

### 2. 查看交互原型

方式一：直接双击 `prototype/index.html`。

方式二：使用一键脚本启动本地预览：

```bash
cd project1
./start-preview.sh
```

然后访问 **http://localhost:8080**（该端口保留给原型预览）。若 8080 被占用，可指定端口：

```bash
./start-preview.sh 8081
```

> 预览服务已禁用缓存。如果浏览器仍显示旧版本，请按 `Ctrl+Shift+R`（macOS 为 `Cmd+Shift+R`）强制刷新，或打开 `http://localhost:8080/?v=20261201-1`。

> 打开后默认展示**全屏介绍页**，点击“进入登录”进入账号选择页；登录后进入**首页工作台**。也可以直接用 `?stage=form` 跳过介绍页。

> 原型是纯前端页面。历史记录、多会话与个性化偏好保存在浏览器本地，刷新后保留；其他演示数据刷新后会重置，点击“重置演示数据”会恢复种子数据（会话与历史恢复为初始状态，偏好保留）。

原型详细说明见 [prototype/README.md](prototype/README.md)。

### 3. 生产前端与后端工程

```bash
cd project1/deploy
docker compose up -d --build api worker frontend
docker compose exec api alembic upgrade head
docker compose exec api python -m app.scripts.seed
docker compose exec api python -m app.scripts.reindex_documents
```

> `reindex_documents` 会为演示文档生成切片并写入 Qdrant；首次启动或修改 Embedding 方案后需执行一次。

- 生产前端入口（Nginx 托管 SPA + 代理 API/SSE）：**http://localhost:8081**
- 后端 API / 文档：**http://localhost:8000** / **http://localhost:8000/docs**
- 前端本地开发：`cd frontend && npm install && npm run dev`（Vite 代理 `/api` 到 8000）

> 初始管理员：`admin@zhihang.local` 或手机号 `13800138000` / `Admin@123456`（仅演示环境，可用 `SEED_ADMIN_EMAIL`、`SEED_ADMIN_PHONE`、`SEED_ADMIN_PASSWORD` 覆盖，登录后请修改密码）。注意：登录需填写页面上的图形验证码。

详细说明见 [frontend/README.md](frontend/README.md)、[backend/README.md](backend/README.md) 与 [deploy/README.md](deploy/README.md)。

> 当前进度：后端已实现统一响应、邮箱/手机号 + 图形验证码登录、JWT + refresh Cookie、记住登录、头像与改密、账号/角色、知识库/成员、文档上传与处理流水线、**真实混合检索 RAG 问答/SSE**、搜索、工单/通知、历史、反馈、首页聚合等主要 API；前端已实现对应的主要页面、全局搜索与只读文档浏览。
>
> RAG 链路已落地章节切片、Embedding 适配层（BGE-M3 / 确定性哈希向量）、Qdrant dense + sparse 双路召回、RRF 融合、词项/可选 cross-encoder 重排、权限二次校验、OpenAI-compatible 流式生成与证据不足拒答。未配置本地 BGE-M3 权重时默认降级为离线哈希向量；未配置 `LLM_BASE_URL` / `LLM_MODEL` 时使用基于引用片段的抽取式回答。配置方式与演示路径见 [docs/rag-architecture.md](docs/rag-architecture.md) 与 [docs/demo-script.md](docs/demo-script.md)。

## 演示身份

| 身份 | 角色 | 可访问知识库 |
|---|---|---|
| 林晓 | 普通用户 | 产品使用手册 |
| 李雷 | 普通用户 | 运维故障库 |
| 陈老师 | 知识库管理员 | 全部 |
| 王客服 | 客服人员 | 全部 |
| 赵敏 | 管理员兼客服 | 全部 |
| 周老师 | 全局管理员 | 全部 |

登录页直接选择身份即可，无需真实密码。登录后可在右上角头像菜单中切换身份。

## 快速直达

启动预览后，可使用 URL 参数直接进入指定身份/页面：

- `http://localhost:8080/?stage=form`：直接进入登录页（跳过全屏介绍页）
- `http://localhost:8080/?as=u1`：林晓 · 首页（可从首页或侧边栏进入问答）
- `http://localhost:8080/?as=u3&view=docs`：陈老师 · 文档管理
- `http://localhost:8080/?as=u4&view=tickets`：王客服 · 工单中心
- `http://localhost:8080/?as=u4&view=feedback`：王客服 · 反馈洞察
- `http://localhost:8080/?as=u6`：周老师 · 全局管理员工作台
- `http://localhost:8080/?as=u6&view=accounts`：周老师 · 账号与角色

## 推荐演示路径

1. 林晓登录进入首页 → 在首页直接提问“测试环境部署失败，服务起不来怎么办？” → 有据回答 + 引用 + 检索过程；可复制回答、查看相关问，再问“那生产环境呢？”体验追问上下文。
2. 继续问“VPN 连不上怎么排查？” → 无运维库权限 → 拒答 + 自动建单。
3. 问“部署失败了怎么办？” → 一次澄清；选择“测试环境，v2.3”后继续回答。
4. 切换为王客服 → 工单中心 → 回复并关闭工单；用户也可以在自己的工单中取消工单。
5. 切换为陈老师 → 文档管理 → 模拟上传 / 重试失败文档 / 替换《产品部署手册》。
6. 切回林晓 → 旧回答引用显示“已更新”，点击查看旧版快照。
7. 对回答点踩并选择原因；再次点击同一按钮可取消或切换评价 → 切换王客服 → 反馈洞察查看。
8. 进入“历史记录” → 用日期范围或关键词搜索 → 点击查看当时的回答、引用与反馈。
9. 在问答页打开“会话”菜单 → 新建/切换/置顶/重命名/删除会话，每个会话独立保存消息与追问上下文。
10. 切换陈老师 → 文档管理 → 拖拽或多选文件上传 → 观察上传队列与进度 → 打开文档详情“用文档提问”。
11. 首页右上角“个性化” → 切换浅色/深色/跟随系统、更换背景色调与主题色、开启减少动效、设置登录后默认页面；刷新后设置仍保留。
12. 切换全局管理员周老师 → 查看独立全局工作台、账号与角色、全库文档与只读工单；知识库支持删除进回收站并在 30 天内恢复。
13. 当前 `prototype/` 原型 v2.0-preview 的账号管理、回收站、筛选等为 UI/演示数据；生产工程已实现真实文档解析、混合检索与问答，生产演示路径见 [docs/demo-script.md](docs/demo-script.md)。

## 项目范围

当前原型为 v2.0-preview 演示级闭环（UI 迭代中），覆盖：

- 全屏介绍页：点击“进入登录”进入角色选择，可返回介绍页
- 首页工作台：角色化问候与快捷提问、工单动态、最近问答、文档健康、知识范围、最近反馈；回答完成后可一键返回首页
- 个性化设置：浅色 / 深色 / 跟随系统、4 种背景色调、4 种主题色、减少动效、默认进入页面、导出问答历史、恢复默认设置；偏好保存在浏览器本地
- 深色模式：工作台、问答、工单、文档、历史、反馈、登录、弹窗与抽屉全量适配，支持跟随系统实时切换
- 全局管理员（v2.0-preview）：独立全局工作台、账号与角色、全库知识库/文档管理、全部工单只读、全部历史/反馈查看
- 知识库回收站：删除需输入名称确认，保留 30 天；全局管理员与原知识库管理员可恢复；超期自动永久删除
- 筛选补齐：工单来源/创建人；反馈时间/回答类型/原因；客服只读文档浏览；文档负责人转交；跳过澄清
- 多会话：问答页“会话”菜单新建/切换/置顶/重命名/删除会话，独立保存消息、标题与追问上下文；会话保存在浏览器本地，刷新后恢复
- 登录、角色切换、知识库级权限隔离
- 全局搜索：Cmd/Ctrl+K，问答案 / 搜文档双模式，↑↓ 键盘选择、Enter 打开，结果可查看原文或直接提问
- 跨知识库检索、章节级引用、引用侧栏
- 有据回答、弱证据提示、范围外拒答、一次澄清
- 流式回答：停止生成、重新生成；内联来源与右侧引用侧栏（版本 / 最后更新 / 负责人）
- 轻量追问上下文：短追问自动参考上一问，可一键关闭
- 回答结构化：有序/无序列表、复制回答、引用定位、相关问推荐
- 高频问题推荐：按可访问知识库过滤，只展示可回答的常见问题
- 无证据自动建单、24 小时相似问题合并
- 工单状态：待处理 / 已回复 / 已关闭 / 已取消；最近更新排序、状态时间线、预计回复、附件、消息流、站内未读、最后消息摘要、客服回复/关闭、用户取消自己的工单
- 客服工作台：内部备注、快捷回复、客户上下文、相关历史工单、知识库筛选、通知中心
- 文档管理：拖拽/多选上传、目标知识库选择、上传队列与进度/重试、负责人、解析状态、哈希去重、失败重试、替换、删除、重新索引、文档详情与“用文档提问”、移动端卡片
- 反馈洞察：桌面表格与移动端卡片
- 弹窗/抽屉焦点陷阱、Esc 关闭、键盘可操作
- 知识库创建、成员管理、删除与回收站
- 点赞/点踩、反馈原因、再次点击取消或切换评价、反馈洞察
- 问答历史：按时间/问题内容筛选；时间快捷筛选、再次提问、复制回答、删除/清空，移动端卡片列表
- 缓存命中提示、检索过程、响应式布局

## 质量与验证

```bash
# 后端单元测试与静态检查
cd backend
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check app tests
.venv/bin/python -m ruff format --check app tests

# 前端
cd ../frontend
npm test && npm run typecheck && npm run lint && npm run build
```

- 后端默认运行 56 项单元测试；设置 `RUN_INTEGRATION=1` 后额外运行连接真实 MySQL/Redis/Qdrant 的集成冒烟测试（登录 → 搜索 → SSE 混合检索问答 → 验证 Qdrant 召回来源）。
- `.github/workflows/ci.yml` 在 GitHub Actions 中启动 MySQL 8 / Redis 7 / Qdrant 1.12 服务，执行迁移、seed、索引重建、全部测试与前端检查。
- RAG 架构说明见 [docs/rag-architecture.md](docs/rag-architecture.md)，演示脚本见 [docs/demo-script.md](docs/demo-script.md)。

## 说明

- `prototype/` 目录为纯前端交互原型，其中的问答、检索命中、解析进度为前端模拟；生产工程（`backend/` + `frontend/`）使用真实数据库、Celery 流水线与 Qdrant 混合检索。
- 原型说明：文件上传只读取文件名/大小并模拟解析，不上传文件内容；工单附件仅记录文件名。
- 需求文档只描述需求与验收，不包含具体服务端实现。
