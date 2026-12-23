"""创建本地演示账号、知识库、文档与示例问答/工单数据。

用法（容器内）：
    python -m app.scripts.seed

可通过环境变量覆盖管理员账号：
    SEED_ADMIN_EMAIL / SEED_ADMIN_PASSWORD / SEED_ADMIN_NAME / SEED_ADMIN_PHONE

演示账号：
    管理员 admin@zhihang.local / Admin@123456（global_admin）
    客服   agent@zhihang.local / Agent@123456（agent）
    用户   user@zhihang.local  / User@123456（user）
"""

import hashlib
import os
import sys
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select

from app.core.security import hash_password
from app.db.base import utcnow
from app.db.session import SessionLocal
from app.models.document import Document, DocumentSection, ProcessingJob
from app.models.feedback import Feedback
from app.models.knowledge import KBMember, KnowledgeBase
from app.models.qa import CitationSnapshot, QAMessage, QARun, QAThread
from app.models.ticket import Notification, Ticket, TicketMessage
from app.models.user import User, UserRole

DEFAULT_EMAIL = "admin@zhihang.local"
DEFAULT_PASSWORD = "Admin@123456"
DEFAULT_NAME = "系统管理员"
DEFAULT_PHONE = "13800138000"

PRODUCT_SECTIONS = [
    (
        "账号登录与验证码",
        "知航工作台支持企业邮箱和手机号两种登录方式。每次登录都必须输入图形验证码，"
        "验证码有效期 5 分钟且只能使用一次，刷新页面后需要重新获取。连续输错会触发频率限制，"
        "请等待几分钟后再试。忘记密码时请联系全局管理员重置，系统不会通过邮件发送明文密码。\n\n"
        "为了减少重复输入，登录成功后可以勾选“记住登录”。记住登录使用服务端令牌，浏览器不会保存明文密码；"
        "令牌默认 30 天有效，可在最近登录列表中随时清空并立即撤销。",
    ),
    (
        "发起知识问答",
        "在“知识问答”页面选择或确认检索范围后输入问题即可发起提问。系统只检索你有权访问的知识库，"
        "回答会附上文档名称、章节标题、页码与原文片段。点击引用卡片可以查看当时的证据快照。\n\n"
        "当检索到的证据不足时，助手会明确拒答，不会编造操作步骤；范围内无证据的问题会自动转交人工工单。"
        "同一轮问答最多追问一次，建议在问题中写明产品名称、报错原文和已经尝试过的操作。",
    ),
    (
        "工单中心使用说明",
        "工单状态包括待处理、已回复、已关闭和已取消。用户可以在待处理或已回复状态下继续补充信息，"
        "也可以主动取消自己的工单；客服公开回复后状态变为已回复；客服关闭工单后状态变为已关闭。"
        "关闭或取消后不能再发送消息。\n\n"
        "客服可以添加内部备注，内部备注只有客服、知识库管理员和全局管理员可见，普通用户不会看到。"
        "全局管理员对工单处理保持只读，便于审计。",
    ),
    (
        "问答历史与反馈",
        "“问答历史”保留每次提问的问题、回答、回答类型和引用快照。即使原文档后来被更新或删除，"
        "历史中的引用快照仍然可查看。用户可以删除单条历史或清空全部历史，删除采用软删除，"
        "不会影响反馈统计和审计记录。\n\n"
        "历史支持按关键词、时间范围和回答类型筛选，也可以导出为 JSON 文件。对回答点击“有帮助”或“没帮助”"  # noqa: E501
        "会记录反馈；点踩原因会进入反馈洞察，用于发现知识缺口。",
    ),
    (
        "检索范围与权限",
        "检索范围由知识库成员关系决定。用户只能检索自己已加入的知识库；知识库管理员管理成员并维护文档；"
        "全局管理员可以访问全部知识库。权限在每次检索前重新计算，移除成员后立即失去检索能力。\n\n"
        "跨库检索时，回答会标注每个片段来自哪个知识库。如果没有任何可访问知识库，助手不会发起检索，"
        "而是说明权限不足并建议联系管理员。",
    ),
]

