import re

from pydantic import Field, field_validator

from app.schemas.common import ExtraForbidModel

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ALLOWED_ROLES = frozenset({"user", "kb_admin", "agent", "global_admin"})


class AccountCreate(ExtraForbidModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role_codes: list[str] = Field(default_factory=lambda: ["user"], min_length=1, max_length=4)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("姓名不能为空")
        return name

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not _EMAIL_PATTERN.match(email):
            raise ValueError("邮箱格式不正确")
        return email

    @field_validator("role_codes")
    @classmethod
    def normalize_roles(cls, value: list[str]) -> list[str]:
        roles = list(dict.fromkeys(value))
        invalid = [role for role in roles if role not in ALLOWED_ROLES]
        if invalid:
            raise ValueError("包含不支持的全局角色")
        return roles


class AccountRolesUpdate(ExtraForbidModel):
    role_codes: list[str] = Field(min_length=1, max_length=4)

    @field_validator("role_codes")
    @classmethod
    def normalize_roles(cls, value: list[str]) -> list[str]:
        roles = list(dict.fromkeys(value))
        invalid = [role for role in roles if role not in ALLOWED_ROLES]
        if invalid:
            raise ValueError("包含不支持的全局角色")
        return roles


class AccountStatusUpdate(ExtraForbidModel):
    status: str = Field(pattern="^(active|disabled)$")


class AccountPasswordReset(ExtraForbidModel):
    new_password: str = Field(min_length=8, max_length=128)
