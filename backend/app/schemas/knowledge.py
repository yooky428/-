from pydantic import Field, field_validator, model_validator

from app.schemas.common import ExtraForbidModel

COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"


class KnowledgeBaseCreate(ExtraForbidModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    color: str = Field(default="#2563EB", pattern=COLOR_PATTERN)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("知识库名称不能为空")
        return stripped


class KnowledgeBaseUpdate(ExtraForbidModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    color: str | None = Field(default=None, pattern=COLOR_PATTERN)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("知识库名称不能为空")
        return stripped

    @model_validator(mode="after")
    def require_one_field(self) -> "KnowledgeBaseUpdate":
        if self.name is None and self.description is None and self.color is None:
            raise ValueError("至少需要修改一个字段")
        return self


class KnowledgeBaseRecycle(ExtraForbidModel):
    confirm_name: str = Field(min_length=1, max_length=120)
    reason: str = Field(default="", max_length=255)


class KnowledgeBaseMemberCreate(ExtraForbidModel):
    user_id: int = Field(gt=0)
    is_admin: bool = False


class KnowledgeBaseMemberUpdate(ExtraForbidModel):
    is_admin: bool
