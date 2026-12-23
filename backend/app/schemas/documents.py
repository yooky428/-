from pydantic import Field, field_validator, model_validator

from app.schemas.common import ExtraForbidModel


class DocumentUpdate(ExtraForbidModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    source: str | None = Field(default=None, max_length=255)
    version: str | None = Field(default=None, min_length=1, max_length=32)
    owner_user_id: int | None = Field(default=None, gt=0)

    @field_validator("title", "version")
    @classmethod
    def not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("字段不能为空")
        return stripped

    @model_validator(mode="after")
    def require_one_field(self) -> "DocumentUpdate":
        if (
            self.title is None
            and self.source is None
            and self.version is None
            and self.owner_user_id is None
        ):
            raise ValueError("至少需要修改一个字段")
        return self
