from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.context import get_request_id
from app.core.logging import get_logger

logger = get_logger(__name__)


class ErrorCode(StrEnum):
    OK = "OK"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INVALID_REQUEST = "INVALID_REQUEST"
    UNAUTHORIZED = "UNAUTHORIZED"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    CAPTCHA_INVALID = "CAPTCHA_INVALID"
    REMEMBER_TOKEN_INVALID = "REMEMBER_TOKEN_INVALID"
    ACCOUNT_DISABLED = "ACCOUNT_DISABLED"
    FORBIDDEN = "FORBIDDEN"
    CSRF_FAILED = "CSRF_FAILED"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    DUPLICATE_EMAIL = "DUPLICATE_EMAIL"
    DUPLICATE_KB_NAME = "DUPLICATE_KB_NAME"
    DUPLICATE_DOCUMENT = "DUPLICATE_DOCUMENT"
    DUPLICATE_MEMBER = "DUPLICATE_MEMBER"
    LAST_ADMIN_REQUIRED = "LAST_ADMIN_REQUIRED"
    KB_RECYCLED = "KB_RECYCLED"
    KB_NOT_RECYCLED = "KB_NOT_RECYCLED"
    RECYCLE_EXPIRED = "RECYCLE_EXPIRED"
    DOCUMENT_BUSY = "DOCUMENT_BUSY"
    TICKET_TERMINAL = "TICKET_TERMINAL"
    UNSUPPORTED_FILE_TYPE = "UNSUPPORTED_FILE_TYPE"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    PAGE_LIMIT_EXCEEDED = "PAGE_LIMIT_EXCEEDED"
    RATE_LIMITED = "RATE_LIMITED"
    MODEL_TIMEOUT = "MODEL_TIMEOUT"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


# 与《API 接口设计》3.3/3.4 一致
DEFAULT_STATUS_BY_CODE: dict[ErrorCode, int] = {
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.INVALID_REQUEST: 400,
    ErrorCode.UNAUTHORIZED: 401,
    ErrorCode.TOKEN_EXPIRED: 401,
    ErrorCode.INVALID_CREDENTIALS: 401,
    ErrorCode.CAPTCHA_INVALID: 400,
    ErrorCode.REMEMBER_TOKEN_INVALID: 401,
    ErrorCode.ACCOUNT_DISABLED: 403,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.CSRF_FAILED: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.CONFLICT: 409,
    ErrorCode.DUPLICATE_EMAIL: 409,
    ErrorCode.DUPLICATE_KB_NAME: 409,
    ErrorCode.DUPLICATE_DOCUMENT: 409,
    ErrorCode.DUPLICATE_MEMBER: 409,
    ErrorCode.LAST_ADMIN_REQUIRED: 409,
    ErrorCode.KB_RECYCLED: 409,
    ErrorCode.KB_NOT_RECYCLED: 409,
    ErrorCode.RECYCLE_EXPIRED: 410,
    ErrorCode.DOCUMENT_BUSY: 409,
    ErrorCode.TICKET_TERMINAL: 409,
    ErrorCode.UNSUPPORTED_FILE_TYPE: 415,
    ErrorCode.FILE_TOO_LARGE: 413,
    ErrorCode.PAGE_LIMIT_EXCEEDED: 422,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.MODEL_TIMEOUT: 504,
    ErrorCode.MODEL_UNAVAILABLE: 503,
    ErrorCode.INTERNAL_ERROR: 500,
    ErrorCode.SERVICE_UNAVAILABLE: 503,
}

DEFAULT_MESSAGE_BY_CODE: dict[ErrorCode, str] = {
    ErrorCode.VALIDATION_ERROR: "参数校验失败",
    ErrorCode.INVALID_REQUEST: "请求语义不合法",
    ErrorCode.UNAUTHORIZED: "未认证或登录已失效",
    ErrorCode.TOKEN_EXPIRED: "登录已过期，请重新登录",
    ErrorCode.INVALID_CREDENTIALS: "账号或密码错误",
    ErrorCode.CAPTCHA_INVALID: "验证码错误或已过期，请刷新后重试",
    ErrorCode.REMEMBER_TOKEN_INVALID: "记住登录已失效，请使用密码登录",
    ErrorCode.ACCOUNT_DISABLED: "账号已被禁用",
    ErrorCode.FORBIDDEN: "没有操作权限",
    ErrorCode.CSRF_FAILED: "请求来源校验失败",
    ErrorCode.NOT_FOUND: "资源不存在",
    ErrorCode.CONFLICT: "业务冲突",
    ErrorCode.DUPLICATE_EMAIL: "邮箱已存在",
    ErrorCode.DUPLICATE_KB_NAME: "知识库名称已存在",
    ErrorCode.DUPLICATE_DOCUMENT: "该知识库已存在相同文件",
    ErrorCode.DUPLICATE_MEMBER: "用户已是知识库成员",
    ErrorCode.LAST_ADMIN_REQUIRED: "不能移除或降级最后一个管理员",
    ErrorCode.KB_RECYCLED: "知识库在回收站中，操作不可用",
    ErrorCode.KB_NOT_RECYCLED: "知识库不在回收站中",
    ErrorCode.RECYCLE_EXPIRED: "回收站已过期，无法恢复",
    ErrorCode.DOCUMENT_BUSY: "文档正在处理中",
    ErrorCode.TICKET_TERMINAL: "工单已关闭或取消",
    ErrorCode.UNSUPPORTED_FILE_TYPE: "不支持的文件类型",
    ErrorCode.FILE_TOO_LARGE: "文件超过大小限制",
    ErrorCode.PAGE_LIMIT_EXCEEDED: "PDF 页数超过限制",
    ErrorCode.RATE_LIMITED: "请求过于频繁，请稍后再试",
    ErrorCode.MODEL_TIMEOUT: "模型调用超时",
    ErrorCode.MODEL_UNAVAILABLE: "模型服务暂不可用",
    ErrorCode.INTERNAL_ERROR: "服务器内部错误",
    ErrorCode.SERVICE_UNAVAILABLE: "依赖服务暂不可用",
}


