# 云枢智学项目（产品名：知航）· API 接口设计

| 项目 | 内容 |
|---|---|
| 文档版本 | v0.4（2026-12-23 实现收尾补充） |
| 日期 | 2026-12-23 |
| 设计阶段 | API 接口设计 |
| 输入依据 | PRD v2.0、01 功能模块设计 v1.2、02 用户流程与功能规格 v0.3、03 技术架构 v1.2、04 详细设计 v1.1、05 数据库设计 v0.4 |
| 规范依据 | `API 准则.wps` |
| 数据库依据 | `requirements/05-database-design.md`、`database/schema.sql` |
| 状态 | 仅接口设计，不编写业务代码、不实现接口 |

---

## 1. 目的、范围与阶段边界

### 1.1 目的

1. 按业务模块梳理需要提供的 HTTP API，明确用途、所属模块与权限。
2. 冻结每个接口的路径、方法、请求参数、响应字段、业务规则与错误码。
3. 统一响应结构、参数校验、异常处理、分页、鉴权与权限校验方式。
4. 检查 API 与功能需求、技术架构、数据库设计的一致性。
5. 记录本阶段不通过 API 暴露的能力，避免前端或后端自行补接口。

### 1.2 阶段边界

| 阶段 | 范围 | API 状态 |
|---|---|---|
| 第一阶段（最小真实链路） | 登录/刷新、当前用户、账号与角色、知识库与成员、文档上传/处理/删除/替换/重索引、健康检查 | **真实启用** |
| 第二阶段 | 问答 SSE、会话、搜索、工单、通知、反馈、历史、首页聚合 | **本文件冻结契约**；第一阶段前端继续使用本地演示数据，后端就绪后切换 |
| 不通过业务 API 暴露 | 个性化偏好、演示数据重置、审计日志查询、Worker 内部任务、模型内部调用 | 前端本地存储 / 运维脚本 / 内部任务 |

> 第一阶段“问答、工单、历史、反馈仍先演示级”是已确认架构边界，不代表这些接口可以随意改变；本文件先冻结契约，避免第二阶段返工。

### 1.3 本文件不包含

- 不新增、不修改数据库字段；所有持久化字段以 `05-database-design.md` 和 `schema.sql` 为准。
- 不定义前端页面结构、组件或状态管理。
- 不冻结 RAG 阈值、chunk size、rerank 参数、相似工单阈值等算法参数。
- 不包含代码、OpenAPI 文件或数据库迁移。

---

## 2. 总体约定

### 2.1 基础路径与版本

- 统一前缀：`/api/v1`。
- 本文件路径均省略前缀，例如 `POST /auth/login` 实际为 `POST /api/v1/auth/login`。
- 破坏性变更通过 `/api/v2` 引入；同一主版本内只做向后兼容的新增。
- 内部健康检查保留无前缀 `/health`，业务健康检查使用 `/api/v1/health`。

### 2.2 路径、方法与命名

| 项目 | 约定 |
|---|---|
| 路径风格 | 小写英文 + kebab-case，例如 `/knowledge-bases`、`/qa/threads` |
| 资源表达 | 优先使用名词；删除、恢复、取消、关闭等状态迁移使用明确的动作子资源 |
| 路径参数 | 使用资源名，例如 `{kb_id}`、`{document_id}`、`{ticket_id}`、`{run_id}` |
| 查询参数 | 只用于筛选、排序、分页，不传密码、令牌等敏感信息 |
| 请求体 | 创建/更新/动作参数；GET/DELETE 不依赖请求体 |
| JSON 字段 | `snake_case`，与数据库字段同名；响应不直接暴露数据库内部字段 |
| 枚举值 | 与数据库状态字典完全一致，小写英文 |
| 时间 | ISO 8601 UTC，例如 `2026-12-01T12:00:00Z`；数据库存 UTC `DATETIME` |
| ID | 数据库 `BIGINT`，JSON 中为整数；不使用字符串 UUID 作为业务主键 |
| 布尔值 | JSON `true/false`；不暴露数据库 `0/1` |
| 金额 | 本项目无金额字段 |

### 2.3 HTTP 方法语义

| 方法 | 使用场景 | 本项目示例 |
|---|---|---|
| GET | 读取，无业务副作用 | 列表、详情、下载、导出 |
| POST | 创建资源或执行非幂等动作 | 登录、上传、提问、建单、取消、关闭、恢复 |
| PUT | 整体替换 | 替换文档文件、整体替换账号角色、整体替换反馈 |
| PATCH | 部分更新 | 重命名会话、修改文档元数据、启用/禁用账号 |
| DELETE | 删除资源或取消关系 | 删除文档、删除成员、取消反馈、清空历史 |

> 需要请求体二次确认或明确状态迁移的操作（如知识库回收、工单取消/关闭）使用 POST 动作子资源，避免 DELETE 携带请求体；这是对纯 REST 的明确例外，所有动作接口均在清单中列明。

### 2.4 请求与响应格式

- 默认 `Content-Type: application/json; charset=utf-8`。
- 文件上传使用 `multipart/form-data`。
- 问答使用 `text/event-stream`。
- 文件下载与历史导出返回二进制/JSON 文件，不使用统一 JSON 包裹。
- 未声明字段默认拒绝（后端 schema 应设置 `extra=forbid`），避免拼写错误被静默忽略。
- 字符串统一去除首尾空白后校验；名称、标题去除后不得为空。

### 2.5 请求追踪

- 客户端可传 `X-Request-ID`；不传时服务端生成。
- 响应头返回 `X-Request-ID`；统一响应体和 SSE `run_started` 中也返回 `request_id`。
- `request_id` 贯穿 API、数据库 `qa_runs.request_id`、Worker 与日志。
- 客户端不得把 `request_id` 当作用户身份或权限凭据。

### 2.6 分页、筛选与排序

所有列表接口统一使用：

| 参数 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| page | integer | 否 | 1 | ≥1 |
| page_size | integer | 否 | 20 | 1–100 |

统一分页响应：

```json
{
  "items": [],
  "page": 1,
  "page_size": 20,
  "total": 0,
  "total_pages": 0,
  "has_next": false
}
```

规则：

- 页码从 1 开始；`total_pages = ceil(total / page_size)`；无数据时 `total_pages = 0`。
- 列表默认按业务指定字段倒序；排序参数只接受白名单值。
- 日期范围使用 `created_from` / `created_to`，ISO 8601 带时区，闭区间；前端把本地日期边界转换为 UTC 后提交。
- 关键词 `q` 默认最长 200 字符；服务端对 `%`、`_` 做转义，禁止把用户输入直接拼入 SQL。
- 未授权的筛选字段（例如普通用户传 `creator_user_id`）返回 403，不静默忽略。

### 2.7 幂等、并发与重试

- `POST /documents/{id}/reindex`、`POST /documents/{id}/retry`、`POST /tickets/{id}/cancel`、`POST /tickets/{id}/close` 为幂等动作：目标状态已达成时返回当前资源，不重复产生副作用。
- 文档上传以 `(knowledge_base_id, file_hash)` 唯一约束去重；重复上传返回 409 和已存在文档 ID。
- 自动建单按“同一用户 + 24 小时 + 相似问题 + 未关闭/未取消”合并；合并返回 200 和原工单，不新建。
- 反馈按 `(user_id, qa_run_id)` 唯一约束 upsert；重复提交更新原记录。
- 所有涉及多表写入的动作必须在同一数据库事务内完成；文件、Qdrant 与 MySQL 的一致性由补偿/重建任务兜底。
- 不使用乐观锁字段；名称/邮箱等业务唯一冲突通过唯一约束和 409 处理。

---

## 3. 统一响应、异常与错误码

### 3.1 成功响应

