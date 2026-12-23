from io import BytesIO

import pytest
from PIL import Image

from app.core.exceptions import AppError, ErrorCode
from app.modules.auth import avatars


def _image_bytes(
    size: tuple[int, int] = (320, 180),
    image_format: str = "PNG",
) -> bytes:
    image = Image.new("RGB", size, (79, 70, 229))
    output = BytesIO()
    image.save(output, format=image_format)
    return output.getvalue()


def test_process_avatar_reencodes_to_square_webp() -> None:
    data = avatars.process_avatar(_image_bytes())
    with Image.open(BytesIO(data)) as image:
        assert image.format == "WEBP"
        assert image.size == (avatars.AVATAR_EDGE, avatars.AVATAR_EDGE)


def test_process_avatar_rejects_non_image() -> None:
    with pytest.raises(AppError) as exc:
        avatars.process_avatar(b"<svg>not an image</svg>")
    assert exc.value.code == ErrorCode.UNSUPPORTED_FILE_TYPE


def test_process_avatar_rejects_tiny_image() -> None:
    with pytest.raises(AppError) as exc:
        avatars.process_avatar(_image_bytes((8, 8)))
    assert exc.value.code == ErrorCode.VALIDATION_ERROR


def test_custom_avatar_token_parsing() -> None:
    token = "abcdefghijklmnopqrstuv"
    value = f"{avatars.CUSTOM_AVATAR_PREFIX}{token}"

    assert avatars.custom_avatar_token(value) == token
    assert avatars.is_custom_avatar(value) is True
    assert len(value) <= 32
    assert avatars.custom_avatar_token("spark") is None
    assert avatars.custom_avatar_token("custom:../escape") is None
    assert avatars.is_custom_avatar(None) is False
