# 领域模块约定

每个业务模块按以下职责分层，保持“API 只做接入、领域服务承载规则、仓储隔离存储”的边界：

```text
modules/<module>/
├── __init__.py
├── schemas.py      # 模块请求/响应模型（可选，通用模型放 app/schemas）
├── repository.py   # MySQL / Qdrant / 文件存储访问
├── service.py      # 权限、状态机与业务规则
└── router.py       # 可选；也可放在 app/api/v1/endpoints
```

约定：

- 权限过滤必须下沉到仓储查询条件，不能只在 API 层做字段判断。
- Worker 复用模块的 service/repository，不复制业务规则。
- 领域服务抛 `app.core.exceptions.AppError`，由全局异常处理器转换为统一响应。
- 返回前对引用、内部备注、`password_hash`、`file_key` 做字段级过滤。
- 涉及多表写入的动作放在同一个事务内。