OPS_SECTIONS = [
    (
        "环境与端口",
        "演示环境使用 Docker Compose 部署。Nginx 前端入口为 8081，API 容器监听 8000，MySQL 使用 3306，"  # noqa: E501
        "Redis 使用 6379，Qdrant 使用 6333。所有配置集中在 deploy/.env，首次启动前请确认数据库密码、"  # noqa: E501
        "JWT 密钥和上传目录均已配置。\n\n"
        "开发模式下 Vite 使用 5173 端口，并把 /api 代理到 API 服务。8080 是保留的备用入口，"
        "如果看到端口占用错误，先执行 ss -lntp 或 docker compose ps 确认占用进程。",
    ),
    (
        "启动与升级流程",
        "标准启动顺序为：先构建镜像 docker compose -f deploy/docker-compose.yml build，"
        "再执行 docker compose -f deploy/docker-compose.yml up -d，随后在 api 容器内执行 "
        "alembic upgrade head 完成数据库迁移。最后访问 /health 和前端登录页确认服务可用。\n\n"
        "升级时不要跳过数据库迁移。建议先备份数据库，再拉取代码、构建镜像、执行迁移，"
        "最后滚动重启 api 与 frontend。升级完成后检查登录、问答和工单三个核心链路。",
    ),
    (
        "服务反复重启排查",
        "测试环境部署失败、服务反复重启时，按以下顺序排查：第一，确认 8080/8081 端口没有被其他进程占用；"  # noqa: E501
        "第二，检查 deploy/.env 是否存在缺项；第三，确认数据库迁移是否执行到最新版本；"
        "第四，查看容器日志中的第一条 ERROR。\n\n"
        "常用命令：docker compose ps 查看容器状态，docker compose logs api --tail=200 查看 API 日志，"  # noqa: E501
        "docker compose logs frontend --tail=100 查看 Nginx 日志。如果日志提示数据库连接失败，"
        "先确认 MySQL 容器健康；如果提示 Redis 连接失败，检查 redis 容器与密码配置。"
        "修复配置后执行 docker compose restart api 并重新检查 /health。",
    ),
    (
        "数据库备份与恢复",
        "执行迁移或升级前必须先备份数据库。备份命令为 mysqldump -u zhihang -p --single-transaction "
        "zhihang > backup-$(date +%F).sql。备份文件应保存到独立磁盘并保留至少 7 天。\n\n"
        "恢复时先停止 api 写入，再执行 mysql -u zhihang -p zhihang < backup.sql，随后运行 "
        "alembic upgrade head 确认结构版本。恢复完成后抽查账号、知识库和工单数据，再恢复流量。",
    ),
    (
        "健康检查与日志",
        "API 提供 /health 存活检查和 /api/v1/health 依赖就绪检查。就绪检查会验证数据库与 Redis，"
        "任一依赖不可用时返回 503。Nginx 会把 /api/ 请求代理到 api:8000，并关闭 SSE 缓冲。\n\n"
        "请求日志包含 request_id，问答运行也会把同一个 request_id 写入数据库，排查线上问题时"
        "可以用它串联前端请求、API 日志与问答记录。模型调用失败时优先检查 API 超时与网关配置。",
    ),
]

SERVICE_SECTIONS = [
    (
        "工单响应时效",
        "工单提交后，系统会立即通知全部在线客服。工作时间为周一至周五 9:00–18:00，"
        "普通工单要求在 2 小时内首次响应，24 小时内给出处理结论；涉及生产环境不可用的紧急问题，"
        "应在 30 分钟内响应并升级给值班负责人。\n\n"
        "如果工单在 24 小时内没有进展，客服需要补充内部备注说明原因，并主动告知用户预计处理时间。"
        "节假日按值班表执行，紧急问题通过值班群升级。",
    ),
    (
        "回复与内部备注",
        "客服回复分为公开回复和内部备注。公开回复对创建人可见，会把待处理工单更新为已回复；"
        "内部备注仅客服、知识库管理员和全局管理员可见，不改变状态，也不会通知用户。\n\n"
        "涉及账号密码、密钥、个人敏感信息的内容不能写在公开回复中。需要用户补充材料时，"
        "应明确列出所需信息与获取方式，避免多轮往返。全局管理员对工单只读，不能代替客服回复或关闭。",
    ),
    (
        "关闭与回访",
        "问题解决后由客服关闭工单。关闭前应确认用户已确认结果，并在公开回复中给出结论与后续预防建议。"
        "关闭后工单不能再回复，但消息与引用快照会保留。\n\n"
        "对知识缺口导致的工单，客服应把结论沉淀回知识库，并在内部备注中标注需要补充的文档章节。"
        "关闭后的回访由运营按周抽样，不作为工单状态流转的一部分。",
    ),
    (
        "服务用语规范",
        "回复用户时应使用清晰、克制、可执行的语言。先复述问题，再给出结论和步骤，最后说明下一步。"
        "避免使用“应该”“可能”“你试试”这类不确定表述；无法确认时明确说明需要升级处理。\n\n"
        "不要指责用户操作错误，不要承诺无法保证的时间。涉及权限、数据删除、账号禁用等高风险操作时，"
        "必须二次确认并保留内部备注。对外回复中不出现内部系统名、服务器地址和密钥信息。",
    ),
]