```json
{
  "success": true,
  "code": "OK",
  "message": "操作成功",
  "data": {},
  "request_id": "req_01J..."
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| success | boolean | 固定 `true` |
| code | string | 成功固定 `OK` |
| message | string | 人类可读提示，默认“操作成功” |
| data | object / array / null | 业务数据；删除类动作返回 `{ "deleted": true }` 等 |
| request_id | string | 请求追踪 ID |

- 创建成功使用 HTTP 201；异步受理使用 202；其余成功使用 200。
- 为保持结构统一，本项目不使用 204 空响应；删除成功返回 200 + `data`。
- HTTP 状态码与 `success` 必须一致，不允许 HTTP 200 + `success=false`。

### 3.2 失败响应

```json
{
  "success": false,
  "code": "VALIDATION_ERROR",
  "message": "参数校验失败",
  "details": [
    { "field": "page_size", "reason": "必须在 1–100 之间" }
  ],
  "request_id": "req_01J..."
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| success | boolean | 固定 `false` |
| code | string | 稳定业务错误码，大写下划线 |
| message | string | 可读中文提示，不包含堆栈、SQL、文件路径 |
| details | array/null | 可选；参数错误尽量给出字段与原因 |
| request_id | string | 请求追踪 ID |

### 3.3 HTTP 状态码映射

| HTTP | 使用场景 |
|---|---|
| 200 | 查询成功、更新成功、幂等动作完成、删除成功 |
| 201 | 资源创建成功（账号、知识库、文档、工单、消息、附件、反馈首次创建） |
| 202 | 异步任务已受理（替换文件、重索引、重试、停止问答） |
| 400 | 语义无效但格式可解析的请求（例如不允许的状态迁移前置条件） |
| 401 | 未认证、token 过期、刷新令牌无效 |
| 403 | 已认证但无权限、账号禁用、CSRF/Origin 校验失败 |
| 404 | 资源不存在，或无权知道资源是否存在 |
| 409 | 业务冲突（重名、重复文件、终态工单、重复成员、最后管理员保护） |
| 410 | 回收站已过期，不可恢复 |
| 413 | 文件超过 50MB |
| 415 | 文件类型不支持 |
| 422 | 参数校验失败、PDF 超过 300 页 |
| 429 | 触发限流 |
| 500 | 未预期服务端错误 |
| 503 | 依赖不可用（数据库/Redis/Qdrant/模型网关） |
| 504 | 模型调用超时 |

### 3.4 业务错误码

| 错误码 | HTTP | 含义 |
|---|---|---|
| OK | 200/201/202 | 成功 |
| VALIDATION_ERROR | 422 | 字段/查询参数校验失败 |
| INVALID_REQUEST | 400 | 请求语义不合法 |
| UNAUTHORIZED | 401 | 未提供或无法识别凭据 |
| TOKEN_EXPIRED | 401 | access token 过期 |
| INVALID_CREDENTIALS | 401 | 账号或密码错误（不区分具体原因） |
| CAPTCHA_INVALID | 400 | 验证码错误或已过期 |
| REMEMBER_TOKEN_INVALID | 401 | 记住登录令牌无效、已过期或已撤销 |
| ACCOUNT_DISABLED | 403 | 账号已禁用 |
| FORBIDDEN | 403 | 无操作权限 |
| CSRF_FAILED | 403 | Origin/Referer 或 CSRF 校验失败 |
| NOT_FOUND | 404 | 资源不存在或不可见 |
| CONFLICT | 409 | 通用业务冲突 |
| DUPLICATE_EMAIL | 409 | 邮箱已存在 |
| DUPLICATE_KB_NAME | 409 | 知识库名称已存在 |
| DUPLICATE_DOCUMENT | 409 | 同知识库文件哈希重复，`details` 返回已有文档 |
| DUPLICATE_MEMBER | 409 | 用户已是知识库成员 |
| LAST_ADMIN_REQUIRED | 409 | 不能移除/降级最后一个管理员 |
| KB_RECYCLED | 409 | 知识库在回收站，操作不可用 |
| KB_NOT_RECYCLED | 409 | 知识库不在回收站，不能恢复 |
| RECYCLE_EXPIRED | 410 | 回收站已过期，不能恢复 |
| DOCUMENT_BUSY | 409 | 文档正在处理，当前操作不允许 |
| TICKET_TERMINAL | 409 | 工单已关闭/取消，不能继续操作 |
| UNSUPPORTED_FILE_TYPE | 415 | 文件类型不在白名单 |
| FILE_TOO_LARGE | 413 | 文件超过 50MB |
| PAGE_LIMIT_EXCEEDED | 422 | PDF 超过 300 页 |
| RATE_LIMITED | 429 | 请求过于频繁 |
| MODEL_TIMEOUT | 504 | 模型调用超时 |
| MODEL_UNAVAILABLE | 503 | 模型网关不可用 |
| INTERNAL_ERROR | 500 | 未预期错误 |
| SERVICE_UNAVAILABLE | 503 | 数据库/Redis/Qdrant 等依赖不可用 |

### 3.5 参数校验规则

- 所有客户端输入必须服务端校验，前端校验仅用于体验。
- 字符串：长度上限、去空白、枚举白名单；不接受控制字符。
- 数值：ID 为正整数；页码/页大小/文件大小范围校验；超过 `BIGINT` 范围拒绝。
- 日期：ISO 8601；结束时间不得早于开始时间。
- 数组：限制元素个数；角色、知识库 ID 等去重后校验。
- 枚举：只接受数据库状态字典或接口明确列出的值。
- 文件：扩展名与 MIME 双重校验；PDF 精确页数；单文件 ≤50MB。
- 校验失败返回 422，`details` 指出字段路径和原因；不得返回 Pydantic 原始堆栈。

---

## 4. 认证、会话与权限

### 4.1 令牌与 Cookie

| 项目 | 约定 |
|---|---|
| access token | JWT，短期有效（默认 30 分钟，配置项 `ACCESS_TOKEN_MINUTES`），前端仅存内存 |
| refresh token | 不透明随机串，HttpOnly + Secure + SameSite=Lax；默认 14 天，配置项 `REFRESH_TOKEN_DAYS` |
| remember token | 不透明随机串，仅密码登录成功后返回；默认 30 天，配置项 `REMEMBER_TOKEN_DAYS`；服务端存 SHA-256 摘要，前端可在 localStorage 保存并用于账号快速切换；不保存密码 |
| refresh Cookie | 名称 `zhihang_refresh`；`Path=/api/v1/auth`；生产仅 HTTPS |
| JWT claims | `sub`（用户 ID）、`jti`、`iat`、`exp`、`type=access`、`ver`（token_version）；不把角色写入 token |
| 密码 | Argon2id 摘要；接口永不返回 `password_hash` |
| 刷新轮换 | 每次刷新签发新 refresh token，旧 token 立即失效 |
| 登出 | 删除 refresh 会话；当前 access token 的 `jti` 写入 Redis 拒绝名单至过期 |
| 禁用账号 | 立即生效：`users.status=disabled`、`users.token_version + 1`、撤销全部 refresh 会话、清除权限缓存；JWT 的 `ver` 与数据库不一致时拒绝，重新启用后旧 token 仍无效 |
| 修改/重置密码 | `users.token_version + 1`，撤销全部 refresh 会话；旧 access token 因 `ver` 不匹配立即失效，要求重新登录 |
| CSRF | refresh/logout/forget 校验 `Origin`/`Referer` 白名单；Cookie SameSite=Lax；生产同源部署，不使用跨站 Cookie |

> 禁用账号的“立即全部失效”为已确认规则；通过 `users.status` + `users.token_version` + Redis 会话/缓存实现。
>
> CORS 仅允许配置的前端 Origin，启用 credentials；禁止 `*` 通配符。生产通过 Nginx 同源代理，开发环境单独配置白名单。

### 4.2 认证流程

1. `GET /auth/captcha` 获取图形验证码；`POST /auth/login` 校验验证码、邮箱/手机号、密码与账号状态，签发 access token、remember token 并设置 refresh Cookie。
2. 业务请求使用 `Authorization: Bearer <access_token>`。
3. access token 过期后调用 `POST /auth/refresh`，服务端校验 refresh Cookie 并轮换。
4. 任意业务请求发现账号 `disabled`，返回 403 `ACCOUNT_DISABLED`。
5. `POST /auth/logout` 撤销 refresh 会话并清理 Cookie；remember token 保留，便于下次快速切换账号。
6. 最近账号快速切换：`POST /auth/switch` 校验 remember token 与验证码后签发新的 access token 与 refresh Cookie；`POST /auth/forget` 撤销单个 remember token；用户在登录页清空最近账号时前端逐个撤销。
7. 用户通过 `POST /auth/change-password` 修改密码；管理员通过 `POST /accounts/{user_id}/reset-password` 重置密码。成功后递增 `token_version`、撤销该用户全部会话，并使 remember token 因版本不匹配失效，要求重新登录。

### 4.3 角色与权限矩阵

角色码与数据库 `user_roles.role_code` 一致：`user`、`kb_admin`、`agent`、`global_admin`。多角色权限取并集；所有已认证用户拥有基础用户能力。

| 能力 | user | kb_admin | agent | global_admin |
|---|---|---|---|---|
| 提问、搜索、查看本人历史/反馈 | ✓ | ✓ | ✓ | ✓ |
| 创建/查看/取消本人工单 | ✓ | ✓ | ✓ | ✓ |
| 查看全部工单 | — | ✓ | ✓ | ✓（只读） |
| 回复用户/关闭工单/写内部备注 | — | — | ✓ | — |
| 查看内部备注 | — | ✓ | ✓ | ✓ |
| 创建知识库 | — | ✓ | — | ✓ |
| 管理知识库/文档/成员 | — | 仅 `is_admin=true` 的库 | — | 全部 |
| 查看有权文档 | 成员库 | 成员库 | 成员库 | 全部 |
| 反馈洞察 | — | 所管理知识库 | 全部 | 全部 |
| 查看全部历史 | — | — | — | ✓（只读） |
| 账号与角色管理 | — | — | — | ✓ |

补充规则：

- 知识库管理权限 = 用户拥有 `kb_admin` 角色 **且** 在该知识库的 `knowledge_base_members.is_admin=true`；全局管理员不受限。该组合为已确认规则。
- `agent` 只能看自己通过成员关系有权访问的知识库文档；不能上传/替换/删除/重索引/转交负责人。
- `global_admin` 对工单处理只读：不能回复、关闭、写内部备注、添加附件；即使同时拥有 `agent` 角色，也按“全局管理员只读优先”处理。
- 全局管理员作为创建人时，仍可按基础用户能力创建、补充和取消自己的工单；这不视为处理他人工单。
- 知识库管理员对工单只读：可以查看全部工单和内部备注，但不能回复/关闭/取消他人工单。
- 普通用户只能操作自己创建的工单；创建人可在终态前取消。
- 反馈可见范围：`agent` 与 `global_admin` 全部；`kb_admin` 按引用快照知识点或关联工单知识点过滤，任一属于其管理知识库即可见。
- 历史可见范围：本人；`global_admin` 可查看全部，默认排除用户已隐藏记录，可显式 `include_hidden=true` 查看但只读。

### 4.4 资源可见性与 404 规则

- 对无权读取的资源返回 404，避免泄露资源是否存在。
- 对可见资源执行无权动作返回 403，例如客服尝试管理文档、全局管理员尝试回复工单。
- 知识库、文档、反馈、历史的权限过滤必须在 SQL/向量查询层完成；返回引用前再次校验来源知识库。
- 前端隐藏按钮只作为体验优化，服务端仍必须校验。

### 4.5 权限校验顺序

1. 认证：校验 access token、`jti` 拒绝名单、用户存在且 `status=active`，并校验 JWT `ver` 与 `users.token_version` 一致。
2. 加载角色、知识库成员关系与能力；Redis 缓存需在角色/成员/禁用变化时失效。
3. 读取资源并判断可见性；不可见返回 404。
4. 判断动作权限；不满足返回 403。
5. 执行字段级过滤：内部备注、他人历史、`password_hash`、`file_key` 永不返回。
6. 敏感动作写审计日志并提交事务。

---

## 5. 共享响应对象

以下对象在多个接口复用；字段全部来自数据库或明确标注为派生字段。响应不返回 `password_hash`、`file_key`、数据库内部错误。

### 5.1 UserRef / UserBrief

UserRef（仅展示身份，不暴露邮箱）：

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 用户 ID |
| name | string | 姓名 |

UserBrief（管理端/本人信息）：

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 用户 ID |
| name | string | 姓名 |
| email | string | 邮箱 |
| phone | string/null | 手机号 |
| avatar_key | string/null | 头像键；预设值或 `custom:<token>` |
| status | string | active / disabled |

### 5.2 AccountDetail

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 用户 ID |
| name | string | 姓名 |
| email | string | 邮箱 |
| phone | string/null | 手机号 |
| avatar_key | string/null | 头像键；预设值或 `custom:<token>` |
| status | string | active / disabled |
| roles | string[] | 全局角色码 |
| knowledge_base_memberships | array | `{ knowledge_base_id, knowledge_base_name, is_admin, joined_at }`（派生；详情） |
| knowledge_base_count | integer | 所属 active 知识库数（派生） |
| admin_knowledge_base_count | integer | 担任管理员的 active 知识库数（派生） |
| disabled_at | string/null | 禁用时间 |
| disabled_by_user_id | integer/null | 执行禁用的管理员 |
| created_at | string | 创建时间 |
| updated_at | string | 更新时间 |

### 5.3 KnowledgeBase

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 知识库 ID |
| name | string | 名称 |
| description | string | 描述 |
| color | string | 颜色 |
| status | string | active / recycled / purged |
| created_by_user_id | integer | 创建人 |
| created_by_name | string | 创建人姓名（派生） |
| deleted_by_user_id | integer/null | 删除人 |
| deleted_by_name | string/null | 删除人姓名（派生） |
| deleted_at | string/null | 删除时间 |
| purge_at | string/null | 自动永久删除时间 |
| remaining_days | integer/null | 回收站剩余天数（派生，向上取整） |
| document_count | integer | 文档数（派生） |
| member_count | integer | 成员数（派生） |
| is_admin | boolean | 当前用户是否该库管理员（派生） |
| can_manage | boolean | 当前用户是否可管理该库（派生） |
| created_at | string | 创建时间 |
| updated_at | string | 更新时间 |

### 5.4 KnowledgeBaseMember

| 字段 | 类型 | 说明 |
|---|---|---|
| user_id | integer | 用户 ID |
| name | string | 姓名（派生） |
| email | string | 邮箱（派生） |
| status | string | 用户状态（派生） |
| is_admin | boolean | 是否知识库管理员 |
| joined_at | string | 加入时间 |

### 5.5 Document

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 文档 ID |
| knowledge_base_id | integer | 知识库 ID |
| knowledge_base_name | string | 知识库名称（派生） |
| title | string | 标题 |
| source | string | 来源（上传/外部系统/自编等）；默认为空字符串 |
| doc_type | string | PDF / DOCX / MD |
| version | string | 版本 |
| size_bytes | integer | 文件大小 |
| page_count | integer/null | PDF 页数；DOCX/MD 为 null |
| owner_user_id | integer | 负责人 ID |
| owner_name | string | 负责人姓名（派生） |
| created_by_user_id | integer | 上传人 |
| created_by_name | string | 上传人姓名（派生） |
| status | string | pending / parsing / success / failed |
| error_message | string/null | 失败原因（用户可读摘要，不含路径/堆栈等内部信息） |
| indexed_at | string/null | 索引完成时间 |
| is_updating | boolean | 是否有替换/重索引任务进行中（派生） |
| latest_job | ProcessingJob/null | 最近处理任务（派生；详情接口返回） |
| created_at | string | 创建时间 |
| updated_at | string | 更新时间 |

### 5.6 DocumentSection

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 章节 ID |
| document_id | integer | 文档 ID |
| title | string | 章节标题 |
| page_from | integer/null | 起始页 |
| page_to | integer/null | 结束页 |
| order_index | integer | 顺序 |
| content | string | 章节正文；仅详情接口返回 |

### 5.7 ProcessingJob

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 任务 ID |
| document_id | integer | 文档 ID |
| status | string | queued / running / success / failed |
| step | string | parse / ocr / chunk / embed / index |
| attempt | integer | 尝试次数 |
| error | string/null | 错误摘要 |
| started_at | string/null | 开始时间 |
| finished_at | string/null | 结束时间 |
| created_at | string | 创建时间 |

### 5.8 QAThread

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 会话 ID |
| title | string | 标题 |
| pinned | boolean | 是否置顶 |
| message_count | integer | 消息数（派生） |
| last_message_at | string/null | 最近消息时间 |
| created_at | string | 创建时间 |
| updated_at | string | 更新时间 |

### 5.9 QAMessage

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 消息 ID |
| thread_id | integer | 会话 ID |
| message_role | string | user / assistant / system |
| message_type | string | text / answer / weak / refusal / clarify / ticket |
| content | string | 正文 |
| payload_json | object/null | 结构化回答/引用/动作 |
| request_id | string/null | 关联问答请求 |
| created_at | string | 创建时间 |

### 5.10 CitationSnapshot

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 快照 ID |
| qa_run_id | integer/null | 来源问答 |
| ticket_id | integer/null | 关联工单 |
| document_id | integer/null | 原文档；可能已删除 |
| doc_title | string | 当时文档标题 |
| knowledge_base_id | integer/null | 当时知识库 |
| knowledge_base_name | string | 当时知识库名 |
| section_title | string | 章节 |
| page | integer/null | 页码 |
| snippet | string | 原文片段 |
| doc_version | string | 当时版本 |
| owner_name | string | 当时负责人 |
| doc_status_at_capture | string | 当时文档状态 |
| doc_updated_at | string | 当时文档最后更新时间（快照） |
| doc_status_display | string | 展示状态：normal / updated / deleted（派生；对比当前文档） |
| knowledge_base_status_display | string | 知识库展示状态：active / recycled / deleted（派生） |
| captured_at | string | 快照时间 |

> `doc_status_display` 计算规则：文档不存在 → `deleted`；文档版本不同或 `updated_at` 晚于快照 `doc_updated_at` → `updated`；否则 `normal`。`knowledge_base_status_display`：知识库不存在 → `deleted`；recycled → `recycled`；active → `active`。

### 5.11 Ticket

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 工单 ID |
| subject | string | 标题 |
| question | string | 原始问题（详情） |
| status | string | pending / replied / closed / cancelled |
| source | string | auto / manual |
| creator_user_id | integer | 创建人 |
| creator_name | string | 创建人姓名（派生） |
| knowledge_base_id | integer/null | 关联知识库 |
| knowledge_base_name | string | 知识库存在时优先当前名称；知识库已删除/不存在时使用创建时快照 |
| qa_run_id | integer/null | 来源问答 |
| reason | string | 转人工原因（详情） |
| scope_text | string | 检索范围（详情） |
| last_message_preview | string | 当前用户可见的最近消息摘要（派生）；普通用户排除内部备注 |
| has_unread_notification | boolean | 当前用户是否有该工单未读通知（派生） |
| closed_at | string/null | 关闭时间（详情） |
| cancelled_at | string/null | 取消时间（详情） |
| created_at | string | 创建时间 |
| updated_at | string | 更新时间 |

### 5.12 TicketMessage

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 消息 ID |
| ticket_id | integer | 工单 ID |
| qa_run_id | integer/null | 合并工单时关联的后续问答运行 |
| sender_user_id | integer/null | 发送人；系统消息为 null |
| sender_name | string/null | 发送人姓名（派生） |
| body | string | 正文 |
| internal | boolean | 是否内部备注 |
| attachments | TicketAttachment[] | 该消息附件（派生） |
| created_at | string | 创建时间 |

### 5.13 TicketAttachment

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 附件 ID |
| ticket_id | integer | 工单 ID |
| ticket_message_id | integer/null | 关联消息 |
| uploader_user_id | integer | 上传人 |
| uploader_name | string | 上传人姓名（派生） |
| file_name | string | 文件名 |
| file_size_bytes | integer/null | 文件大小 |
| content_type | string/null | MIME 类型 |
| has_file | boolean | 是否已保存真实文件（派生；第一版为 false） |
| created_at | string | 创建时间 |

### 5.14 Notification

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 通知 ID |
| ticket_id | integer/null | 关联工单 |
| ticket_subject | string/null | 工单标题（派生） |
| event_type | string | ticket_created / agent_replied / ticket_closed / ticket_cancelled |
| read_at | string/null | 已读时间 |
| created_at | string | 创建时间 |

### 5.15 Feedback

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 反馈 ID |
| user_id | integer | 用户 |
| user_name | string | 用户姓名（派生） |
| qa_run_id | integer | 问答运行 |
| rating | string | up / down |
| reason | string | 原因；未填写为空字符串 |
| created_at | string | 创建时间 |
| updated_at | string | 更新时间 |

管理端扩展字段：`question`、`outcome`、`citations`、`knowledge_bases`（均派生）。

### 5.16 HistoryItem / HistoryDetail

HistoryItem：

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | `qa_runs.id` |
| request_id | string | 请求 ID |
| thread_id | integer/null | 会话 |
| question | string | 原问题 |
| clarification | string | 补充信息 |
| context_question | string | 追问来源 |
| classification | string/null | 问题分类 |
| outcome | string | answer / weak / refusal / escalated |
| answer_preview | string | 回答摘要（派生） |
| knowledge_bases | array | `{ id, name }` 引用来源知识库（派生） |
| feedback_rating | string/null | up / down（派生） |
| ticket_id | integer/null | 关联工单（派生） |
| hidden | boolean | 是否已被用户隐藏（管理端派生） |
| hidden_reason | string/null | user_delete / regenerated（管理端） |
| created_at | string | 创建时间 |

HistoryDetail 额外返回：`answer_text`、`answer_payload_json`、`workflow_json`（脱敏）、`latency_ms`、`hidden_reason`、`citations`、`feedback`、`ticket`。

### 5.17 HomeSummary

| 字段 | 类型 | 说明 |
|---|---|---|
| role_views | string[] | 当前用户拥有的视角（user / agent / kb_admin / global_admin），按优先级排序；首页按并集返回有权限的段 |
| knowledge_scope | KnowledgeBase[] | 当前用户可访问知识库（精简字段） |
| quick_questions | string[] | 高频问题（派生） |
| ticket_summary | object/null | 按角色返回的工单统计 |
| ticket_dynamics | Ticket[]/null | 最近工单动态 |
| recent_runs | HistoryItem[]/null | 最近问答 |
| document_health | object/null | total / ready / parsing / failed |
| feedback_summary | object/null | total / up / down / up_rate |
| account_summary | object/null | total / active / disabled / role_counts |

未授权字段不出现在响应中；数字均为全量口径，不受列表页当前筛选影响。

---

## 6. API 清单

### 6.1 M01 身份、角色与权限

| 方法 | 路径 | 用途 | 权限 | 阶段 |
|---|---|---|---|---|
| GET | `/auth/captcha` | 获取登录图形验证码 | 匿名 | 第一阶段 |
| POST | `/auth/login` | 邮箱或手机号密码登录（必须携带验证码），签发 access token、remember token 与 refresh Cookie | 匿名 | 第一阶段 |
| POST | `/auth/switch` | 使用 remember token + 验证码快速切换账号 | 匿名（持有效 remember token） | 第一阶段 |
| POST | `/auth/forget` | 撤销指定 remember token | 匿名（持该 token） | 第一阶段 |
| POST | `/auth/refresh` | 使用 refresh Cookie 换取新 access token | 持有效 refresh | 第一阶段 |
| POST | `/auth/logout` | 退出并撤销 refresh 会话 | 登录 | 第一阶段 |
| GET | `/auth/me` | 当前用户、角色、能力与可访问知识库 | 登录 | 第一阶段 |
| PATCH | `/auth/me` | 更新当前用户昵称与头像预设 | 登录 | 第一阶段 |
| POST | `/auth/me/avatar` | 上传当前用户自定义头像 | 登录 | 第一阶段 |
| GET | `/avatars/{token}` | 读取自定义头像图片 | 匿名（令牌不可猜测） | 第一阶段 |
| POST | `/auth/change-password` | 当前用户修改密码 | 登录 | 第一阶段 |
| GET | `/accounts` | 账号列表 | global_admin | 第一阶段 |
| POST | `/accounts` | 创建账号并分配角色 | global_admin | 第一阶段 |
| GET | `/accounts/{user_id}` | 账号详情与知识库成员关系 | global_admin | 第一阶段 |
| PUT | `/accounts/{user_id}/roles` | 整体替换账号全局角色 | global_admin | 第一阶段 |
| PATCH | `/accounts/{user_id}/status` | 启用/禁用账号 | global_admin | 第一阶段 |
| POST | `/accounts/{user_id}/reset-password` | 管理员重置账号密码 | global_admin | 第一阶段 |

### 6.2 M03/M04 知识库、成员与文档

| 方法 | 路径 | 用途 | 权限 | 阶段 |
|---|---|---|---|---|
| GET | `/knowledge-bases` | 知识库列表（管理范围/可访问范围） | 登录 | 第一阶段 |
| POST | `/knowledge-bases` | 创建知识库 | global_admin / kb_admin | 第一阶段 |
| GET | `/knowledge-bases/{kb_id}` | 知识库详情 | 可访问 | 第一阶段 |
| PATCH | `/knowledge-bases/{kb_id}` | 修改名称、描述、颜色 | 可管理 | 第一阶段 |
| POST | `/knowledge-bases/{kb_id}/recycle` | 删除知识库并进入回收站 | 可管理 | 第一阶段 |
| POST | `/knowledge-bases/{kb_id}/restore` | 从回收站恢复 | 可管理 | 第一阶段 |
| GET | `/knowledge-bases/{kb_id}/members` | 成员列表 | 可管理 | 第一阶段 |
| POST | `/knowledge-bases/{kb_id}/members` | 添加成员/设为管理员 | 可管理 | 第一阶段 |
| PATCH | `/knowledge-bases/{kb_id}/members/{user_id}` | 调整成员管理员标记 | 可管理 | 第一阶段 |
| DELETE | `/knowledge-bases/{kb_id}/members/{user_id}` | 移除成员 | 可管理 | 第一阶段 |
| GET | `/knowledge-bases/{kb_id}/member-candidates` | 添加成员时的用户候选搜索 | 可管理 | 第一阶段 |
| GET | `/knowledge-bases/{kb_id}/documents` | 文档列表 | 可访问 | 第一阶段 |
| POST | `/knowledge-bases/{kb_id}/documents` | 上传单个文档 | 可管理 | 第一阶段 |
| GET | `/documents` | 全部可访问文档列表 | 可访问 | 第一阶段 |
| GET | `/documents/summary` | 文档状态汇总 | 可访问 | 第一阶段 |
| GET | `/documents/{document_id}` | 文档详情与最近任务 | 可访问 | 第一阶段 |
| PATCH | `/documents/{document_id}` | 修改标题/版本/负责人 | 可管理 | 第一阶段 |
| DELETE | `/documents/{document_id}` | 永久删除文档 | 可管理 | 第一阶段 |
| PUT | `/documents/{document_id}/file` | 替换文档文件 | 可管理 | 第一阶段 |
| POST | `/documents/{document_id}/reindex` | 触发重新索引 | 可管理 | 第一阶段 |
| POST | `/documents/{document_id}/retry` | 重试失败任务 | 可管理 | 第一阶段 |
| GET | `/documents/{document_id}/sections` | 章节列表 | 可访问 | 第一阶段 |
| GET | `/documents/{document_id}/sections/{section_id}` | 章节详情 | 可访问 | 第一阶段 |
| GET | `/documents/{document_id}/file` | 下载原文件 | 可访问 | 第一阶段 |
| GET | `/documents/{document_id}/jobs` | 处理任务记录 | 可管理 | 第一阶段 |

### 6.3 M08 搜索与推荐

| 方法 | 路径 | 用途 | 权限 | 阶段 |
|---|---|---|---|---|
| GET | `/search/documents` | 按权限搜索成功文档的章节/片段 | 登录 | 第二阶段 |
| GET | `/qa/suggestions` | 当前可访问知识库的高频可回答问题 | 登录 | 第二阶段 |

### 6.4 M05 问答与会话

| 方法 | 路径 | 用途 | 权限 | 阶段 |
|---|---|---|---|---|
| GET | `/qa/threads` | 当前用户会话列表 | 登录 | 第二阶段 |
| POST | `/qa/threads` | 新建会话 | 登录 | 第二阶段 |
| PATCH | `/qa/threads/{thread_id}` | 重命名/置顶 | 本人 | 第二阶段 |
| DELETE | `/qa/threads/{thread_id}` | 删除会话 | 本人 | 第二阶段 |
| GET | `/qa/threads/{thread_id}/messages` | 会话消息 | 本人 | 第二阶段 |
| POST | `/qa/ask` | 发起问答，SSE 流式返回 | 登录 | 第二阶段 |
| POST | `/qa/requests/{request_id}/stop` | 停止正在生成的回答 | 本人 | 第二阶段 |
| POST | `/qa/runs/{run_id}/regenerate` | 重新生成，SSE 流式返回 | 本人 | 第二阶段 |

### 6.5 M06 工单与通知

| 方法 | 路径 | 用途 | 权限 | 阶段 |
|---|---|---|---|---|
| GET | `/tickets` | 工单列表与筛选 | 登录（按角色范围） | 第二阶段 |
| POST | `/tickets` | 手动创建工单 | 登录 | 第二阶段 |
| GET | `/tickets/{ticket_id}` | 工单详情、上下文、引用 | 可见范围 | 第二阶段 |
| GET | `/tickets/{ticket_id}/messages` | 消息列表 | 可见范围 | 第二阶段 |
| POST | `/tickets/{ticket_id}/messages` | 用户补充/客服回复或内部备注 | 按角色 | 第二阶段 |
| POST | `/tickets/{ticket_id}/attachments` | 添加工单附件元数据 | 创建人/客服 | 第二阶段 |
| POST | `/tickets/{ticket_id}/cancel` | 创建人取消工单 | 创建人 | 第二阶段 |
| POST | `/tickets/{ticket_id}/close` | 客服关闭工单 | agent | 第二阶段 |
| GET | `/notifications` | 当前用户通知列表 | 登录 | 第二阶段 |
| GET | `/notifications/unread-count` | 未读数 | 登录 | 第二阶段 |
| POST | `/notifications/{notification_id}/read` | 标记单条已读 | 本人 | 第二阶段 |
| POST | `/notifications/read-all` | 全部已读 | 登录 | 第二阶段 |

### 6.6 M07 反馈

| 方法 | 路径 | 用途 | 权限 | 阶段 |
|---|---|---|---|---|
| PUT | `/qa/runs/{run_id}/feedback` | 提交/切换反馈 | 本人 | 第二阶段 |
| DELETE | `/qa/runs/{run_id}/feedback` | 取消反馈 | 本人 | 第二阶段 |
| GET | `/feedback` | 反馈明细列表 | agent / kb_admin / global_admin | 第二阶段 |
| GET | `/feedback/{feedback_id}` | 反馈详情 | 同上 | 第二阶段 |
| GET | `/feedback/stats` | 反馈统计 | 同上 | 第二阶段 |

### 6.7 M08 历史

| 方法 | 路径 | 用途 | 权限 | 阶段 |
|---|---|---|---|---|
| GET | `/history` | 历史列表 | 本人；global_admin 全部 | 第二阶段 |
| GET | `/history/{run_id}` | 历史详情 | 本人；global_admin 只读 | 第二阶段 |
| DELETE | `/history/{run_id}` | 删除单条历史（写 hidden_at） | 本人 | 第二阶段 |
| DELETE | `/history` | 清空本人历史（写 hidden_at） | 本人 | 第二阶段 |
| GET | `/history/export` | 导出本人历史 JSON | 本人 | 第二阶段 |

### 6.8 M02 首页与运行支撑

| 方法 | 路径 | 用途 | 权限 | 阶段 |
|---|---|---|---|---|
| GET | `/home/summary` | 角色化首页聚合数据 | 登录 | 第二阶段（文档健康可先真实） |
| GET | `/health` | 存活检查 | 内部 | 第一阶段 |
| GET | `/api/v1/health` | 依赖就绪检查 | 内部 | 第一阶段 |

---

## 7. 接口详细设计

> 下列接口默认省略 `/api/v1` 前缀与统一响应包裹；响应字段指 `data` 内容。

### 7.1 认证

#### 7.1.1 POST `/auth/login`

**用途**：邮箱或手机号密码登录，校验图形验证码后签发 access token 并设置 refresh Cookie。

**权限**：匿名。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| account | string | 是 | — | 1–255；邮箱格式，或中国大陆手机号（允许 `+86`、空格、短横线） |
| password | string | 是 | — | 1–128，不做登录侧强度校验 |
| captcha_id | string | 是 | — | 由 `GET /auth/captcha` 返回的一次性 ID |
| captcha_code | string | 是 | — | 4 位图形验证码，不区分大小写 |

**响应 200**

| 字段 | 类型 | 说明 |
|---|---|---|
| access_token | string | JWT |
| token_type | string | 固定 `Bearer` |
| expires_in | integer | access token 有效秒数，默认 1800（由配置决定） |
| remember_token | string | 记住登录令牌，仅密码登录返回；30 天有效，用于 `POST /auth/switch` |
| remember_expires_in | integer | remember token 有效秒数，默认 2592000 |
| user | object | `{ id, name, email, phone, avatar_key, status, roles }`；`phone`/`avatar_key` 可为 `null` |

响应头：`Set-Cookie: zhihang_refresh=...; HttpOnly; Secure; SameSite=Lax; Path=/api/v1/auth`。

**业务规则**

- 所有登录请求必须携带有效验证码；验证码由服务端生成并以 5 分钟 TTL 存储，校验一次后立即失效，错误或过期返回 400 `CAPTCHA_INVALID`。
- `account` 含 `@` 时按邮箱匹配，否则按手机号匹配；邮箱转小写，手机号去除空格/短横线与 `+86` 前缀。
- 账号不存在、密码错误统一返回 401 `INVALID_CREDENTIALS`，不泄露账号是否存在。
- 账号 `disabled` 返回 403 `ACCOUNT_DISABLED`。
- 登录成功撤销该用户此前的 refresh 会话或按策略保留；本项目默认单设备单会话，登录时撤销旧 refresh。
- 登录成功同时签发 remember token；数据库仅保存其 SHA-256 摘要、`token_version` 快照与到期时间，响应中一次性返回明文，服务端不保存明文。
- 前端不得持久化密码；最近账号仅保存 remember token、账号与显示名；令牌撤销或过期后回退到密码登录。
- 登录失败与成功均记审计/安全日志，不记录明文密码、验证码与 remember token。
- 限流：同一 IP+账号 5 次/分钟，同一 IP 20 次/分钟。

**错误**：400 `CAPTCHA_INVALID`、401 `INVALID_CREDENTIALS`、403 `ACCOUNT_DISABLED`、422 `VALIDATION_ERROR`、429 `RATE_LIMITED`、503 `SERVICE_UNAVAILABLE`（Redis 不可用）。

#### 7.1.2 POST `/auth/refresh`

**用途**：使用 HttpOnly refresh Cookie 换取新 access token，并轮换 refresh token。

**权限**：持有有效 refresh Cookie。

**请求体**：无。

**响应 200**：同登录的 `access_token`、`token_type`、`expires_in`、`user`；同时设置新的 refresh Cookie。

**业务规则**

- 校验 Cookie 签名/随机串、Redis 会话、用户状态；账号禁用或会话撤销返回 401。
- 每次刷新旧 refresh 立即失效；检测到旧 token 重放时撤销该用户全部 refresh 会话。
- 校验 `Origin`/`Referer` 白名单；失败返回 403 `CSRF_FAILED`。
- 不返回 refresh token 明文给前端脚本。

**错误**：401 `UNAUTHORIZED`、403 `ACCOUNT_DISABLED`/`CSRF_FAILED`。

#### 7.1.3 POST `/auth/logout`

**用途**：退出当前会话。

**权限**：登录或持 refresh Cookie。

**请求体**：无。

**响应 200**：`{ "logged_out": true }`；清除 refresh Cookie。

**业务规则**

- 删除 refresh 会话；若请求携带 access token，将其 `jti` 写入 Redis 拒绝名单至 `exp`。
- 重复退出幂等返回 200。
- 不因 Cookie 缺失返回错误。

#### 7.1.4 GET `/auth/me`

**用途**：返回当前用户身份、角色、能力与可访问知识库，供前端初始化。

**权限**：登录。

**响应 200**

| 字段 | 类型 | 说明 |
|---|---|---|
| user | UserBrief | 当前用户 |
| roles | string[] | 角色码 |
| capabilities | object | 见下表 |
| knowledge_bases | array | `{ id, name, is_admin, can_manage }`，仅 active |

`capabilities` 字段（均为派生布尔值）：

| 字段 | 说明 |
|---|---|
| account_manage | 可管理账号 |
| kb_create | 可创建知识库 |
| kb_manage_all | 可管理全部知识库 |
| ticket_read_all | 可查看全部工单 |
| ticket_reply | 可回复用户 |
| ticket_close | 可关闭工单 |
| feedback_read_all | 可查看全部反馈 |
| feedback_read_managed_kb | 可查看所管理知识库反馈 |
| history_read_all | 可查看全部历史 |

**业务规则**：角色、成员关系、禁用状态变化后，下一次请求必须反映最新结果；不得只依赖前端缓存。

#### 7.1.5 POST `/auth/change-password`

**用途**：当前登录用户修改自己的密码。

**权限**：登录。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| current_password | string | 是 | — | 1–128 |
| new_password | string | 是 | — | 8–128；不得与当前密码相同 |

**响应 200**：`{ "changed": true }`；清除 refresh Cookie。

**业务规则**

- 校验当前密码，错误返回 401 `INVALID_CREDENTIALS`；新密码不符合规则或与旧密码相同返回 422 `VALIDATION_ERROR`。
- 更新 `users.password_hash` 与 `users.updated_at`；不新增数据库字段。
- 成功后递增 `users.token_version`、撤销该用户全部 refresh 会话；当前 access token 因 `ver` 不匹配立即失效，用户需重新登录。
- 写安全日志；不记录明文密码。管理员重置密码见 7.2.6。

**错误**：401（当前密码错误）、422、429。

#### 7.1.6 GET `/auth/captcha`

**用途**：获取登录用图形验证码；所有 `POST /auth/login` 请求必须携带。

**权限**：匿名。

**响应 200**

| 字段 | 类型 | 说明 |
|---|---|---|
| captcha_id | string | 一次性验证码 ID，登录时回传 |
| image | string | `data:image/png;base64,...` 图片数据（答案不以文本形式返回） |
| expires_in | integer | 有效秒数，默认 300 |

**业务规则**

- 验证码答案只存 Redis（5 分钟 TTL），不在响应中返回；校验成功或失败后立即删除，一次有效。
- 前端登录失败后应重新获取验证码。
- Redis 不可用时返回 503 `SERVICE_UNAVAILABLE`。

**错误**：503 `SERVICE_UNAVAILABLE`。

#### 7.1.7 POST `/auth/switch`

**用途**：使用密码登录时下发的 remember token 快速切换回历史账号，无需重新输入密码；按现有规则仍必须携带图形验证码。

**权限**：匿名；需持有有效 remember token。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| remember_token | string | 是 | — | 密码登录返回的不透明令牌 |
| captcha_id | string | 是 | — | 由 `GET /auth/captcha` 返回的一次性 ID |
| captcha_code | string | 是 | — | 4 位图形验证码，不区分大小写 |

**响应 200**：同登录的 `access_token`、`token_type`、`expires_in`、`user`；同时设置新的 refresh Cookie。不再次返回 remember token。

**业务规则**

- 先校验验证码，再按 SHA-256 摘要查找 remember token；验证码错误返回 400 `CAPTCHA_INVALID`。
- 令牌不存在、已过期、已撤销，或 `user_token_version` 与用户当前版本不一致时返回 401 `REMEMBER_TOKEN_INVALID`；无效记录会被清理。
- 用户 `disabled` 返回 403 `ACCOUNT_DISABLED`。
- 成功后更新 `last_used_at`，并按登录规则签发 access token 与 refresh Cookie。
- 限流：同一 IP + 令牌 5 次/分钟，同一 IP 20 次/分钟；失败不区分令牌不存在或已失效。

**错误**：400 `CAPTCHA_INVALID`、401 `REMEMBER_TOKEN_INVALID`、403 `ACCOUNT_DISABLED`、422 `VALIDATION_ERROR`、429 `RATE_LIMITED`、503 `SERVICE_UNAVAILABLE`。

#### 7.1.8 POST `/auth/forget`

**用途**：撤销指定 remember token（登录页“清空最近登录”或移除单个账号时调用）。

**权限**：匿名；需持有该 remember token。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| remember_token | string | 是 | — | 待撤销的不透明令牌 |

**响应 200**：`{ "forgotten": true }`。

**业务规则**

- 按摘要删除记录；令牌不存在时幂等返回成功，避免泄露令牌有效性。
- 校验 `Origin`/`Referer` 白名单，失败返回 403 `CSRF_FAILED`。
- 撤销只影响 remember token，不影响当前 refresh 会话与其他账号令牌。

**错误**：403 `CSRF_FAILED`、422 `VALIDATION_ERROR`。

#### 7.1.9 PATCH `/auth/me`

**用途**：更新当前用户昵称，或选择预设头像。

**权限**：登录。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| name | string | 是 | — | 1–80，去空白非空 |
| avatar_key | string/null | 否 | 保持不变 | 预设头像键或 null；省略时保持当前自定义头像 |

**响应 200**：`MeData`（同 `GET /auth/me`）。

**业务规则**：省略 `avatar_key` 不修改头像；显式 `null` 恢复姓名首字；变更写审计日志；不进入文件下载。

**错误**：401、422。

#### 7.1.10 POST `/auth/me/avatar`

**用途**：上传当前用户自定义头像。

**权限**：登录。

**请求**：`multipart/form-data`，字段 `file` 必填。

**校验**：JPG/PNG/WebP；≤5MB；图片边长至少 16px；服务端裁剪为 512×512 并重新编码为 WebP，去除 EXIF。

**响应 200**：`MeData`。

**业务规则**：保存到上传目录 `avatars/<随机令牌>.webp`；`users.avatar_key` 更新为 `custom:<令牌>`；旧头像文件尽力清理；写审计日志。

**错误**：401、413 `FILE_TOO_LARGE`、415 `UNSUPPORTED_FILE_TYPE`、422、503。

#### 7.1.11 GET `/avatars/{token}`

**用途**：读取自定义头像图片。

**权限**：匿名；令牌由服务端随机生成，不可猜测。

**响应 200**：`image/webp` 二进制；`Cache-Control: public, max-age=31536000, immutable`。

**业务规则**：令牌格式不符或文件不存在返回 404；不暴露用户 ID 或存储路径。

**错误**：404。

### 7.2 账号与角色

> 以下接口仅 `global_admin` 可访问；普通角色返回 403，未认证返回 401。

#### 7.2.1 GET `/accounts`

**用途**：账号列表。

**查询参数**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| q | string | 否 | — | 1–200，匹配姓名/邮箱 |
| role_code | string | 否 | — | user / kb_admin / agent / global_admin |
| status | string | 否 | — | active / disabled |
| page | integer | 否 | 1 | ≥1 |
| page_size | integer | 否 | 20 | 1–100 |

**响应 200**：分页 `items` 为 AccountDetail 精简字段：`id,name,email,status,roles,knowledge_base_count,admin_knowledge_base_count,created_at`。

**业务规则**：按创建时间倒序；不返回密码摘要；邮箱搜索不区分大小写（数据库排序规则决定）。

#### 7.2.2 POST `/accounts`

**用途**：创建账号并分配全局角色。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| name | string | 是 | — | 1–80，去空白非空 |
| email | string | 是 | — | 1–255，邮箱格式，唯一 |
| password | string | 是 | — | 8–128 |
| role_codes | string[] | 否 | `["user"]` | 1–4 个合法角色，去重 |

**响应 201**：AccountDetail。

**业务规则**

- 邮箱唯一；重复返回 409 `DUPLICATE_EMAIL`。
- 新账号 `status=active`、`token_version=0`，默认无知识库成员关系。
- 创建账号写审计日志；不返回初始密码。
- 不提供自助注册、SSO、账号删除。
- 管理员可通过 7.2.6 重置账号密码；接口不返回初始密码或新密码明文。

#### 7.2.3 GET `/accounts/{user_id}`

**用途**：账号详情与知识库成员关系。

**响应 200**：AccountDetail。

**错误**：404 `NOT_FOUND`。

#### 7.2.4 PUT `/accounts/{user_id}/roles`

**用途**：整体替换账号全局角色。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| role_codes | string[] | 是 | — | 1–4 个合法角色，去重 |

**响应 200**：AccountDetail。

**业务规则**

- 整体替换，不在请求中的角色被移除。
- 不能移除系统中最后一个 active 的 `global_admin` 角色；否则 409 `LAST_ADMIN_REQUIRED`。
- 不能通过此接口修改自己的 `global_admin` 角色并造成系统无全局管理员。
- 角色变更立即生效；清除该用户权限缓存；不强制撤销 access token，但下一次请求按新角色判断。
- 若移除某用户的 `kb_admin` 角色，其在知识库中的 `is_admin=true` 标记保留，但因不满足“角色 + 成员标记”组合，不再产生管理权限；需要管理员另行调整成员标记。
- 写审计日志，记录变更前后角色。

#### 7.2.5 PATCH `/accounts/{user_id}/status`

**用途**：启用或禁用账号。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| status | string | 是 | — | active / disabled |

**响应 200**：AccountDetail。

**业务规则**

- 禁用：设置 `status=disabled`、`disabled_at=now`、`disabled_by_user_id=当前管理员`，递增 `token_version`；立即撤销该用户全部 refresh 会话、清除权限缓存。禁用期间，旧 access token 返回 403 `ACCOUNT_DISABLED`；重新启用后因 `ver` 不匹配返回 401 `TOKEN_EXPIRED`，不可复用。
- 启用：设置 `status=active`，清空 `disabled_at`、`disabled_by_user_id`；不恢复此前 refresh 会话；`token_version` 保留，旧 access token 仍无效，用户需重新登录。
- 不能禁用自己；不能禁用系统中最后一个 active 的 `global_admin`；违反返回 409 `LAST_ADMIN_REQUIRED`。
- 禁用不删除历史、工单、反馈、文档、成员关系。
- 写审计日志。

**错误**：404、409、422。

#### 7.2.6 POST `/accounts/{user_id}/reset-password`

**用途**：全局管理员重置指定账号密码。

**权限**：global_admin。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| new_password | string | 是 | — | 8–128 |

**响应 200**：`{ "reset": true }`。

**业务规则**

- 目标账号不存在返回 404；禁用账号也允许重置，重置不等于启用。
- 更新 `users.password_hash` 与 `users.updated_at`；不返回新密码明文，不提供“查看密码”。
- 递增目标用户 `token_version`，撤销全部 refresh 会话；旧 access token 立即失效。
- 写审计日志，记录操作者、目标用户、时间；不记录密码。
- 管理员重置自己的密码允许，但会立即退出。

**错误**：404、422。

### 7.3 知识库与成员

#### 7.3.1 GET `/knowledge-bases`

**用途**：按管理范围或可访问范围列出知识库。

**查询参数**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| scope | string | 否 | managed | managed / accessible |
| status | string | 否 | active | active / recycled |
| q | string | 否 | — | 1–200，匹配名称/描述 |
| page | integer | 否 | 1 | ≥1 |
| page_size | integer | 否 | 20 | 1–100 |

**权限**

- `scope=managed`：global_admin 全部；kb_admin 仅 `is_admin=true` 的库；其他角色 403。
- `scope=accessible`：登录用户返回成员库；global_admin 返回全部 active 库。
- `status=recycled` 仅允许 `scope=managed`，否则 422。

**响应 200**：分页 KnowledgeBase；回收站项包含 `deleted_at`、`purge_at`、`remaining_days`、`deleted_by_user_id`。

**业务规则**：默认按 `updated_at` 倒序；回收站不可用于检索；名称在回收站期间保留。

#### 7.3.2 POST `/knowledge-bases`

**用途**：创建知识库。

**权限**：global_admin，或拥有 kb_admin 角色的用户。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| name | string | 是 | — | 1–120，去空白非空，全局唯一 |
| description | string | 否 | `""` | 0–2000 |
| color | string | 否 | `#2563EB` | `^#[0-9A-Fa-f]{6}$` |

**响应 201**：KnowledgeBase。

**业务规则**

- 名称唯一，重复返回 409 `DUPLICATE_KB_NAME`（含回收站中的名称）。
- 创建后 `status=active`、`version_epoch=0`；创建人自动成为成员且 `is_admin=true`。
- 若创建人不具备 kb_admin 角色而由 global_admin 创建，仍建立成员关系，但管理权限按全局管理员判断。
- 写审计日志。

#### 7.3.3 GET `/knowledge-bases/{kb_id}`

**用途**：知识库详情。

**权限**：可访问该库；global_admin 可访问全部；回收站库仅可管理者和 global_admin 可查看。

**响应 200**：KnowledgeBase。

**错误**：404（无权/不存在）；回收站库对普通成员返回 404。

#### 7.3.4 PATCH `/knowledge-bases/{kb_id}`

**用途**：修改名称、描述、颜色。

**权限**：可管理该库。

**请求体**（至少一个字段）

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| name | string | 否 | — | 1–120，唯一 |
| description | string | 否 | — | 0–2000 |
| color | string | 否 | — | 颜色格式 |

**响应 200**：KnowledgeBase。

**业务规则**：仅 active 库可修改；回收站库返回 409 `KB_RECYCLED`；名称冲突 409；写审计日志。

#### 7.3.5 POST `/knowledge-bases/{kb_id}/recycle`

**用途**：删除知识库并进入回收站（软删除）。

**权限**：可管理该库。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| confirm_name | string | 是 | — | 必须与知识库当前名称完全一致 |
| reason | string | 否 | `""` | 0–255 |

**响应 200**：KnowledgeBase（status=recycled）。

**业务规则**

- 仅 active 库可删除；已回收返回 409 `KB_RECYCLED`。
- 名称不匹配返回 422 `VALIDATION_ERROR`。
- 设置 `status=recycled`、`deleted_at=now`、`deleted_by_user_id`、`purge_at=now+30d`，递增 `version_epoch`。
- 文档、章节、切片、文件、向量、成员关系保留但立即不可检索；不生成成员通知。
- 写审计日志，保存操作人、时间、原因。
- 30 天后由定时任务永久删除；本阶段不提供手动永久删除接口。

#### 7.3.6 POST `/knowledge-bases/{kb_id}/restore`

**用途**：从回收站恢复知识库。

**权限**：可管理该库（成员关系保留）。

**请求体**：无。

**响应 200**：KnowledgeBase（status=active）。

**业务规则**

- 仅 recycled 库可恢复；否则 409 `KB_NOT_RECYCLED`。
- 超过 `purge_at` 返回 410 `RECYCLE_EXPIRED`。
- 清空 `deleted_at`、`deleted_by_user_id`、`purge_at`，递增 `version_epoch`。
- 恢复后文档、索引、成员关系重新生效；写审计日志。

#### 7.3.7 GET `/knowledge-bases/{kb_id}/members`

**用途**：成员列表。

**权限**：可管理该库。

**查询参数**：`q`（姓名/邮箱）、`page`、`page_size`。

**响应 200**：分页 KnowledgeBaseMember。

#### 7.3.8 POST `/knowledge-bases/{kb_id}/members`

**用途**：添加成员或设置知识库管理员。

**权限**：可管理该库。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| user_id | integer | 是 | — | 存在且 active |
| is_admin | boolean | 否 | false | true 时目标用户必须拥有 kb_admin 角色 |

**响应 201**：KnowledgeBaseMember。

**业务规则**

- 用户已在该库返回 409 `DUPLICATE_MEMBER`。
- 目标用户禁用返回 422；知识库回收站返回 409 `KB_RECYCLED`。
- `is_admin=true` 但目标用户无 `kb_admin` 角色返回 422 `INVALID_REQUEST`（权限组合规则）。
- 添加成员不递增 `version_epoch`；权限缓存按用户失效。
- 写审计日志。

#### 7.3.9 PATCH `/knowledge-bases/{kb_id}/members/{user_id}`

**用途**：调整成员的知识库管理员标记。

**权限**：可管理该库。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| is_admin | boolean | 是 | — | true 时目标用户必须拥有 kb_admin 角色 |

**响应 200**：KnowledgeBaseMember。

**业务规则**

- 不能把最后一个“有效知识库管理员”（`is_admin=true`、账号 active 且拥有 `kb_admin` 角色）降级，否则 409 `LAST_ADMIN_REQUIRED`；global_admin 不受该限制。
- 提升为管理员时校验目标用户角色；不满足返回 422。
- 写审计日志。

#### 7.3.10 DELETE `/knowledge-bases/{kb_id}/members/{user_id}`

**用途**：移除成员。

**权限**：可管理该库。

**响应 200**：`{ "deleted": true, "user_id": 123 }`。

**业务规则**

- 不能移除最后一个“有效知识库管理员”（`is_admin=true`、账号 active 且拥有 `kb_admin` 角色），否则 409 `LAST_ADMIN_REQUIRED`；global_admin 不受该限制。
- 移除成员不删除其上传的文档、历史、工单；负责人保持不变。
- 全局管理员可通过接口管理，但不要求自身是成员。
- 写审计日志。

#### 7.3.11 GET `/knowledge-bases/{kb_id}/member-candidates`

**用途**：知识库管理员添加成员时搜索可加入的账号，避免直接遍历全部账号。

**权限**：可管理该库。

**查询参数**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| q | string | 否 | — | 1–200，匹配姓名/邮箱 |
| page | integer | 否 | 1 | ≥1 |
| page_size | integer | 否 | 20 | 1–100 |

**响应 200**：分页 UserBrief，仅返回 `active` 且尚未加入该知识库的账号。

**业务规则**

- 仅供成员管理选择，不返回密码、角色以外的内部字段；返回邮箱用于管理员确认身份。
- 知识库回收站返回 409 `KB_RECYCLED`。
- 该接口不替代全局管理员的账号列表；KB 管理员只能看到候选身份信息。

### 7.4 文档与处理任务

> 文档读取权限：global_admin 全部；其他用户必须是文档所属 active 知识库的成员。`agent` 只读。文档管理权限：global_admin 或该库可管理者。
>
> 知识库处于回收站时，除知识库详情/恢复外，所有文档相关接口统一返回 409 `KB_RECYCLED`。

#### 7.4.1 GET `/knowledge-bases/{kb_id}/documents`

**用途**：文档列表。

**查询参数**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| status | string | 否 | — | pending / parsing / success / failed |
| doc_type | string | 否 | — | PDF / DOCX / MD |
| owner_user_id | integer | 否 | — | 正整数 |
| q | string | 否 | — | 1–200，匹配标题 |
| sort | string | 否 | updated_at_desc | updated_at_desc / created_at_desc / title_asc |
| page | integer | 否 | 1 | ≥1 |
| page_size | integer | 否 | 20 | 1–100 |

**响应 200**：分页 Document（不含 `latest_job`，含 `is_updating`）。

**业务规则**：回收站知识库返回 409 `KB_RECYCLED`；按权限过滤；不返回 `file_key`。

#### 7.4.2 POST `/knowledge-bases/{kb_id}/documents`

**用途**：上传单个文档并异步解析/索引。

**权限**：可管理该库。

**请求**：`multipart/form-data`

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| file | binary | 是 | — | `.pdf` / `.docx` / `.md`；≤50MB；PDF ≤300 页 |
| title | string | 否 | 文件名去扩展名 | 1–255 |
| source | string | 否 | `""` | 0–255，来源说明 |
| version | string | 否 | `v1.0` | 1–32，建议 `v1.0` 格式 |

**响应 201**：Document（status=pending，含 `latest_job`）。

**业务规则**

- 扩展名与 MIME 双重校验；不支持返回 415 `UNSUPPORTED_FILE_TYPE`。
- 超过 50MB 返回 413 `FILE_TOO_LARGE`；PDF 超过 300 页返回 422 `PAGE_LIMIT_EXCEEDED`。
- 同一知识库内 `file_hash` 重复返回 409 `DUPLICATE_DOCUMENT`，`details` 包含 `existing_document_id`、`existing_document_title`；不重复保存/解析。
- 跨知识库相同文件允许分别上传。
- 文件保存到非 Web 根目录的存储卷；数据库只保存 `file_key`；服务端流式接收，不将完整文件读入内存。
- 创建 `documents`（pending）和 `processing_jobs`（queued），投递 Celery 任务；上传接口不等待解析。
- 批量上传由前端对多个文件并发调用本接口；单个文件失败不影响其他文件。本设计不提供批量 multipart 接口，以保持逐文件状态与隔离。
- 文档上传不写审计日志；记录结构化日志与 `request_id`。

#### 7.4.3 GET `/documents/{document_id}`

**用途**：文档详情与最近处理任务。

**权限**：可读取该文档。

**响应 200**：Document + `latest_job`。

**业务规则**：`is_updating=true` 表示存在替换/重索引任务；替换过程中旧版本仍可检索，前端应展示“更新中”而不是把文档当作不可用。

#### 7.4.4 PATCH `/documents/{document_id}`

**用途**：修改文档标题、版本、负责人。

**权限**：可管理该库。

**请求体**（至少一个字段）

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| title | string | 否 | — | 1–255 |
| source | string | 否 | — | 0–255 |
| version | string | 否 | — | 1–32 |
| owner_user_id | integer | 否 | — | 存在、active，且为该库成员或 global_admin |

**响应 200**：Document。

**业务规则**

- 知识库回收站返回 409 `KB_RECYCLED`。
- 负责人转交不修改 `created_by_user_id`；历史引用快照中的负责人不变。
- 版本可手动修改；不要求唯一。
- 不触发重新索引（版本号仅元数据）；如需重建内容使用重索引。
- 写审计日志（负责人变更属于敏感操作）。

#### 7.4.5 DELETE `/documents/{document_id}`

**用途**：永久删除文档及其章节、切片、任务、文件、向量。

**权限**：可管理该库。

**响应 200**：`{ "deleted": true, "document_id": 123 }`。

**业务规则**

- 知识库回收站返回 409 `KB_RECYCLED`；如需删除回收站库中的文档，先恢复知识库。
- 若存在运行中任务，先取消/标记失败，再删除。
- 按顺序删除 `document_chunks`、`document_sections`、`processing_jobs`、Qdrant 点、文件、`documents` 行；整个过程在事务 + 补偿任务中完成。
- `citation_snapshots` 不删除，历史/工单仍可追溯。
- 删除后同名/同哈希文件可重新上传。
- 写结构化日志；是否写审计按敏感操作策略执行。

#### 7.4.6 PUT `/documents/{document_id}/file`

**用途**：替换文档文件并异步重建索引（新版本）。

**权限**：可管理该库。

**请求**：`multipart/form-data`

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| file | binary | 是 | — | 同上传格式/大小/页数限制 |
| version | string | 否 | 系统建议下一版本 | 1–32 |

**响应 202**：Document（`is_updating=true`，`latest_job` 为 queued/running）。

**业务规则**

- 文档正在初始解析或已有替换/重索引任务时返回 409 `DOCUMENT_BUSY`。
- 同库内新文件哈希与其他文档重复返回 409 `DUPLICATE_DOCUMENT`，`details` 返回已有文档；与当前文档哈希相同时返回 409 `INVALID_REQUEST`，提示“文件与当前版本相同”，不创建任务。
- **已确认的失败策略**：新版本在后台解析/索引成功前，旧版本章节、切片、向量继续可检索；文档 `status` 与旧版本元数据保持不变，`latest_job` 表示更新中。
- 新版本成功：在同一事务中切换 `documents` 的 `file_key`、`file_hash`、`size_bytes`、`page_count`、`version`、`indexed_at`，删除旧章节/切片、写入新章节/切片，并激活新向量、清理旧向量/文件；递增知识库 `version_epoch`。
- 新版本章节/切片在成功前不写入 `document_sections`/`document_chunks`，由 Worker 临时区保存，避免与旧版本 `(document_id, order_index)` / `(document_id, chunk_index)` 唯一约束冲突；失败时丢弃临时结果，旧版本保持可检索。
- 新文件先写入临时存储 key，成功切换 `documents.file_key` 后清理旧文件；失败删除临时文件，旧文件保留。
- 新版本失败：不切换文档元数据，旧版本继续可用；`latest_job.status=failed`、`error` 给出原因；不把 `documents.status` 置为 failed（旧版本仍健康）。
- 历史引用快照不因替换改变。
- 前端通过 `is_updating` / `latest_job` 展示“更新中/更新失败”，而不是依赖 `documents.status`。

#### 7.4.7 POST `/documents/{document_id}/reindex`

**用途**：对已有文件重新解析/切片/向量化。

**权限**：可管理该库。

**请求体**：无。

**响应 202**：Document（`is_updating=true`）。

**业务规则**

- 仅 `success` 或 `failed` 文档可重索引；`pending/parsing` 返回 409 `DOCUMENT_BUSY`。
- 重索引期间旧切片继续可检索；成功后原子切换，失败保留旧切片并记录 `latest_job.error`。
- 递增知识库 `version_epoch`（成功后）。
- 与替换任务互斥；已有任务返回 409。

#### 7.4.8 POST `/documents/{document_id}/retry`

**用途**：重试失败的初始解析/索引任务。

**权限**：可管理该库。

**请求体**：无。

**响应 202**：Document（status=parsing）。

**业务规则**

- 仅 `failed` 可重试；`pending/parsing/success` 返回 409 `DOCUMENT_BUSY`。
- 重试不改变文档版本/文件；自动重试最多 2 次，手动重试不受该计数限制但需记录 `processing_jobs.attempt`。
- 替换失败后文档仍为旧版本 `success`，不通过本接口重试；管理员应重新调用 `PUT /documents/{id}/file` 提交替换。

#### 7.4.9 GET `/documents/{document_id}/sections`

**用途**：章节结构列表（不含正文）。

**权限**：可读取该文档。

**查询参数**：`page`、`page_size`（默认 50，最大 200）。

**响应 200**：分页 DocumentSection（不含 `content`）。

**业务规则**：仅 `success` 文档可读；`pending/parsing` 返回 409 `DOCUMENT_BUSY`，`failed` 返回 422 `INVALID_REQUEST`。

#### 7.4.10 GET `/documents/{document_id}/sections/{section_id}`

**用途**：章节详情（含正文）。

**权限**：可读取该文档。

**响应 200**：DocumentSection（含 `content`）。

**错误**：章节不属于该文档返回 404。

#### 7.4.11 GET `/documents/{document_id}/file`

**用途**：下载原文件。

**权限**：可读取该文档。

**响应 200**：二进制流；`Content-Type` 按文件类型；`Content-Disposition: attachment; filename*=UTF-8''...`；`X-Content-Type-Options: nosniff`。

**业务规则**：不暴露 `file_key` 或存储路径；文件缺失返回 404；下载记结构化日志，不写审计。

#### 7.4.12 GET `/documents/{document_id}/jobs`

**用途**：查看文档处理任务历史与失败原因。

**权限**：可管理该库。

**查询参数**：`page`、`page_size`。

**响应 200**：分页 ProcessingJob，按 `created_at` 倒序。

#### 7.4.13 GET `/documents`

**用途**：列出当前用户有权访问的全部文档，可按知识库筛选。

**权限**：可访问知识库成员；global_admin 全部。

**查询参数**：`knowledge_base_id`、`status`、`doc_type`、`owner_user_id`、`q`、`sort`、`page`、`page_size`，规则同知识库文档列表。

**响应 200**：分页 Document。

#### 7.4.14 GET `/documents/summary`

**用途**：按可访问范围汇总文档解析状态。

**权限**：可访问知识库成员；global_admin 全部。

**查询参数**：`knowledge_base_id`（可选）。

**响应 200**：`{ total, pending, parsing, success, failed }`（派生统计）。

### 7.5 搜索与高频问题

#### 7.5.1 GET `/search/documents`

**用途**：按标题、章节、片段搜索当前用户有权访问的成功文档。

**权限**：登录；结果按可访问知识库过滤。

**查询参数**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| q | string | 是 | — | 1–200 |
| knowledge_base_ids | string | 否 | — | 逗号分隔的正整数；只允许可访问库 |
| page | integer | 否 | 1 | ≥1 |
| page_size | integer | 否 | 20 | 1–100 |

**响应 200**：分页，item 字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| document_id | integer | 文档 ID |
| document_title | string | 文档标题 |
| knowledge_base_id | integer | 知识库 ID |
| knowledge_base_name | string | 知识库名 |
| section_id | integer/null | 章节 ID |
| section_title | string | 章节标题 |
| page | integer/null | 页码 |
| snippet | string | 命中片段 |
| owner | UserRef | 负责人 |
| updated_at | string | 文档更新时间 |

**业务规则**

- 只搜索 `documents.status=success` 且知识库 active 的文档。
- 结果必须经过权限过滤；`knowledge_base_ids` 中包含无权限知识库时返回 403 `FORBIDDEN`，不静默忽略，避免前端误以为已过滤。
- 同一文档多章节命中可返回多条；按相关度/更新时间排序；不暴露内部相似度分数。
- “问答案”模式不调用本接口，前端直接进入问答并调用 `POST /qa/ask`。

#### 7.5.2 GET `/qa/suggestions`

**用途**：返回当前用户可访问知识库范围内的高频可回答问题。

**权限**：登录。

**查询参数**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| knowledge_base_ids | string | 否 | 全部可访问 | 逗号分隔正整数 |
| page | integer | 否 | 1 | ≥1 |
| page_size | integer | 否 | 5 | 1–10 |

**响应 200**：标准分页结构，`items: [{ question: string }]`。

**业务规则**

- 只返回可正常回答/弱证据且不越权的问题；范围外、无权限问题排除。
- 数据来源为 `qa_runs` + 引用快照的知识库归属；无数据时返回空数组。
- 该接口为第二阶段能力；第一阶段前端使用演示数据。

### 7.6 问答与会话

#### 7.6.1 GET `/qa/threads`

**用途**：当前用户会话列表。

**权限**：本人。

**查询参数**：`page`、`page_size`。

**响应 200**：分页 QAThread；置顶优先，其次 `updated_at` 倒序。

#### 7.6.2 POST `/qa/threads`

**用途**：新建会话。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| title | string | 否 | `新会话` | 1–40 |

**响应 201**：QAThread。

**业务规则**：`user_id` 取当前用户；`pinned=false`；首条用户消息可自动生成标题（服务端截断 40 字）。

#### 7.6.3 PATCH `/qa/threads/{thread_id}`

**用途**：重命名或置顶会话。

**权限**：本人。

**请求体**（至少一个字段）

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| title | string | 否 | — | 1–40 |
| pinned | boolean | 否 | — | — |

**响应 200**：QAThread。

**业务规则**：会话不存在或非本人返回 404；生成中允许重命名/置顶，不影响当前流。

#### 7.6.4 DELETE `/qa/threads/{thread_id}`

**用途**：删除会话。

**权限**：本人。

**响应 200**：`{ "deleted": true, "thread_id": 123 }`。

**业务规则**

- 会话正在生成回答时返回 409 `CONFLICT`（生成中禁止删除）。
- 删除 `qa_messages`；将该会话的 `qa_runs.thread_id` 置 NULL，历史保留。
- 删除后前端自动切换到最近会话或无会话时新建；该行为由前端完成。

#### 7.6.5 GET `/qa/threads/{thread_id}/messages`

**用途**：会话消息列表。

**权限**：本人。

**查询参数**：`page`、`page_size`（默认 50，最大 100）；按 `created_at` 升序。

**响应 200**：分页 QAMessage。

#### 7.6.6 POST `/qa/ask`

**用途**：发起问答，SSE 流式返回回答、引用、澄清或建单结果。

**权限**：登录；检索范围自动限制为可访问知识库。

**请求头**：`Authorization: Bearer ...`、`Accept: text/event-stream`、`Content-Type: application/json`。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| question | string | 是 | — | 1–2000，去空白非空 |
| thread_id | integer/null | 否 | null | 必须属于当前用户 |
| use_context | boolean | 否 | true | — |
| clarification | object/null | 否 | null | 见下 |

`clarification` 对象：

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| request_id | string | 是 | — | 对应已发出的澄清请求，必须属于当前用户 |
| text | string/null | 否 | null | 1–2000；`skipped=false` 时必填 |
| skipped | boolean | 否 | false | true 时 `text` 必须为空 |

**响应 200**：`text/event-stream`，事件见第 8 节。

**HTTP 错误（流建立前）**：401、403、422、429；权限不足不建立检索。没有可访问知识库时不返回错误，正常进入拒答分支。

**业务规则**

- 鉴权、参数校验、限流在生成任何 token 前完成。
- `thread_id` 为空时服务端新建会话，标题取问题前 40 字；`thread_id` 非空时必须属于当前用户。
- 同一用户已有生成中的请求时，再次提问返回 409 `CONFLICT`；前端应在生成结束前禁用发送。
- 一次提问最多一次澄清；`clarification.request_id` 只能消费一次；跳过不产生第二次追问。
- 澄清补充后沿用同一 `request_id` 继续同一次运行，不单独生成历史记录。
- 每次最终回答/拒答/弱证据/停止写入 `qa_runs`；纯澄清过程不单独写历史。
- 回答完成后写入 `qa_threads.last_message_at`、`qa_messages`、`citation_snapshots`。
- 无证据（范围内）自动建单；工单合并规则见 7.7.2。
- 客户端断开即停止后续模型调用，保存已生成部分；显式停止见 7.6.7。

#### 7.6.7 POST `/qa/requests/{request_id}/stop`

**用途**：显式停止正在生成的回答。

**权限**：本人。

**路径参数**：`request_id` 为 `run_started` 返回的请求 ID（1–64）。

**请求体**：无。

**响应 202**：`{ "stopping": true, "request_id": "req_..." }`。

**业务规则**

- 请求不存在/非本人返回 404；运行已结束或已停止返回 409 `CONFLICT`。
- 服务端停止后续模型调用与工具调用，保存已生成文本；SSE 发送 `final`（`stopped=true`）与 `done`。
- 停止后的历史记录保留；`qa_runs.outcome` 按已生成内容落入 `answer`/`weak`/`refusal`，停止标记写入 `workflow_json`，不新增数据库字段。
- 若已无任何回答文本，仍保存拒答/停止记录，避免历史丢失。

#### 7.6.8 POST `/qa/runs/{run_id}/regenerate`

**用途**：对已完成回答重新生成。

**权限**：本人。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| use_context | boolean | 否 | true | — |

**响应 200**：`text/event-stream`，事件同 `POST /qa/ask`；`run_started` 额外包含 `regenerated_from_run_id`。

**业务规则**

- 仅已结束的运行可重新生成；生成中返回 409。
- 已确认规则：创建新的 `qa_runs` 记录；旧记录写 `hidden_at=now`、`hidden_reason=regenerated`，从历史列表隐藏但保留用于审计与反馈统计。
- 新运行不复制旧反馈；旧反馈仍保留并可在管理端查看。
- 新运行使用原问题与补充信息；是否使用追问上下文由 `use_context` 控制。
- 重新生成不新建工单；若再次进入无证据分支，按自动建单去重规则处理。

### 7.7 工单与通知

#### 7.7.1 GET `/tickets`

**用途**：工单列表与筛选。

**权限**：普通用户仅本人；kb_admin/agent/global_admin 全部。

**查询参数**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| status | string | 否 | — | pending / replied / closed / cancelled |
| source | string | 否 | — | auto / manual |
| creator_user_id | integer | 否 | — | 仅 kb_admin/agent/global_admin 可用 |
| knowledge_base_id | integer | 否 | — | 正整数 |
| q | string | 否 | — | 1–200，匹配标题/原始问题 |
| sort | string | 否 | updated_at_desc | updated_at_desc / created_at_desc |
| page | integer | 否 | 1 | ≥1 |
| page_size | integer | 否 | 20 | 1–100 |

**响应 200**：分页 Ticket；`has_unread_notification` 按当前用户通知推导。

**业务规则**

- 普通用户传 `creator_user_id` 且不是自己返回 403。
- 列表按最近更新倒序；终态工单保留。
- `last_message_preview` 必须按当前用户可见性过滤：普通用户排除 `internal=true` 的消息，agent/kb_admin/global_admin 可包含内部备注。
- 不做工单分配、优先级、SLA、转派。

#### 7.7.2 POST `/tickets`

**用途**：手动创建工单。

**权限**：登录。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| subject | string | 是 | — | 1–255 |
| question | string | 是 | — | 1–5000 |
| knowledge_base_id | integer/null | 否 | null | 必须可访问 |
| qa_run_id | integer/null | 否 | null | 必须属于当前用户 |
| reason | string | 否 | `manual` | 0–80 |
| scope_text | string | 否 | 可访问知识库名称摘要 | 0–255；超长由服务端截断 |

**响应**

- 新建：201，Ticket（source=manual，status=pending）。
- 合并：200，`{ "merged": true, "ticket": Ticket }`。

**业务规则**

- `source` 固定 `manual`；自动建单只能由问答服务内部创建，不通过此接口伪造。
- 创建时把知识库名称写入 `tickets.knowledge_base_name` 快照；响应优先当前知识库名称，知识库不存在时回退快照；无知识库时为空字符串。
- 自动建单去重：同一用户、24 小时内、相似问题、目标工单未关闭/未取消 → 合并到原工单，追加系统/用户消息并保留每次提问时间；手动建单不参与自动合并（避免用户明确建单被吞并）。
- 合并时 `tickets.qa_run_id` 保留最早来源；合并产生的用户消息通过 `ticket_messages.qa_run_id` 关联新 run，同时保留问题正文与创建时间；历史关联工单可由 `ticket_messages.qa_run_id` 派生。
- 新建工单通知全部客服（event_type=`ticket_created`）。
- 若 `knowledge_base_id` 无权限返回 403；若知识库回收站返回 409 `KB_RECYCLED`。
- 写工单与通知在同一事务；自动建单由问答事务调用领域服务完成。

#### 7.7.3 GET `/tickets/{ticket_id}`

**用途**：工单详情、上下文、引用与当前用户可执行动作。

**权限**：可见范围。

**响应 200**：Ticket 详情，额外字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| creator | AccountDetail 精简 | 创建人信息（普通用户仅本人） |
| creator_context | object/null | 创建人角色、可访问知识库（仅 agent/kb_admin/global_admin） |
| citations | CitationSnapshot[] | 工单引用快照 |
| related_tickets | Ticket[] | 同用户或相似问题的相关工单（仅 agent/kb_admin/global_admin） |
| permissions | object | `can_reply`、`can_close`、`can_cancel`、`can_add_message`、`can_add_attachment`、`can_view_internal` |

**业务规则**

- 普通用户看不到内部备注、客服上下文、相关工单；`permissions.can_view_internal=false`。
- 全局管理员 `can_reply/can_close=false`，但 `can_view_internal=true`；作为创建人时 `can_cancel/can_add_message/can_add_attachment` 按基础用户规则。
- 知识库管理员只读，`can_view_internal=true`。
- 终态工单所有写操作权限为 false。
- 引用快照即使文档/知识库已删除仍返回并带状态标注。

#### 7.7.4 GET `/tickets/{ticket_id}/messages`

**用途**：工单消息流。

**权限**：可见范围。

**查询参数**：`page`、`page_size`（默认 50，最大 100）；按时间升序。

**响应 200**：分页 TicketMessage；普通用户不返回 `internal=true` 的消息。

#### 7.7.5 POST `/tickets/{ticket_id}/messages`

**用途**：用户补充、客服回复或内部备注。

**权限**

- 创建人：可发用户消息，`internal` 必须为 false。
- agent：可回复或写内部备注；若同时拥有 global_admin，按全局管理员只读优先返回 403。
- 非创建人的 kb_admin/global_admin：403；global_admin 作为创建人时按创建人规则，可发送非内部用户消息。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| body | string | 是 | — | 1–5000 |
| internal | boolean | 否 | false | 仅非 global_admin 的 agent 可为 true |

**响应 201**：TicketMessage。

**业务规则**

- 工单 `closed/cancelled` 返回 409 `TICKET_TERMINAL`。
- 用户只能给自己的工单发消息；非创建人 404。
- 客服公开发言：若工单 `pending` → `replied`；若 `replied` 保持；写 `agent_replied` 通知给创建人。
- 内部备注：不改变状态、不通知、不计入用户可见消息；仅非 global_admin 的 agent 可写。
- 用户补充：不改变状态；当前需求未定义用户补充通知，暂不生成通知。
- 更新工单 `updated_at`；消息与状态变更同事务。

#### 7.7.6 POST `/tickets/{ticket_id}/attachments`

**用途**：添加附件元数据。

**权限**：创建人（自己的工单）或 agent；agent 同时拥有 global_admin 时只读优先返回 403；kb_admin/global_admin 只读（global_admin 作为创建人除外）。

**请求体**：JSON（第一版只登记元数据，不接收文件字节）

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| file_name | string | 是 | — | 1–255 |
| file_size_bytes | integer/null | 否 | null | ≥0 |
| content_type | string/null | 否 | null | ≤120 |
| ticket_message_id | integer/null | 否 | null | 必须属于该工单 |

**响应 201**：TicketAttachment（`has_file=false`）。

**业务规则**

- 工单终态返回 409 `TICKET_TERMINAL`。
- 第一版不保存文件内容，`file_key=null`，不提供附件下载/删除接口；元数据随工单保留。后续接入真实存储时新增上传/下载/删除能力，不改变本元数据语义。
- 附件不触发通知；消息流按 `ticket_message_id` 关联展示。
- 非创建人的 kb_admin/global_admin 不允许添加附件；global_admin 作为创建人除外。

#### 7.7.7 POST `/tickets/{ticket_id}/cancel`

**用途**：创建人取消工单。

**权限**：创建人。

**请求体**：无。

**响应 200**：Ticket（status=cancelled）。

**业务规则**

- 仅 `pending`/`replied` 可取消；终态返回 409 `TICKET_TERMINAL`。
- 非创建人返回 403（即使客服/管理员也不能代替取消）。
- 设置 `cancelled_at=now`、`updated_at=now`；保留消息与引用快照。
- 已确认：通知全部客服（event_type=`ticket_cancelled`）；不通知创建人。
- 取消后不可回复；幂等重复调用返回 200 当前工单。

#### 7.7.8 POST `/tickets/{ticket_id}/close`

**用途**：客服关闭工单。

**权限**：仅 agent；若同时拥有 global_admin，按全局管理员只读优先返回 403。

**请求体**：无。

**响应 200**：Ticket（status=closed）。

**业务规则**

- 仅 `pending`/`replied` 可关闭；终态 409。
- kb_admin/global_admin 返回 403；创建人不能关闭。
- 设置 `closed_at=now`、`updated_at=now`；通知创建人（event_type=`ticket_closed`）。
- 保留消息与引用快照；关闭后不可回复。

### 7.8 通知

#### 7.8.1 GET `/notifications`

**用途**：当前用户通知列表。

**权限**：本人。

**查询参数**：`unread_only`（boolean，默认 false）、`page`、`page_size`；按创建时间倒序。

**响应 200**：分页 Notification。

#### 7.8.2 GET `/notifications/unread-count`

**用途**：顶栏未读数。

**响应 200**：`{ "count": 3 }`。

#### 7.8.3 POST `/notifications/{notification_id}/read`

**用途**：标记单条通知已读。

**权限**：本人。

**响应 200**：Notification；已读时幂等。

**错误**：非本人/不存在返回 404。

#### 7.8.4 POST `/notifications/read-all`

**用途**：全部标记已读。

**响应 200**：`{ "updated_count": 5 }`。

### 7.9 反馈

#### 7.9.1 PUT `/qa/runs/{run_id}/feedback`

**用途**：提交、切换或更新对某次回答的反馈（upsert）。

**权限**：本人运行。

**请求体**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| rating | string | 是 | — | up / down |
| reason | string | 否 | `""` | 0–120 |

**响应 200**：Feedback（upsert 统一返回 200，便于前端幂等重试；不区分首次/更新）。

**业务规则**

- 只能评价自己的最终回答；运行不存在/非本人 404。
- 同一用户同一 `qa_run_id` 唯一；再次提交更新原记录，不新增。
- 点踩原因可选，未填写存空字符串（`reason` 数据库 NOT NULL）。
- 反馈不建单、不通知、不改变回答。
- 取消评价使用 DELETE，不删除运行记录。

#### 7.9.2 DELETE `/qa/runs/{run_id}/feedback`

**用途**：取消评价。

**权限**：本人。

**响应 200**：`{ "deleted": true }`；无反馈时返回 `{ "deleted": false }`，保持幂等。

#### 7.9.3 GET `/feedback`

**用途**：反馈明细与筛选。

**权限**：agent/global_admin 全部；kb_admin 仅其管理知识库相关反馈。

**查询参数**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| rating | string | 否 | — | up / down |
| reason | string | 否 | — | 1–120 |
| outcome | string | 否 | — | answer / weak / refusal / escalated |
| q | string | 否 | — | 1–200，匹配问题/回答 |
| created_from | string | 否 | — | ISO 8601 |
| created_to | string | 否 | — | ISO 8601，≥from |
| user_id | integer | 否 | — | 仅 agent/global_admin |
| page | integer | 否 | 1 | ≥1 |
| page_size | integer | 否 | 20 | 1–100 |

**响应 200**：分页 Feedback，含管理端扩展字段 `question`、`outcome`、`knowledge_bases`。

**业务规则**

- kb_admin 的可见范围：反馈关联运行的引用快照知识库，或关联工单的 `knowledge_base_id`，任一属于其管理知识库即可见；因此拒答/无引用反馈也可通过工单归属被看到。
- 全局管理员/客服可查看全部；不返回 `user.email` 除非管理端需要（当前返回姓名与 ID）。
- 按创建时间倒序。

#### 7.9.4 GET `/feedback/{feedback_id}`

**用途**：反馈详情。

**权限**：同反馈列表范围。

**响应 200**：Feedback 详情 + `answer_text`、`citations`、`user`、`ticket`（如有关联）。

**错误**：不在可见范围返回 404。

#### 7.9.5 GET `/feedback/stats`

**用途**：反馈统计。

**权限**：同反馈列表范围。

**查询参数**：同反馈列表筛选（不含分页）。

**响应 200**

| 字段 | 类型 | 说明 |
|---|---|---|
| total | integer | 总数 |
| up | integer | 有帮助 |
| down | integer | 没帮助 |
| up_rate | number | up / total，0–1；total=0 时为 0 |
| top_reasons | array | `{ reason, count }`，最多 5 条，按 count 倒序；不统计未填写（空字符串）原因 |

### 7.10 历史

> 第一阶段历史仍本地持久化；本组接口为第二阶段真实化契约。删除历史只写 `qa_runs.hidden_at` + `hidden_reason=user_delete`，不物理删除运行记录。

#### 7.10.1 GET `/history`

**用途**：历史列表。

**权限**：本人；global_admin 可查看全部。

**查询参数**

| 字段 | 类型 | 必填 | 默认 | 校验 |
|---|---|---|---|---|
| q | string | 否 | — | 1–200，匹配问题/补充/追问来源 |
| created_from | string | 否 | — | ISO 8601 |
| created_to | string | 否 | — | ISO 8601，≥from |
| outcome | string | 否 | — | answer / weak / refusal / escalated |
| user_id | integer | 否 | — | 仅 global_admin |
| include_hidden | boolean | 否 | false | 仅 global_admin；true 时包含 hidden_at |
| page | integer | 否 | 1 | ≥1 |
| page_size | integer | 否 | 20 | 1–100 |

**响应 200**：分页 HistoryItem；默认排除 `hidden_at`；global_admin 的 `include_hidden=true` 时包含并返回 `hidden=true`。

**业务规则**

- 普通角色只能看自己的；global_admin 可查看全部但只读。
- 历史按创建时间倒序；关键词与时间范围可组合。
- 关联反馈与工单通过派生字段返回。

#### 7.10.2 GET `/history/{run_id}`

**用途**：历史详情。

**权限**：本人；global_admin 只读。

**响应 200**：HistoryDetail，包含：

- `qa_runs` 字段（question、clarification、context_question、classification、outcome、answer_text、answer_payload_json、workflow_json、latency_ms、created_at）；
- `citations`：该运行的引用快照；
- `feedback`：本人/该运行的反馈（管理端可见）；
- `ticket`：关联工单摘要；
- `hidden`：是否已隐藏（管理端）。

**业务规则**

- 普通用户访问自己已隐藏的记录返回 404（从历史视图删除）；global_admin 访问隐藏记录返回 200 且 `hidden=true`，只读，不提供恢复接口。
- `workflow_json` 返回前做敏感信息清理，不暴露内部提示词、模型密钥、检索原始分数。
- 引用快照不依赖文档是否仍存在。

#### 7.10.3 DELETE `/history/{run_id}`

**用途**：删除单条历史（软删除）。

**权限**：本人；global_admin 不能删除他人记录。

**响应 200**：`{ "deleted": true, "run_id": 123 }`。

**业务规则**

- 仅写 `hidden_at=now`、`hidden_reason=user_delete`，不删除 `qa_runs`、引用快照、反馈。
- 非本人返回 404；global_admin 对他人记录返回 403。
- 幂等重复删除返回 200。

#### 7.10.4 DELETE `/history`

**用途**：清空当前用户全部历史（软删除）。

**权限**：本人。

**响应 200**：`{ "hidden_count": 12 }`。

**业务规则**

- 将当前用户所有 `hidden_at IS NULL` 的运行写为当前时间，`hidden_reason=user_delete`；不删除反馈/引用快照。
- 清空需前端二次确认；服务端不要求额外确认字段。
- global_admin 的“全部用户”视图不提供清空他人记录。

#### 7.10.5 GET `/history/export`

**用途**：导出当前用户历史 JSON。

**权限**：本人。

**响应 200**：`application/json` 文件，`Content-Disposition: attachment; filename="zhihang-history-<user_id>.json"`。

文件结构：

```json
{
  "exported_at": "2026-12-01T12:00:00Z",
  "user": { "id": 1, "name": "..." },
  "items": [ { "question": "...", "answer_text": "...", "citations": [] } ]
}
```

**业务规则**

- 仅导出当前登录账号；不导出已隐藏记录。
- 无数据时仍返回空 `items`，不返回 404。
- 导出不写业务审计；记录结构化日志。

### 7.11 首页与健康检查

#### 7.11.1 GET `/home/summary`

**用途**：角色化首页聚合。

**权限**：登录。

**响应 200**：HomeSummary；`role_views` 为当前用户全部角色视角（多角色取并集），只返回有权限的段：

- user：`knowledge_scope`、`ticket_summary`、`recent_runs`、`quick_questions`。
- agent：`ticket_summary`、`ticket_dynamics`、`recent_runs`、`knowledge_scope`、`feedback_summary`。
- kb_admin：`ticket_dynamics`、`document_health`（所管理库）、`recent_runs`、`feedback_summary`。
- global_admin：`document_health`（全部库）、`ticket_dynamics`（只读）、`feedback_summary`、`account_summary`、`quick_questions`。

**统计对象字段**

| 字段 | 类型 | 说明 |
|---|---|---|
| ticket_summary | object | `total,pending,replied,closed,cancelled` |
| document_health | object | `total,ready,parsing,failed` |
| feedback_summary | object | `total,up,down,up_rate` |
| account_summary | object | `total,active,disabled,role_counts`（role_counts 含四种角色计数） |
| ticket_dynamics | Ticket[] | 最近工单，最多 5 条 |
| recent_runs | HistoryItem[] | 最近问答，最多 5 条 |
| quick_questions | string[] | 高频问题，最多 5 条 |

**业务规则**

- 数字使用全量口径，不受页面筛选影响；各模块提供统计口径。
- 第一阶段可先返回真实 `document_health`，其余字段由前端演示数据补充；第二阶段全部由后端聚合。
- 不返回越权知识库/工单/反馈。

#### 7.11.2 GET `/health`

**用途**：进程存活检查，供 Docker/Nginx 使用。

**权限**：内部网络；不要求认证。

**响应 200**（裸 JSON，不使用统一包裹）：

```json
{ "status": "ok", "service": "zhihang-api" }
```

#### 7.11.3 GET `/api/v1/health`

**用途**：依赖就绪检查。

**响应 200**（统一包裹）：`data` 为 `{ "status": "ok", "checks": { "mysql": "ok", "redis": "ok", "qdrant": "ok" } }`。

**失败**：任一依赖不可用返回 503 `SERVICE_UNAVAILABLE`，`details` 标明依赖，不返回连接串/凭据。

---

## 8. SSE 问答协议

### 8.1 连接约定

- 请求：`POST /api/v1/qa/ask` 或 `POST /api/v1/qa/runs/{run_id}/regenerate`。
- 请求头：`Authorization: Bearer`、`Accept: text/event-stream`、`Content-Type: application/json`。
- 响应头：`Content-Type: text/event-stream; charset=utf-8`、`Cache-Control: no-cache`、`Connection: keep-alive`、`X-Accel-Buffering: no`。
- 使用 `fetch` 读取流，不使用浏览器 `EventSource`（需要 Authorization 与请求体）。
- 事件格式：

```text
id: 1
event: run_started
data: {"request_id":"req_...","run_id":123,"thread_id":45}

```

- 每 15 秒发送注释心跳 `: ping`，防止代理超时。
- 事件 `id` 为单调递增整数，仅用于前端去重/排序，不作为数据库 ID。

### 8.2 事件类型

| 事件 | 触发 | data 字段 |
|---|---|---|
| run_started | 流建立 | request_id, run_id（最终记录创建前为 null）, thread_id, regenerated_from_run_id（可选） |
| status | 阶段变化 | stage（classify/clarify/rewrite/retrieve/judge/generate）, label |
| token | 增量文本 | delta |
| citation | 命中引用，可多次 | id（流式阶段可为 null，最终持久化后返回快照 ID）, index, document_id, doc_title, knowledge_base_id, knowledge_base_name, section_title, page, snippet, doc_version, owner_name, doc_status_at_capture, doc_updated_at, doc_status_display, knowledge_base_status_display |
| clarify | 需要一次澄清 | request_id, question, options[], allow_skip |
| ticket | 自动建单/合并 | ticket_id, status, source, merged |
| final | 最终结果（澄清流程不发送） | run_id, request_id, thread_id, outcome, answer_text, stopped, citations[], ticket_id, history_id |
| error | 可读错误 | code, message, retryable |
| done | 流结束 | request_id, finished_at |

### 8.3 事件顺序与规则

1. `run_started` 必须首先出现；此时已通过鉴权、参数校验、限流。
2. `status` 可出现多次，顺序对应分类/澄清/改写/检索/判断/生成。
3. `token` 只在生成阶段出现；服务端可按句/段聚合，不保证逐字符。
4. `citation` 可在 `token` 前后出现；流式阶段的 `id` 可为 null，引用快照在最终写入 `qa_runs` 时持久化，`final.citations` 返回带 ID 的完整列表。
5. 需要澄清时：发送 `clarify`，随后直接发送 `done`，**不发送 `final`、不写历史**；客户端用 `clarification` 对象继续调用 `POST /qa/ask`。
6. 自动建单时：发送 `ticket`，`final.ticket_id` 同时返回。
7. 错误时：发送 `error`，随后 `done`；不得发送成功 `final`。已产生部分文本时保存已生成内容并写历史（`outcome` 按内容落入 `weak`/`refusal`，错误信息写入 `workflow_json`）。
8. 客户端断开或调用 stop：服务端停止后续模型调用，发送 `final.stopped=true` 与 `done`（若连接仍可写）；否则仅后台保存。
9. 生成中禁止切换/新建会话由前端阻止；服务端在 `thread_id` 不匹配或运行中再次提问时返回 409。

### 8.4 澄清与历史

- 澄清请求本身不生成历史记录；待澄清状态写入 `qa_clarifications`（`request_id` 唯一，状态 pending/answered/skipped/expired，建议 TTL 10 分钟），不写 `qa_runs`。`qa_runs` 行在最终回答/拒答/弱证据/停止时创建，`run_started.run_id` 此时为 null，`final.run_id` 为实际记录 ID。
- 补充信息写入 `qa_runs.clarification`；追问来源写入 `context_question`。
- 跳过澄清在 `workflow_json` 标记，不产生额外历史。
- 一次澄清最多一次；同一 `clarification.request_id` 重复提交返回 409 `CONFLICT`。

### 8.5 停止与重新生成

- 前端可直接 abort fetch；也可调用 `POST /qa/requests/{request_id}/stop` 让服务端显式停止并保存。
- 重新生成使用 7.6.8，旧记录隐藏但保留；新运行生成新 `request_id` 与新引用快照；重新生成的 `run_started` 中 `run_id=null`，`regenerated_from_run_id` 指向旧记录。
- `final.history_id` 为 `qa_runs.id`，供前端跳转历史详情。

---

## 9. 横切规则

### 9.1 上传与文件安全

- 支持格式：`.pdf`、`.docx`、`.md`；扩展名与 MIME 双重校验。
- 单文件 ≤50MB；PDF 精确校验 ≤300 页；DOCX/Markdown 仅大小限制。
- 文件存储在 Web 根目录之外；数据库只保存内部 `file_key`，响应不返回。
- 原始文件名不直接作为存储路径；防路径穿越。
- 上传接口流式接收，不将完整文件读入内存。
- 文档下载与预览必须鉴权，禁止直接暴露存储卷 URL。

### 9.2 缓存与权限一致性

- 权限计算以数据库为准；Redis 只缓存角色/成员/可访问知识库集合，变更时主动失效。
- 答案/检索缓存键包含归一化问题、可访问知识库 ID 集合、知识库 `version_epoch`。
- 文档上传、替换成功、删除、重索引成功、知识库回收/恢复/永久删除时递增相关 `version_epoch`。
- 缓存不可用时降级直接检索/回答，不返回越权内容。
- 引用返回前再次校验来源知识库权限。

### 9.3 限流（建议默认值，部署可配置）

| 接口 | 限制 |
|---|---|
| 登录 | 5 次/分钟/IP+邮箱；20 次/分钟/IP |
| 问答 | 10 次/分钟/用户；60 次/小时/用户 |
| 文档上传 | 30 次/小时/用户 |
| 搜索 | 60 次/分钟/用户 |
| 通用业务 API | 300 次/分钟/用户 |

超限返回 429 `RATE_LIMITED`，`details.retry_after_seconds` 可选。

### 9.4 审计与日志

- 写审计日志的动作：账号创建、角色变更、账号启用/禁用、管理员重置密码、知识库创建/修改/删除/恢复、成员添加/移除/管理员变更、文档负责人转交。
- 审计记录包含操作者、动作、实体、变更前后、`request_id`、UTC 时间；不记录密码、token、文件内容。
- 使用结构化 JSON 日志；请求、Worker、模型调用共享 `request_id`。
- 本阶段不提供审计日志查询 API；仅数据库留存，保留 180 天，每日 UTC 03:00 清理更早记录。

### 9.5 不通过 API 暴露的能力

| 能力 | 处理方式 |
|---|---|
| 个性化偏好（主题、背景、默认页面、减少动效） | 前端 localStorage；无 `user_preferences` 表，不设计 API |
| 演示身份切换、演示指南、重置演示数据 | 前端演示层 / 运维种子脚本；不进入正式 API |
| 审计日志查询 | 无管理端页面；数据库/运维查询 |
| 快捷回复预设 | 前端静态配置或后续配置表；本阶段无 API |
| 角色字典（四种角色） | 固定枚举，前端常量；不单独提供 `/roles` 接口 |
| 工单分配、优先级、SLA、转派 | 第一版不支持，无字段/API |
| 账号删除、自助注册、SSO | 需求未定义；不提供 API |
| 首次登录强制改密 | 无数据库标记字段；后续版本候选 |
| 邮件通知 | 不支持，仅站内通知 |

---

## 10. 与需求、架构、数据库的一致性检查

### 10.1 模块覆盖

| 模块 | API 覆盖 | 数据库表 | 说明 |
|---|---|---|---|
| M01 身份权限 | `/auth/*`、`/accounts/*` | users、user_roles、audit_logs | 第一阶段真实 |
| M02 首页 | `/home/summary` | 聚合查询 | 第二阶段完整；文档健康可先真实 |
| M03 知识库/文档 | `/knowledge-bases/*`、`/documents/*` | knowledge_bases、knowledge_base_members、documents、document_sections、document_chunks、processing_jobs | 第一阶段真实 |
| M04 流水线 | 文档状态/任务接口 | documents、processing_jobs、document_chunks | 第一阶段真实异步 |
| M05 问答/会话 | `/qa/*`、`/search/*` | qa_threads、qa_messages、qa_runs、qa_clarifications、citation_snapshots | 第二阶段 |
| M06 工单/通知 | `/tickets/*`、`/notifications/*` | tickets、ticket_messages、ticket_attachments、notifications | 第二阶段 |
| M07 反馈 | `/feedback/*`、`/qa/runs/{id}/feedback` | feedbacks | 第二阶段 |
| M08 历史/搜索 | `/history/*`、`/search/documents` | qa_runs、citation_snapshots、documents | 第二阶段 |
| M09 设置 | 无 API | 无表 | 本地偏好，已确认 |
| M10 演示支撑 | 无业务 API | 种子脚本 | 演示层不入正式验收 |

### 10.2 数据库字段一致性

- 所有请求/响应持久化字段均来自现有 20 张表；未使用未定义字段。
- 响应中的 `owner_name`、`creator_name`、`document_count`、`member_count`、`message_count`、`remaining_days`、`is_updating`、`has_unread_notification`、`answer_preview`、`feedback_rating`、`doc_status_display`、`knowledge_base_status_display` 等为派生字段，不落库；`tickets.knowledge_base_name` 是数据库快照字段。
- `file_key`、`password_hash`、`processing_jobs.task_id` 不对外返回。
- `qa_runs.hidden_at` 用于历史软删除，`hidden_reason` 区分 user_delete/regenerated；`qa_runs.outcome` 不新增 `stopped`，停止标记放入 `workflow_json`。
- `ticket_attachments` 第一版只登记元数据，`file_key` 为 null；不伪造文件下载能力。
- `qa_clarifications` 仅服务端内部使用，不提供独立业务 API。
- `documents.source` 已新增；上传/编辑接口支持来源，默认空字符串。

### 10.3 已确认规则落实

| 规则 | 落实位置 |
|---|---|
| 禁用账号立即全部失效 | 7.2.5、4.1 |
| 反馈：客服全部、KB 管理员限引用/工单所属库、全局全部 | 4.3、7.9.3 |
| 重新生成：新运行并隐藏旧记录 | 7.6.8 |
| 工单取消通知全部客服 | 7.7.7 |
| 替换失败保留旧版 | 7.4.6 |
| KB 管理权限 = kb_admin + is_admin=true | 4.3、7.3.8 |
| 全局管理员可见隐藏历史但只读 | 7.10.1、7.10.2 |
| global_admin 与 agent 并存时，工单处理只读优先 | 4.3、7.7.5、7.7.8 |
| 用户可改密，管理员可重置密码，成功后旧会话失效 | 7.1.5、7.2.6 |
| 附件第一版仅元数据，不提供下载/删除 | 7.7.6 |
| 客服文档按知识库成员关系只读 | 4.3、7.4 |
| 首页第一阶段文档健康真实、其余演示 | 7.11.1 |
| 停止标记写入 workflow_json，不扩展 outcome | 7.6.7、8.5 |
| 自动建单阈值实现阶段校准 | 7.7.2 |
| 审计日志每日 UTC 03:00 清理 | 9.4 |
| 文档来源字段 documents.source | 7.4.2、7.4.4、5.5 |
| 工单知识库名称快照 tickets.knowledge_base_name | 5.11 |
| token_version 数据库级失效兜底 | 4.1、7.2.5、7.1.5 |
| qa_clarifications 持久化待澄清状态 | 8.4 |
| ticket_messages.qa_run_id 关联合并工单 | 5.12、7.7.2 |
| qa_runs.hidden_reason 区分隐藏原因 | 5.16、7.10 |

### 10.4 阶段与实现边界

- 第一阶段只实现认证、账号、知识库/成员、文档/流水线；问答、工单、历史、反馈接口先不接前端。
- 第二阶段启用 SSE、工单、通知、反馈、历史、搜索、首页聚合；前端从本地演示数据切换。
- 前端本地演示数据不得伪装成真实 API 响应；接口路径与字段以本文件为准。

### 10.5 需求追踪

| 需求组 | 主要接口 | 说明 |
|---|---|---|
| FR-AUTH-01..08 | `/auth/*`、`/accounts/*`、`/knowledge-bases/*/members` | 登录、角色、账号、KB 成员、权限过滤 |
| FR-DOC-01..13 | `/knowledge-bases/*`、`/documents/*` | 上传、列表、详情、替换、删除、回收站、章节 |
| FR-PIPE-01..07 | `/documents/{id}/jobs`、文档状态字段 | 异步处理、失败原因、重试、重新索引 |
| FR-RAG-01..12 | `/qa/ask`、`/search/documents`、`/qa/suggestions`、SSE | 检索、引用、澄清、流式、停止、重新生成 |
| FR-FLOW-01..08 | `/qa/ask`、`/tickets`、SSE `ticket` | 分支、自动建单、去重、转人工 |
| FR-TICKET-01..16 | `/tickets/*`、`/notifications/*` | 工单状态、消息、备注、取消、关闭、通知 |
| FR-FEEDBACK-01..06 | `/qa/runs/{id}/feedback`、`/feedback/*` | 提交/取消/切换、管理端筛选与统计 |
| FR-HISTORY-01..07 | `/history/*` | 筛选、详情、删除、清空、导出 |
| FR-SEARCH-01..04 | `/search/documents`、`/qa/suggestions` | 文档搜索、高频问题；键盘交互由前端实现 |
| FR-HOME-01..05 | `/home/summary` | 角色化聚合、快捷入口 |
| FR-SESSION-01..04 | `/qa/threads/*` | 会话 CRUD、消息、置顶、重命名、删除 |
| FR-SETTINGS-01..06 | 无 API | 浏览器本地偏好；已确认第一阶段不持久化到服务端 |
| FR-OPS-01..08 | `/health`、`/documents/{id}/jobs`、部署脚本 | 鉴权、日志、限流、索引状态、演示数据脚本 |

---

## 11. 已确认规则与后续版本候选

### 11.1 已确认决策（2026-12-02）

1. **文档来源**：新增 `documents.source`，上传/编辑接口支持来源字段，默认空字符串。
2. **工单快照**：`tickets.knowledge_base_name` 保存创建时知识库名称，知识库永久删除后仍可展示。
3. **会话失效**：`users.token_version` 作为数据库级兜底；禁用/改密/重置密码时递增，JWT 校验版本。
4. **待澄清**：新增 `qa_clarifications` 表持久化待澄清状态与分支日志，最终回答仍写 `qa_runs`。
5. **合并工单**：`ticket_messages.qa_run_id` 关联合并后的后续问答运行。
6. **隐藏原因**：`qa_runs.hidden_reason` 区分 `user_delete` / `regenerated`。
7. **反馈范围**：知识库管理员按引用快照知识库或关联工单知识库过滤，任一属于其管理库即可见。
8. **附件第一版**：只保存 JSON 元数据，不接收文件字节，不提供下载/删除接口。
9. **客服文档范围**：客服必须是知识库成员才能查看该库文档，保持只读。
10. **密码生命周期**：提供用户改密与管理员重置密码；不强制首次登录改密。
11. **首页第一阶段**：文档健康真实，其余演示；第二阶段全部真实。
12. **停止生成**：不扩展 `qa_runs.outcome`，停止标记写入 `workflow_json`，API 派生 `stopped`。
13. **自动建单相似度**：只冻结合并规则，阈值在实现阶段用验收样例校准。
14. **审计清理**：保留 180 天，每日 UTC 03:00 清理更早记录。
15. **其他已确认规则**：禁用账号立即失效；重新生成新运行并隐藏旧记录；工单取消通知全部客服；替换失败保留旧版；KB 管理权限 = `kb_admin` + `is_admin=true`；全局管理员可见隐藏历史但只读；`global_admin` 与 `agent` 并存时工单处理只读优先。

### 11.2 后续版本候选（不阻塞当前设计）

1. 若附件需要真实文件，增加 multipart 上传、下载、删除与文件卷清理。
2. 若需要强制首次登录改密，增加“必须改密”标记字段和对应流程。
3. 若需要停止率报表，评估扩展 `qa_runs.outcome` 或新增统计字段。
4. 若首页第一阶段要求全部真实，提前实现工单/反馈/历史聚合查询。
5. 自动建单相似度阈值、RAG 阈值、chunk 参数在实现/验收样例阶段冻结。
6. 若需要独立操作类型报表，评估为 `processing_jobs` 增加 operation type。

---

## 12. 结论

本文件冻结了 77 个业务/运维接口的路径、方法、参数、响应对象、权限与错误码，覆盖 M01–M10 的对外能力；数据库已按 2026-12-02 决策新增 `qa_clarifications` 表及若干字段/索引，API 与 05/schema.sql 保持同步。第一阶段真实接口与第二阶段契约已明确分层；当前无阻塞性待确认事项。
