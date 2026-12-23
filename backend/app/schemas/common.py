from pydantic import BaseModel, ConfigDict


class ExtraForbidModel(BaseModel):
    """所有请求体模型应继承此类，拒绝未声明字段。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ErrorDetail(BaseModel):
    field: str
    reason: str


class ApiResponse[T](BaseModel):
    success: bool = True
    code: str = "OK"
    message: str = "操作成功"
    data: T | None = None
    request_id: str = ""


class ErrorResponse(BaseModel):
    success: bool = False
    code: str
    message: str
    details: list[ErrorDetail] | None = None
    request_id: str = ""