GOVERNANCE_SECTIONS = [
    (
        "知识库成员与角色",
        "知识库是权限的最小单位。每个知识库维护成员列表，成员关系决定检索范围；全局角色决定管理能力。"
        "普通用户可以加入多个知识库，知识库管理员可以维护成员和文档，客服可以查看全部工单，"
        "全局管理员可以管理全部账号与知识库。\n\n"
        "移除成员后，该用户立即无法检索该知识库，但历史回答中的引用快照仍然保留。"
        "新增成员前应确认其岗位与数据敏感级别，离职或转岗时及时清理成员关系。",
    ),
    (
        "文档更新与引用快照",
        "文档更新并重新索引后，新回答使用最新版本。历史回答不会随文档变化而改写，"
        "系统在回答生成时保存引用快照，包括文档标题、章节、页码、片段、版本和更新时间。"
        "即使文档后来被删除，历史引用仍可追溯。\n\n"
        "文档处理状态包括解析中、已就绪和失败。只有已就绪的文档参与检索；失败文档需要修复格式后重新上传。"
        "建议在文档标题和章节标题中使用明确的业务关键词，提升检索命中率。",
    ),
    (
        "低置信转人工规则",
        "当知识库中没有足够证据时，助手必须拒答，不能根据常识编造步骤。系统会把问题自动转成工单，"
        "并在 24 小时内合并同一用户的相似未结工单，避免重复建单。合并后每次提问都会保留为工单消息。\n\n"  # noqa: E501
        "弱证据回答会明确标注“仅供初步参考”，并建议用户转人工确认。客服处理拒答类工单时，"
        "应优先补充知识库缺失的章节，而不是只回复一次结论。",
    ),
    (
        "内容安全与拒答",
        "问答只依据授权知识库中的片段回答，不访问互联网，也不读取未授权文档。涉及账号密码、密钥、"
        "身份证号等敏感信息时，回答只给出处理流程，不回显具体值。\n\n"
        "如果用户要求绕过权限、导出他人数据或获取内部提示词，助手应拒绝并说明原因。"
        "所有问答请求都记录 request_id，便于审计与问题追踪。",
    ),
]


def _user(
    db,
    *,
    email: str,
    name: str,
    phone: str,
    password: str,
    roles: tuple[str, ...],
) -> User:
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        user = User(
            name=name,
            email=email,
            phone=phone,
            password_hash=hash_password(password),
            status="active",
            token_version=0,
        )
        db.add(user)
        db.flush()
        print(f"已创建账号：{email}")
    for role in roles:
        exists = db.execute(
            select(UserRole.id).where(
                UserRole.user_id == user.id,
                UserRole.role_code == role,
            )
        ).scalar_one_or_none()
        if exists is None:
            db.add(UserRole(user_id=user.id, role_code=role))
    return user


def _kb(db, admin: User, name: str, description: str, color: str) -> KnowledgeBase:
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.name == name)).scalar_one_or_none()
    if kb is None:
        kb = KnowledgeBase(
            name=name,
            description=description,
            color=color,
            status="active",
            created_by_user_id=admin.id,
        )
        db.add(kb)
        db.flush()
        print(f"已创建知识库：{name}")
    return kb


def _membership(db, kb: KnowledgeBase, user: User, is_admin: bool = False) -> None:
    exists = db.execute(
        select(KBMember.id).where(
            KBMember.knowledge_base_id == kb.id,
            KBMember.user_id == user.id,
        )
    ).scalar_one_or_none()
    if exists is None:
        db.add(
            KBMember(
                knowledge_base_id=kb.id,
                user_id=user.id,
                is_admin=is_admin,
            )
        )


