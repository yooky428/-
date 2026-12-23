import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import ExtraForbidModel

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")
AVATAR_KEYS = frozenset(
    {
        "spark",
        "orbit",
        "leaf",
        "sun",
        "flame",
        "wave",
        "moon",
        "shield",
        "star",
        "book",
        "mountain",
        "heart",
    }
)


class CaptchaData(ExtraForbidModel):
    captcha_id: str
    image: str
    expires_in: int


class LoginRequest(BaseModel):
    """登录请求；账号支持邮箱或手机号，密码保持原样（不裁剪首尾空格）。"""

    model_config = ConfigDict(extra="forbid")

    account: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    captcha_id: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    captcha_code: str = Field(min_length=4, max_length=8)

    @field_validator("account")
    @classmethod
    def normalize_account(cls, value: str) -> str:
        account = value.strip()
        if "@" in account:
            email = account.lower()
            if not _EMAIL_PATTERN.match(email):
                raise ValueError("邮箱格式不正确")
            return email

        # 允许用户输入 138-0013-8000、+86 13800138000 等常见写法。
        phone = re.sub(r"[\s-]", "", account)
        if phone.startswith("+86"):
            phone = phone[3:]
        elif phone.startswith("86") and len(phone) == 13:
            phone = phone[2:]
        if not _PHONE_PATTERN.match(phone):
            raise ValueError("请输入有效的邮箱或手机号")
        return phone


class UserBrief(ExtraForbidModel):
    id: int
    name: str
    email: str
    phone: str | None = None
    avatar_key: str | None = None
    status: str
    roles: list[str]


class ChangePasswordRequest(BaseModel):
    """修改当前账号密码；不对密码做首尾空白裁剪。"""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def reject_same_password(self) -> "ChangePasswordRequest":
        if self.current_password == self.new_password:
            raise ValueError("新密码不能与当前密码相同")
        return self


class ProfileUpdate(ExtraForbidModel):
    name: str = Field(min_length=1, max_length=80)
    avatar_key: str | None = Field(default=None, max_length=32)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("姓名不能为空")
        return name

    @field_validator("avatar_key")
    @classmethod
    def normalize_avatar_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        key = value.strip()
        if not key:
            return None
        if key not in AVATAR_KEYS:
            raise ValueError("头像预设不存在")
        return key


class KnowledgeBaseAccessItem(ExtraForbidModel):
    id: int
    name: str
    is_admin: bool
    can_manage: bool


class LoginData(ExtraForbidModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    user: UserBrief
    remember_token: str | None = None
    remember_expires_in: int | None = None


class RememberLoginRequest(ExtraForbidModel):
    remember_token: str = Field(min_length=20, max_length=128)
    captcha_id: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    captcha_code: str = Field(min_length=4, max_length=8)


class RememberTokenRequest(ExtraForbidModel):
    remember_token: str = Field(min_length=20, max_length=128)


class MeData(ExtraForbidModel):
    user: UserBrief
    roles: list[str]
    capabilities: dict[str, bool]
    knowledge_bases: list[KnowledgeBaseAccessItem]


class LogoutData(ExtraForbidModel):
    logged_out: bool