class AppError(Exception):
    """业务异常基类；由全局异常处理器转换为统一失败响应。"""

    def __init__(
        self,
        code: ErrorCode = ErrorCode.INVALID_REQUEST,
        message: str | None = None,
        *,
        status_code: int | None = None,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        self.code = code
        self.message = message or DEFAULT_MESSAGE_BY_CODE.get(code, "请求失败")
        self.status_code = status_code or DEFAULT_STATUS_BY_CODE.get(code, 400)
        self.details = details
        super().__init__(self.message)


class UnauthorizedError(AppError):
    def __init__(self, message: str | None = None) -> None:
        super().__init__(ErrorCode.UNAUTHORIZED, message)


class TokenExpiredError(AppError):
    def __init__(self, message: str | None = None) -> None:
        super().__init__(ErrorCode.TOKEN_EXPIRED, message)


class ForbiddenError(AppError):
    def __init__(self, message: str | None = None) -> None:
        super().__init__(ErrorCode.FORBIDDEN, message)


class NotFoundError(AppError):
    def __init__(self, message: str | None = None) -> None:
        super().__init__(ErrorCode.NOT_FOUND, message)


class ConflictError(AppError):
    def __init__(
        self, message: str | None = None, *, details: list[dict[str, Any]] | None = None
    ) -> None:
        super().__init__(ErrorCode.CONFLICT, message, details=details)


class ServiceUnavailableError(AppError):
    def __init__(
        self, message: str | None = None, *, details: list[dict[str, Any]] | None = None
    ) -> None:
        super().__init__(ErrorCode.SERVICE_UNAVAILABLE, message, details=details)


def failure_payload(
    code: ErrorCode | str,
    message: str,
    details: list[dict[str, Any]] | None,
    request_id: str,
) -> dict[str, Any]:
    return {
        "success": False,
        "code": str(code),
        "message": message,
        "details": details,
        "request_id": request_id,
    }


def _validation_details(exc: RequestValidationError) -> list[dict[str, Any]]:
    details: list[dict[str, Any]] = []
    for error in exc.errors():
        location = [str(part) for part in error.get("loc", []) if part not in ("body", "query")]
        details.append(
            {
                "field": ".".join(location) or "request",
                "reason": error.get("msg", "参数不合法"),
            }
        )
    return details


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=failure_payload(exc.code, exc.message, exc.details, get_request_id()),
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=failure_payload(
            ErrorCode.VALIDATION_ERROR,
            DEFAULT_MESSAGE_BY_CODE[ErrorCode.VALIDATION_ERROR],
            _validation_details(exc),
            get_request_id(),
        ),
    )


async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {
        401: ErrorCode.UNAUTHORIZED,
        403: ErrorCode.FORBIDDEN,
        404: ErrorCode.NOT_FOUND,
        405: ErrorCode.INVALID_REQUEST,
        409: ErrorCode.CONFLICT,
        413: ErrorCode.FILE_TOO_LARGE,
        415: ErrorCode.UNSUPPORTED_FILE_TYPE,
        422: ErrorCode.VALIDATION_ERROR,
        429: ErrorCode.RATE_LIMITED,
        503: ErrorCode.SERVICE_UNAVAILABLE,
    }.get(exc.status_code, ErrorCode.INTERNAL_ERROR)
    message = exc.detail if isinstance(exc.detail, str) else DEFAULT_MESSAGE_BY_CODE.get(code, "")
    return JSONResponse(
        status_code=exc.status_code,
        content=failure_payload(code, message, None, get_request_id()),
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled_exception", path=request.url.path)
    return JSONResponse(
        status_code=500,
        content=failure_payload(
            ErrorCode.INTERNAL_ERROR,
            DEFAULT_MESSAGE_BY_CODE[ErrorCode.INTERNAL_ERROR],
            None,
            get_request_id(),
        ),
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_error_handler)