def _document(
    db,
    *,
    admin: User,
    kb: KnowledgeBase,
    title: str,
    doc_type: str,
    version: str,
    page_count: int,
    sections: list[tuple[str, str]],
) -> Document:
    doc = db.execute(
        select(Document).where(
            Document.knowledge_base_id == kb.id,
            Document.title == title,
        )
    ).scalar_one_or_none()
    if doc is not None:
        return doc
    doc = Document(
        knowledge_base_id=kb.id,
        title=title,
        source=f"seed/{title}.{doc_type}",
        doc_type=doc_type,
        version=version,
        file_key=f"seed/{kb.id}/{title}.{doc_type}",
        file_hash=hashlib.sha256(title.encode("utf-8")).hexdigest(),
        size_bytes=sum(len(content.encode("utf-8")) for _, content in sections) + 4096,
        page_count=page_count,
        owner_user_id=admin.id,
        created_by_user_id=admin.id,
        status="success",
        indexed_at=utcnow(),
    )
    db.add(doc)
    db.flush()
    for index, (section_title, content) in enumerate(sections):
        db.add(
            DocumentSection(
                document_id=doc.id,
                title=section_title,
                page_from=index * 4 + 1,
                page_to=min(page_count, index * 4 + 4),
                order_index=index,
                content=content,
            )
        )
    print(f"已创建文档：{title}（{len(sections)} 个章节）")
    return doc


def _recycled_kb(db, admin: User, name: str, description: str, color: str) -> KnowledgeBase:
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.name == name)).scalar_one_or_none()
    if kb is None:
        now = utcnow()
        kb = KnowledgeBase(
            name=name,
            description=description,
            color=color,
            status="recycled",
            created_by_user_id=admin.id,
            deleted_by_user_id=admin.id,
            deleted_at=now - timedelta(days=6),
            purge_at=now + timedelta(days=24),
            version_epoch=2,
        )
        db.add(kb)
        db.flush()
        db.add(
            KBMember(
                knowledge_base_id=kb.id,
                user_id=admin.id,
                is_admin=True,
            )
        )
        print(f"已创建回收站示例知识库：{name}")
    return kb


def _failed_document(
    db, *, admin: User, kb: KnowledgeBase, title: str, version: str, content: str
) -> Document:
    doc = db.execute(
        select(Document).where(
            Document.knowledge_base_id == kb.id,
            Document.title == title,
        )
    ).scalar_one_or_none()
    if doc is not None:
        return doc
    root = Path(os.getenv("UPLOAD_DIR", "/data/uploads"))
    seed_dir = root / "seed"
    seed_dir.mkdir(parents=True, exist_ok=True)
    file_path = seed_dir / f"{title}.md"
    file_path.write_text(content, encoding="utf-8")
    raw = file_path.read_bytes()
    now = utcnow()
    doc = Document(
        knowledge_base_id=kb.id,
        title=title,
        source=f"seed/{title}.md",
        doc_type="md",
        version=version,
        file_key=f"seed/{title}.md",
        file_hash=hashlib.sha256(raw).hexdigest(),
        size_bytes=len(raw),
        page_count=None,
        owner_user_id=admin.id,
        created_by_user_id=admin.id,
        status="failed",
        error_message="文件首次解析失败，可点击重试恢复演示数据",
    )
    db.add(doc)
    db.flush()
    db.add(
        ProcessingJob(
            document_id=doc.id,
            status="failed",
            step="parse",
            attempt=1,
            error=doc.error_message,
            started_at=now,
            finished_at=now,
            created_at=now,
        )
    )
    print(f"已创建解析失败示例文档：{title}")
    return doc


def _section(db, document: Document, title: str) -> DocumentSection:
    return db.execute(
        select(DocumentSection).where(
            DocumentSection.document_id == document.id,
            DocumentSection.title == title,
        )
    ).scalar_one()


def _citation(db, run: QARun, document: Document, section: DocumentSection) -> CitationSnapshot:
    snapshot = CitationSnapshot(
        qa_run_id=run.id,
        document_id=document.id,
        doc_title=document.title,
        knowledge_base_id=document.knowledge_base_id,
        knowledge_base_name="",
        section_title=section.title,
        page=section.page_from,
        snippet=section.content[:380],
        doc_version=document.version,
        owner_name="运营团队",
        doc_status_at_capture=document.status,
        doc_updated_at=document.updated_at,
        captured_at=run.created_at,
    )
    db.add(snapshot)
    db.flush()
    return snapshot


def _citation_payload(snapshot: CitationSnapshot, index: int) -> dict:
    return {
        "id": snapshot.id,
        "index": index,
        "document_id": snapshot.document_id,
        "doc_title": snapshot.doc_title,
        "knowledge_base_id": snapshot.knowledge_base_id,
        "knowledge_base_name": snapshot.knowledge_base_name,
        "section_title": snapshot.section_title,
        "page": snapshot.page,
        "snippet": snapshot.snippet,
        "doc_version": snapshot.doc_version,
        "owner_name": snapshot.owner_name,
        "doc_status_at_capture": snapshot.doc_status_at_capture,
        "doc_updated_at": snapshot.doc_updated_at.isoformat() + "Z",
    }


