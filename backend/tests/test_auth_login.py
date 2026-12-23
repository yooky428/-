import pytest
from pydantic import ValidationError

from app.modules.auth import captcha
from app.schemas.auth import ChangePasswordRequest, LoginRequest, ProfileUpdate


def _login_request(**overrides: str) -> LoginRequest:
    values = {
        "account": "admin@zhihang.local",
        "password": "Admin@123456",
        "captcha_id": "a" * 24,
        "captcha_code": "abcd",
    }
    values.update(overrides)
    return LoginRequest(**values)


def test_login_request_normalizes_email_and_keeps_password() -> None:
    request = _login_request(
        account="  Admin@Zhihang.Local ",
        password=" pass with spaces ",
    )
    assert request.account == "admin@zhihang.local"
    assert request.password == " pass with spaces "


def test_login_request_normalizes_phone() -> None:
    assert _login_request(account="+86 138-0013-8000").account == "13800138000"
    assert _login_request(account="13800138000").account == "13800138000"


@pytest.mark.parametrize("account", ["not-an-account", "12345", "admin@", "23800138000"])
def test_login_request_rejects_invalid_account(account: str) -> None:
    with pytest.raises(ValidationError):
        _login_request(account=account)


def test_profile_update_normalizes_name_and_avatar() -> None:
    profile = ProfileUpdate(name="  林客服  ", avatar_key="spark")
    assert profile.name == "林客服"
    assert profile.avatar_key == "spark"

    cleared = ProfileUpdate(name="林客服", avatar_key="")
    assert cleared.avatar_key is None


def test_profile_update_distinguishes_omitted_avatar() -> None:
    # 省略 avatar_key 表示保持自定义头像不变；显式 null 才恢复姓名首字。
    untouched = ProfileUpdate(name="林客服")
    assert "avatar_key" not in untouched.model_fields_set

    cleared = ProfileUpdate(name="林客服", avatar_key=None)
    assert "avatar_key" in cleared.model_fields_set


@pytest.mark.parametrize("avatar_key", ["unknown", "../avatar.png"])
def test_profile_update_rejects_unknown_avatar(avatar_key: str) -> None:
    with pytest.raises(ValidationError):
        ProfileUpdate(name="林客服", avatar_key=avatar_key)


def test_profile_update_rejects_blank_name() -> None:
    with pytest.raises(ValidationError):
        ProfileUpdate(name="   ")


def test_captcha_is_svg_and_verifies_once(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeRedis:
        def __init__(self) -> None:
            self.store: dict[str, tuple[int, str]] = {}

        def setex(self, key: str, ttl: int, value: str) -> None:
            self.store[key] = (ttl, value)

        def getdel(self, key: str) -> str | None:
            entry = self.store.pop(key, None)
            return entry[1] if entry else None

    fake = FakeRedis()
    monkeypatch.setattr(captcha, "get_redis", lambda: fake)

    data = captcha.issue_captcha()
    assert data["image"].startswith("data:image/png;base64,")
    assert data["expires_in"] == captcha.CAPTCHA_TTL_SECONDS

    key = f"{captcha.CAPTCHA_PREFIX}{data['captcha_id']}"
    ttl, stored = fake.store[key]
    assert ttl == captcha.CAPTCHA_TTL_SECONDS
    assert len(stored) == captcha.CAPTCHA_LENGTH

    assert captcha.verify_captcha(data["captcha_id"], stored.upper()) is True
    # 验证码一次有效，重复使用必须失败。
    assert captcha.verify_captcha(data["captcha_id"], stored) is False


def test_change_password_rejects_same_password() -> None:
    with pytest.raises(ValidationError):
        ChangePasswordRequest(current_password="Admin@123456", new_password="Admin@123456")


def test_change_password_accepts_valid_values() -> None:
    payload = ChangePasswordRequest(current_password="Admin@123456", new_password="NewAdmin@123")
    assert payload.new_password == "NewAdmin@123"
