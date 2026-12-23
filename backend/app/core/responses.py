from typing import Any

from app.core.context import get_request_id
from app.core.exceptions import ErrorCode


def success(
    data: Any = None,
    *,
    message: str = "操作成功",
    code: str = ErrorCode.OK,
) -> dict[str, Any]:
    """构造统一成功响应体，供 endpoint 直接返回。"""
    return {
        "success": True,
        "code": str(code),
        "message": message,
        "data": data,
        "request_id": get_request_id(),
    }