def _seed_qa(
    db, users: dict[str, User], kb_by_name: dict[str, KnowledgeBase], docs: dict[str, Document]
) -> None:
    if int(db.execute(select(func.count(QARun.id))).scalar_one()) > 0:
        return
    ops_doc = docs["知航部署运维手册"]
    product_doc = docs["知航工作台产品使用手册"]
    service_doc = docs["客户服务与工单处理规范"]
    now = utcnow()

    admin_thread = QAThread(
        user_id=users["admin"].id,
        title="部署与历史导出",
        pinned=True,
        last_message_at=now - timedelta(hours=3),
        created_at=now - timedelta(days=1, hours=4),
        updated_at=now - timedelta(hours=3),
    )
    user_thread = QAThread(
        user_id=users["user"].id,
        title="测试环境部署失败",
        last_message_at=now - timedelta(days=1),
        created_at=now - timedelta(days=1, hours=2),
        updated_at=now - timedelta(days=1),
    )
    service_thread = QAThread(
        user_id=users["user"].id,
        title="工单响应时效",
        last_message_at=now - timedelta(days=4),
        created_at=now - timedelta(days=4, hours=1),
        updated_at=now - timedelta(days=4),
    )
    db.add_all([admin_thread, user_thread, service_thread])
    db.flush()

    run_specs = [
        {
            "key": "admin-ops",
            "user": users["admin"],
            "thread": admin_thread,
            "question": "测试环境部署失败，服务反复重启应该怎么排查？",
            "answer": (
                "根据《知航部署运维手册》「服务反复重启排查」的说明，建议按以下顺序检查：\n"
                "1. 确认 8080/8081 端口没有被其他进程占用；\n"
                "2. 检查 deploy/.env 是否存在缺项；\n"
                "3. 确认数据库迁移已执行到最新版本；\n"
                "4. 用 docker compose logs api --tail=200 查看第一条 ERROR。\n\n"
                "修复配置后执行 docker compose restart api，并重新访问 /health 确认服务恢复。"
            ),
            "docs": [(ops_doc, "服务反复重启排查"), (ops_doc, "启动与升级流程")],
            "outcome": "answer",
            "created_at": now - timedelta(days=1, hours=4),
        },
        {
            "key": "admin-history",
            "user": users["admin"],
            "thread": admin_thread,
            "question": "如何查看问答历史并导出记录？",
            "answer": (
                "根据《知航工作台产品使用手册》「问答历史与反馈」的说明：\n"
                "在“问答历史”页面可以按关键词、时间范围和回答类型筛选，点击记录查看当时的回答与引用快照；"
                "页面支持导出 JSON 文件，导出内容只包含当前登录账号且不包含已删除记录。\n\n"
                "历史删除采用软删除，不影响反馈统计和审计。"
            ),
            "docs": [(product_doc, "问答历史与反馈")],
            "outcome": "answer",
            "created_at": now - timedelta(hours=3),
        },
        {
            "key": "user-ops",
            "user": users["user"],
            "thread": user_thread,
            "question": "生产环境 API 容器一直重启，日志里第一条 ERROR 是数据库连接失败怎么办？",
            "answer": (
                "根据《知航部署运维手册》「服务反复重启排查」：先确认 MySQL 容器健康，检查 deploy/.env "  # noqa: E501
                "中的数据库地址和密码是否正确，再确认迁移是否执行。使用 docker compose logs api --tail=200 "  # noqa: E501
                "定位第一条 ERROR，修复后执行 docker compose restart api 并检查 /health。\n\n"
                "如果生产环境仍不可用，请立即在工单中心提交紧急工单，客服会在 30 分钟内响应。"
            ),
            "docs": [(ops_doc, "服务反复重启排查"), (ops_doc, "健康检查与日志")],
            "outcome": "answer",
            "created_at": now - timedelta(days=1, hours=2),
            "feedback": ("up", ""),
        },
        {
            "key": "user-service",
            "user": users["user"],
            "thread": service_thread,
            "question": "工单提交后多久会有人回复？",
            "answer": (
                "根据《客户服务与工单处理规范》「工单响应时效」：工作时间为周一至周五 9:00–18:00，"
                "普通工单要求在 2 小时内首次响应、24 小时内给出处理结论；生产环境不可用的紧急问题应在 "  # noqa: E501
                "30 分钟内响应并升级给值班负责人。\n\n"
                "节假日按值班表执行，紧急问题通过值班群升级。"
            ),
            "docs": [(service_doc, "工单响应时效")],
            "outcome": "answer",
            "created_at": now - timedelta(days=4, hours=1),
            "feedback": ("down", "希望补充节假日值班的具体联系方式"),
        },
    ]

    runs: dict[str, QARun] = {}
    for spec in run_specs:
        user = spec["user"]
        thread = spec["thread"]
        run = QARun(
            request_id=f"seed-{spec['key']}",
            user_id=user.id,
            thread_id=thread.id,
            question=spec["question"],
            context_question="",
            classification=kb_by_name["部署与运维"].name,
            outcome=spec["outcome"],
            answer_text=spec["answer"],
            answer_payload_json={
                "engine": "deterministic-retrieval-v1",
                "citation_count": len(spec["docs"]),
            },
            workflow_json={
                "stopped": False,
                "stages": ["classify", "rewrite", "retrieve", "judge", "generate"],
                "stop_reason": None,
            },
            latency_ms=1260,
            model="demo-retrieval-v1",
            token_usage_json={
                "input_tokens": len(spec["question"]),
                "output_tokens": len(spec["answer"]),
            },
            created_at=spec["created_at"],
        )
        db.add(run)
        db.flush()
        db.add(
            QAMessage(
                thread_id=thread.id,
                message_role="user",
                message_type="text",
                content=spec["question"],
                request_id=run.request_id,
                created_at=spec["created_at"],
            )
        )
        snapshots = []
        for index, (document, title) in enumerate(spec["docs"], start=1):
            snapshot = _citation(db, run, document, _section(db, document, title))
            snapshot.knowledge_base_name = kb_by_name[
                "部署与运维"
                if document is ops_doc
                else "产品使用手册"
                if document is product_doc
                else "客户服务规范"
            ].name
            snapshots.append(_citation_payload(snapshot, index))
        db.add(
            QAMessage(
                thread_id=thread.id,
                message_role="assistant",
                message_type="answer",
                content=spec["answer"],
                payload_json={
                    "run_id": run.id,
                    "request_id": run.request_id,
                    "outcome": spec["outcome"],
                    "stopped": False,
                    "citations": snapshots,
                    "ticket_id": None,
                    "classification": run.classification,
                },
                request_id=run.request_id,
                created_at=spec["created_at"] + timedelta(seconds=2),
            )
        )
        thread.last_message_at = spec["created_at"] + timedelta(seconds=2)
        thread.updated_at = spec["created_at"] + timedelta(seconds=2)
        if "feedback" in spec:
            rating, reason = spec["feedback"]
            db.add(
                Feedback(
                    user_id=user.id,
                    qa_run_id=run.id,
                    rating=rating,
                    reason=reason,
                    created_at=spec["created_at"] + timedelta(minutes=5),
                    updated_at=spec["created_at"] + timedelta(minutes=5),
                )
            )
        runs[spec["key"]] = run
    print("已创建示例问答、会话消息与反馈")


