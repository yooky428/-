# 演示脚本（约 3 分钟）

## 启动与初始化

```bash
cd deploy
cp .env.example .env      # 首次部署修改数据库密码、JWT_SECRET_KEY
docker compose up -d --build mysql redis qdrant api worker frontend
docker compose exec api alembic upgrade head
docker compose exec api python -m app.scripts.seed
docker compose exec api python -m app.scripts.reindex_documents
```

访问 `http://localhost:8081`，演示管理员 `admin@zhihang.local / Admin@123456`（登录需输入图形验证码）。

## 演示路径

1. **问答有据回答**：以管理员或林晓登录 → 提问“测试环境部署失败，服务反复重启应该怎么排查？” → 观察 SSE 状态（理解问题 → 混合检索 → 融合排序 → 证据核对 → 生成）→ 返回结论与引用卡片 → 点击引用查看章节片段。
2. **越权隔离与拒答**：切换到仅可访问产品知识库的普通用户 → 提问运维问题 → 无权限内容不会被检索 → 拒答并自动创建工单；在“工单中心”查看工单。
3. **工单协同**：切换客服账号 → 回复、关闭工单 → 切回用户查看通知与工单状态；用户可取消自己的工单。
4. **文档流水线**：以知识库管理员进入“文档管理” → 上传 Markdown 文档 → 观察状态变为“已就绪” → 在“文档浏览”查看章节 → 回到问答提问该文档内容，验证新切片进入 Qdrant 并可被引用。
5. **全局搜索与历史**：`Ctrl/Cmd + K` 搜索文档；在“问答历史”按关键词筛选并查看历史引用快照。
6. **修改密码与会话失效**：设置页修改密码后旧会话失效并回到登录页。

## 验证命令

```bash
curl -s http://localhost:8000/api/v1/health
curl -s http://localhost:6333/collections/zhihang_chunks
cd backend
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check app tests
cd ../frontend
npm test && npm run typecheck && npm run lint && npm run build
```

## 面试讲解要点

- **权限模型**：RBAC + 知识库成员关系，Qdrant payload 过滤与 MySQL 二次校验双保险。
- **引用快照**：`CitationSnapshot` 保留回答当时的文档版本与片段，文档更新后旧回答可识别“已更新”。
- **异步与一致性**：Celery 文档流水线、确定性 point ID 保证重试幂等、替换失败保留旧版本、事务提交后清理旧向量与旧文件。
- **混合检索**：dense + sparse 双路召回、RRF 融合、词项/可选 cross-encoder 重排、置信度阈值与拒答建单。
- **工程化**：统一响应/错误/分页、SSE 断线落库、Argon2id + JWT + refresh Cookie + token_version、Alembic、Docker Compose、CI、单元 + 集成测试。
- **诚实说明外部依赖**：仓库未内置大模型权重与公司 LLM 网关；默认使用确定性哈希 Embedding 与引用抽取式回答，配置 `EMBEDDING_MODEL_PATH` 与 `LLM_BASE_URL/LLM_MODEL` 后切换为 BGE-M3 + LLM 生成。
