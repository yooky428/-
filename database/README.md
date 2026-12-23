# 数据库建表脚本

- `schema.sql`：知航（云枢智学项目）MySQL 8.0 初始建表脚本。
- 规范依据：`数据库准则.wps`。
- 所有表使用 `BIGINT AUTO_INCREMENT` 主键，不使用物理外键。
- 逻辑关联、删除顺序和孤儿数据检查由应用层负责。

## 执行

```bash
mysql -u root -p < database/schema.sql
```

脚本会创建 `zhihang` 数据库，并使用 `utf8mb4` 与 `utf8mb4_0900_ai_ci`。

后续变更使用 Alembic 增量迁移，不要直接修改生产库。