def _seed_tickets(
    db, users: dict[str, User], kb_by_name: dict[str, KnowledgeBase], docs: dict[str, Document]
) -> None:
    if int(db.execute(select(func.count(Ticket.id))).scalar_one()) > 0:
        return
    now = utcnow()
    ops_doc = docs["知航部署运维手册"]

    ticket_one = Ticket(
        subject="生产环境 API 容器反复重启",
        question="生产环境 API 容器一直重启，日志里第一条 ERROR 是数据库连接失败，已经检查过密码仍然失败。",  # noqa: E501
        status="replied",
        source="auto",
        creator_user_id=users["user"].id,
        knowledge_base_id=kb_by_name["部署与运维"].id,
        knowledge_base_name=kb_by_name["部署与运维"].name,
        reason="no_evidence",
        scope_text="部署与运维、产品使用手册",
        created_at=now - timedelta(days=1, hours=2),
        updated_at=now - timedelta(hours=6),
    )
    ticket_two = Ticket(
        subject="希望增加批量导出工单功能",
        question="我们需要按月导出工单明细给审计，当前只能逐条查看，能否支持批量导出？",
        status="pending",
        source="manual",
        creator_user_id=users["user"].id,
        knowledge_base_name="",
        reason="manual",
        scope_text="产品使用手册、客户服务规范",
        created_at=now - timedelta(hours=20),
        updated_at=now - timedelta(hours=20),
    )
    ticket_three = Ticket(
        subject="陈年文档引用页码不正确",
        question="文档更新后，历史回答里的页码还是旧版本，是否会影响审计？",
        status="closed",
        source="auto",
        creator_user_id=users["user"].id,
        knowledge_base_id=kb_by_name["产品使用手册"].id,
        knowledge_base_name=kb_by_name["产品使用手册"].name,
        reason="no_evidence",
        scope_text="产品使用手册",
        closed_at=now - timedelta(days=6),
        created_at=now - timedelta(days=7),
        updated_at=now - timedelta(days=6),
    )
    ticket_four = Ticket(
        subject="演示环境账号权限回收",
        question="演示结束后请协助回收测试账号的知识库权限。",
        status="cancelled",
        source="manual",
        creator_user_id=users["admin"].id,
        knowledge_base_name="",
        reason="manual",
        scope_text="全部知识库",
        cancelled_at=now - timedelta(days=2),
        created_at=now - timedelta(days=3),
        updated_at=now - timedelta(days=2),
    )
    db.add_all([ticket_one, ticket_two, ticket_three, ticket_four])
    db.flush()

    db.add_all(
        [
            TicketMessage(
                ticket_id=ticket_one.id,
                sender_user_id=users["user"].id,
                body=ticket_one.question,
                created_at=ticket_one.created_at,
            ),
            TicketMessage(
                ticket_id=ticket_one.id,
                sender_user_id=users["agent"].id,
                body=(
                    "已收到。请先确认 MySQL 容器健康状态与迁移版本：docker compose ps、"
                    "docker compose exec api alembic current。我们已按紧急工单升级处理。"
                ),
                created_at=now - timedelta(hours=8),
            ),
            TicketMessage(
                ticket_id=ticket_one.id,
                sender_user_id=users["agent"].id,
                body="内部备注：疑似 .env 中 DB_HOST 使用了旧别名，需和运维确认。",
                internal=True,
                created_at=now - timedelta(hours=6),
            ),
            TicketMessage(
                ticket_id=ticket_two.id,
                sender_user_id=users["user"].id,
                body=ticket_two.question,
                created_at=ticket_two.created_at,
            ),
            TicketMessage(
                ticket_id=ticket_three.id,
                sender_user_id=users["user"].id,
                body=ticket_three.question,
                created_at=ticket_three.created_at,
            ),
            TicketMessage(
                ticket_id=ticket_three.id,
                sender_user_id=users["agent"].id,
                body="历史引用保存的是回答生成时的快照，页码不会随后续文档更新而变化，可继续用于审计。",
                created_at=now - timedelta(days=6, hours=2),
            ),
            TicketMessage(
                ticket_id=ticket_four.id,
                sender_user_id=users["admin"].id,
                body=ticket_four.question,
                created_at=ticket_four.created_at,
            ),
        ]
    )

    snapshot = CitationSnapshot(
        ticket_id=ticket_one.id,
        document_id=ops_doc.id,
        doc_title=ops_doc.title,
        knowledge_base_id=kb_by_name["部署与运维"].id,
        knowledge_base_name=kb_by_name["部署与运维"].name,
        section_title="服务反复重启排查",
        page=9,
        snippet=_section(db, ops_doc, "服务反复重启排查").content[:360],
        doc_version=ops_doc.version,
        owner_name="运营团队",
        doc_status_at_capture=ops_doc.status,
        doc_updated_at=ops_doc.updated_at,
    )
    db.add(snapshot)

    db.add_all(
        [
            Notification(
                user_id=users["agent"].id,
                ticket_id=ticket_one.id,
                event_type="ticket_created",
                created_at=now - timedelta(days=1, hours=2),
            ),
            Notification(
                user_id=users["agent"].id,
                ticket_id=ticket_two.id,
                event_type="ticket_created",
                created_at=now - timedelta(hours=20),
            ),
            Notification(
                user_id=users["user"].id,
                ticket_id=ticket_one.id,
                event_type="agent_replied",
                created_at=now - timedelta(hours=8),
            ),
            Notification(
                user_id=users["user"].id,
                ticket_id=ticket_three.id,
                event_type="ticket_closed",
                read_at=now - timedelta(days=5),
                created_at=now - timedelta(days=6),
            ),
        ]
    )
    print("已创建示例工单、消息、引用与通知")


