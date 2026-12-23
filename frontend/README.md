# 知航前端

Vue 3 + TypeScript + Vite 生产前端。已实现登录/记住登录、工作台、问答、工单、历史、反馈、知识库/回收站、文档管理/只读浏览、账号角色、设置与全局搜索等主要页面，并接入后端 API/SSE。

## 技术栈

- Vue 3.5（`<script setup>`）+ TypeScript 5.8
- Vite 7、Vue Router 4、Pinia 3
- Vitest + @vue/test-utils（jsdom）
- ESLint 9（flat config）+ Prettier

## 目录

```text
frontend/
├── src/
│   ├── api/                 # fetch 客户端、统一错误、SSE 解析
│   ├── app/navigation.ts    # 角色/能力驱动的导航配置
│   ├── components/
│   │   ├── layout/          # AppShell / 侧边栏 / 顶栏
│   │   └── ui/              # 图标、按钮、弹层、Toast
│   ├── modules/             # 按业务模块划分的页面
│   ├── router/              # 路由表与全局守卫
│   ├── stores/              # auth / theme / toasts
│   ├── styles/              # tokens / base / app 三层样式
│   ├── types/               # API、鉴权与 RouteMeta 类型
│   ├── App.vue
│   └── main.ts
├── tests/                   # Vitest 用例与 matchMedia 桩
├── Dockerfile               # 构建产物 + Nginx 运行镜像
├── nginx 配置位于 deploy/nginx/nginx.conf
├── .env.example
└── vite.config.ts
```

## 本地开发

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

默认地址 `http://localhost:5173`。Vite 将 `/api` 与 `/health` 代理到 `VITE_API_PROXY_TARGET`（默认 `http://localhost:8000`），因此本地只需启动后端与依赖服务。

### 环境变量

| 变量                    | 默认值                  | 说明                                          |
| ----------------------- | ----------------------- | --------------------------------------------- |
| `VITE_API_BASE_URL`     | `/api/v1`               | 浏览器请求前缀；经 Nginx/Vite 代理            |
| `VITE_API_PROXY_TARGET` | `http://localhost:8000` | 仅开发服务器使用                              |
| `VITE_AUTH_MOCK`        | `false`                 | 本地无真实登录 API 时模拟全局管理员，仅限开发 |

> `VITE_AUTH_MOCK=true` 会在 `sessionStorage` 中保存模拟身份，不发送任何登录请求。生产构建必须保持 `false`。

## 常用脚本

```bash
npm run dev         # 开发服务器
npm run build       # vue-tsc 类型检查 + 生产构建
npm run preview     # 预览 dist
npm run typecheck   # 仅类型检查
npm run test        # Vitest 单次运行
npm run test:watch  # Vitest watch
npm run lint        # ESLint，0 warning
npm run format      # Prettier 写入
```

## 基础约定

- **统一响应**：`{ success, code, message, data, request_id }`；错误由 `ApiError` 承载，页面使用 `errorMessage()` 取用户可读文案。
- **鉴权**：access token 仅保存在内存（不写 localStorage）；refresh token 由后端写入 HttpOnly Cookie，路径 `/api/v1/auth`。`api/client.ts` 对 401 做单飞刷新并重放一次原请求。
- **权限**：路由 `meta.roles` / `meta.capability` 与导航共用同一套判断；能力由后端 `/auth/me` 下发，前端不自行推导。
- **SSE**：`api/sse.ts` 使用 fetch + ReadableStream，便于携带 Authorization 与 POST body，并支持 `AbortSignal` 停止生成。
- **主题**：`stores/theme.ts` 将偏好写入 `localStorage` 与根节点 `data-theme`、`data-bg`、`data-accent`，样式 token 定义在 `styles/tokens.css`。
- **路由**：业务页面统一挂在 `AppShell` 下；未登录跳转 `/login?redirect=...`，无权限跳转 `/forbidden`。

## Docker

在仓库根目录执行：

```bash
cd deploy
docker compose up -d --build frontend
```

容器内 Nginx 托管 SPA 并代理 `/api`（关闭缓冲以支持 SSE），宿主端口默认 `8081:80`（`8080` 留给原型预览）。前端为构建期静态产物，修改 `VITE_*` 后需重新 `docker compose build frontend`。
