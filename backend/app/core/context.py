from contextvars import ContextVar, Token
from uuid import uuid4

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def new_request_id() -> str:
    """生成服务端请求追踪 ID。"""
    return f"req_{uuid4().hex}"


def sanitize_request_id(value: str | None) -> str | None:
    """只接受短且安全的客户端请求 ID，避免日志注入。"""
    if not value:
        return None
    candidate = value.strip()
    if not candidate or len(candidate) > 64:
        return None
    if not all(ch.isalnum() or ch in "-_." for ch in candidate):
        return None
    return candidate


def set_request_id(request_id: str) -> Token[str | None]:
    return _request_id.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    _request_id.reset(token)


def get_request_id() -> str:
    return _request_id.get() or ""
