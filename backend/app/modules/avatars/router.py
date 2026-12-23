from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.modules.auth import avatars

router = APIRouter(prefix="/avatars", tags=["avatars"])


@router.get("/{token}", summary="读取自定义头像")
def get_avatar(token: str) -> FileResponse:
    """令牌由服务端随机生成，URL 变化即代表头像更新，可长期缓存。"""
    path = avatars.avatar_path(token)
    return FileResponse(
        path,
        media_type="image/webp",
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )
