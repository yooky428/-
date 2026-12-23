"""自定义头像的校验、裁剪与文件存储。

自定义头像不单独建表：`users.avatar_key` 使用 `custom:<随机令牌>` 表示，
文件存放在上传目录的 `avatars/<令牌>.webp`。令牌不可猜测，因此头像接口
可以在不暴露用户 ID 的前提下公开读取；重新上传会生成新令牌，旧 URL 自动失效。
"""

import re
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe
from typing import Final

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.exceptions import AppError, ErrorCode, NotFoundError
from app.core.logging import get_logger
from app.modules.documents.storage import absolute_path, delete_file

logger = get_logger(__name__)

CUSTOM_AVATAR_PREFIX: Final = "custom:"
CUSTOM_TOKEN_BYTES: Final = 16
CUSTOM_TOKEN_PATTERN: Final = re.compile(r"^[A-Za-z0-9_-]{20,32}$")
MAX_UPLOAD_BYTES: Final = 5 * 1024 * 1024
MAX_IMAGE_PIXELS: Final = 20_000_000
MIN_IMAGE_EDGE: Final = 16
AVATAR_EDGE: Final = 512
CHUNK_SIZE: Final = 64 * 1024
ALLOWED_FORMATS: Final = frozenset({"JPEG", "MPO", "PNG", "WEBP"})

# 在 Pillow 解码前限制极端大图，避免解压炸弹消耗内存。
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


def custom_avatar_token(value: str | None) -> str | None:
    """从 avatar_key 中解析自定义头像令牌；预设头像返回 None。"""
    if not value or not value.startswith(CUSTOM_AVATAR_PREFIX):
        return None
    token = value[len(CUSTOM_AVATAR_PREFIX) :]
    return token if CUSTOM_TOKEN_PATTERN.fullmatch(token) else None


def is_custom_avatar(value: str | None) -> bool:
    return custom_avatar_token(value) is not None


def avatar_file_key(token: str) -> str:
    return f"avatars/{token}.webp"


def avatar_path(token: str) -> Path:
    if not CUSTOM_TOKEN_PATTERN.fullmatch(token):
        raise NotFoundError("头像不存在")
    path = absolute_path(avatar_file_key(token))
    if not path.is_file():
        raise NotFoundError("头像不存在")
    return path


def delete_custom_avatar(value: str | None) -> None:
    """尽力删除旧头像文件；失败只记录日志，不影响已提交的资料更新。"""
    token = custom_avatar_token(value)
    if token is None:
        return
    try:
        delete_file(avatar_file_key(token))
    except OSError:
        logger.warning("avatar_file_delete_failed", token=token)


async def read_upload(file: UploadFile) -> bytes:
    """分块读取上传内容并限制大小，避免把超大文件读入内存。"""
    content = bytearray()
    try:
        while chunk := await file.read(CHUNK_SIZE):
            if len(content) + len(chunk) > MAX_UPLOAD_BYTES:
                raise AppError(ErrorCode.FILE_TOO_LARGE, "头像图片不能超过 5 MB")
            content.extend(chunk)
    finally:
        await file.close()

    if not content:
        raise AppError(ErrorCode.VALIDATION_ERROR, "请选择要上传的头像图片")
    return bytes(content)


def process_avatar(raw: bytes) -> bytes:
    """校验图片并重新编码为 512×512 的 WebP，丢弃 EXIF 与潜在恶意内容。"""
    try:
        with Image.open(BytesIO(raw)) as source:
            if source.format not in ALLOWED_FORMATS:
                raise AppError(
                    ErrorCode.UNSUPPORTED_FILE_TYPE,
                    "仅支持 JPG、PNG、WebP 格式的图片",
                )

            width, height = source.size
            if width < MIN_IMAGE_EDGE or height < MIN_IMAGE_EDGE:
                raise AppError(ErrorCode.VALIDATION_ERROR, "图片尺寸太小，请选择至少 16×16 的图片")
            if width * height > MAX_IMAGE_PIXELS:
                raise AppError(ErrorCode.VALIDATION_ERROR, "图片像素过大，请选择更小的图片")

            source.load()
            image = ImageOps.exif_transpose(source)
            if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
                image = image.convert("RGBA")
            else:
                image = image.convert("RGB")

            image = ImageOps.fit(
                image,
                (AVATAR_EDGE, AVATAR_EDGE),
                method=Image.Resampling.LANCZOS,
            )
            output = BytesIO()
            image.save(output, format="WEBP", quality=86, method=6)
            return output.getvalue()
    except AppError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
    ) as exc:
        raise AppError(
            ErrorCode.UNSUPPORTED_FILE_TYPE,
            "无法识别该图片，请上传有效的 JPG、PNG 或 WebP 文件",
        ) from exc


def store_avatar_image(data: bytes) -> str:
    directory = absolute_path("avatars")
    directory.mkdir(parents=True, exist_ok=True)

    for _ in range(3):
        token = token_urlsafe(CUSTOM_TOKEN_BYTES)
        path = directory / f"{token}.webp"
        try:
            with path.open("xb") as output:
                output.write(data)
        except FileExistsError:
            continue
        return f"{CUSTOM_AVATAR_PREFIX}{token}"

    raise AppError(ErrorCode.INTERNAL_ERROR, "头像保存失败，请稍后重试")