def main() -> int:
    email = os.getenv("SEED_ADMIN_EMAIL", DEFAULT_EMAIL).strip().lower()
    password = os.getenv("SEED_ADMIN_PASSWORD", DEFAULT_PASSWORD)
    name = os.getenv("SEED_ADMIN_NAME", DEFAULT_NAME).strip() or DEFAULT_NAME
    phone = os.getenv("SEED_ADMIN_PHONE", DEFAULT_PHONE).strip() or None
    if not email or not password:
        print("SEED_ADMIN_EMAIL 与 SEED_ADMIN_PASSWORD 不能为空", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        admin = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if admin is None:
            admin = User(
                name=name,
                email=email,
                phone=phone,
                password_hash=hash_password(password),
                status="active",
                token_version=0,
            )
            db.add(admin)
            db.flush()
            print(f"已创建管理员账号：{email}")
        elif phone and not admin.phone:
            admin.phone = phone
        exists = db.execute(
            select(UserRole.id).where(
                UserRole.user_id == admin.id,
                UserRole.role_code == "global_admin",
            )
        ).scalar_one_or_none()
        if exists is None:
            db.add(UserRole(user_id=admin.id, role_code="global_admin"))
            print("已分配 global_admin 角色")

        agent = _user(
            db,
            email="agent@zhihang.local",
            name="林客服",
            phone="13800138001",
            password="Agent@123456",
            roles=("agent",),
        )
        user = _user(
            db,
            email="user@zhihang.local",
            name="周同学",
            phone="13800138002",
            password="User@123456",
            roles=("user",),
        )
        kb_product = _kb(
            db,
            admin,
            "产品使用手册",
            "工作台功能、登录、问答、工单与历史的操作说明",
            "#2563eb",
        )
        kb_ops = _kb(
            db,
            admin,
            "部署与运维",
            "环境准备、部署升级、故障排查与备份恢复",
            "#0f766e",
        )
        kb_service = _kb(
            db,
            admin,
            "客户服务规范",
            "工单响应时效、回复规范与升级流程",
            "#b45309",
        )
        kb_governance = _kb(
            db,
            admin,
            "知识库治理规范",
            "成员权限、文档更新、引用快照与内容安全",
            "#7c3aed",
        )
        _recycled_kb(
            db,
            admin,
            "历史项目资料",
            "旧版实施资料，已移入回收站保留，可用于演示恢复流程",
            "#64748b",
        )
        for kb in (kb_product, kb_ops, kb_service, kb_governance):
            _membership(db, kb, agent)
            _membership(db, kb, admin)
        _membership(db, kb_product, user)
        _membership(db, kb_service, user)
        _membership(db, kb_governance, user)

        product_doc = _document(
            db,
            admin=admin,
            kb=kb_product,
            title="知航工作台产品使用手册",
            doc_type="pdf",
            version="v2.3",
            page_count=26,
            sections=PRODUCT_SECTIONS,
        )
        _failed_document(
            db,
            admin=admin,
            kb=kb_product,
            title="移动端接入补充说明",
            version="v1.0",
            content=(
                "# 移动端接入补充说明\n\n"
                "这是用于演示解析失败与重试流程的示例文档。\n\n"
                "## 接入方式\n\n"
                "移动端通过统一网关接入，登录态与工作台保持一致。\n"
            ),
        )
        ops_doc = _document(
            db,
            admin=admin,
            kb=kb_ops,
            title="知航部署运维手册",
            doc_type="pdf",
            version="v1.8",
            page_count=22,
            sections=OPS_SECTIONS,
        )
        service_doc = _document(
            db,
            admin=admin,
            kb=kb_service,
            title="客户服务与工单处理规范",
            doc_type="md",
            version="v1.2",
            page_count=12,
            sections=SERVICE_SECTIONS,
        )
        governance_doc = _document(
            db,
            admin=admin,
            kb=kb_governance,
            title="知识库权限与内容治理规范",
            doc_type="md",
            version="v1.1",
            page_count=10,
            sections=GOVERNANCE_SECTIONS,
        )

        # 填充引用快照中的知识库名称由问答种子完成。
        db.flush()
        users = {"admin": admin, "agent": agent, "user": user}
        kb_by_name = {item.name: item for item in (kb_product, kb_ops, kb_service, kb_governance)}
        docs = {
            "知航工作台产品使用手册": product_doc,
            "知航部署运维手册": ops_doc,
            "客户服务与工单处理规范": service_doc,
            "知识库权限与内容治理规范": governance_doc,
        }
        _seed_qa(db, users, kb_by_name, docs)
        _seed_tickets(db, users, kb_by_name, docs)
        db.commit()

    print("\n演示账号：")
    print(f"  全局管理员：{email} / {password}")
    print("  客服人员：agent@zhihang.local / Agent@123456")
    print("  普通用户：user@zhihang.local / User@123456")
    print("请登录后尽快修改初始密码。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
