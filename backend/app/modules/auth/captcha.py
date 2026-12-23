"""图形验证码：生成 PNG 图片，答案放在 Redis 中一次性校验。

登录必须携带验证码；验证码在服务端只保存 5 分钟，校验成功或失败后立即删除。
图片以像素形式返回，答案不会出现在响应内容中。
"""

import base64
import io
import secrets

from PIL import Image, ImageDraw, ImageFont

from app.core.redis import get_redis

CAPTCHA_TTL_SECONDS = 300
CAPTCHA_LENGTH = 4
CAPTCHA_PREFIX = "auth:captcha:"

# 去掉 0/O、1/I 等易混淆字符，降低误输入概率。
_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_COLORS = (
    (29, 78, 216),
    (15, 118, 110),
    (180, 83, 9),
    (124, 58, 237),
    (190, 18, 60),
    (21, 128, 61),
)
_FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_WIDTH, _HEIGHT = 128, 44


def _new_code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(CAPTCHA_LENGTH))


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(_FONT_PATH, size)
    except OSError:
        # 开发机缺少字体时退回 Pillow 内置字体，仍可生成图片。
        return ImageFont.load_default(size=size)


def _png_data_url(code: str) -> str:
    image = Image.new("RGB", (_WIDTH, _HEIGHT), (241, 245, 249))
    draw = ImageDraw.Draw(image)

    for _ in range(22):
        x = secrets.randbelow(_WIDTH)
        y = secrets.randbelow(_HEIGHT)
        color = secrets.choice(_COLORS)
        draw.ellipse((x, y, x + 2, y + 2), fill=color)

    for _ in range(4):
        points = [
            (0, secrets.randbelow(_HEIGHT)),
            (_WIDTH // 3, secrets.randbelow(_HEIGHT)),
            (_WIDTH * 2 // 3, secrets.randbelow(_HEIGHT)),
            (_WIDTH, secrets.randbelow(_HEIGHT)),
        ]
        draw.line(points, fill=secrets.choice(_COLORS), width=1)

    step = _WIDTH / (len(code) + 1)
    for index, char in enumerate(code):
        glyph = Image.new("RGBA", (44, 44), (0, 0, 0, 0))
        glyph_draw = ImageDraw.Draw(glyph)
        glyph_draw.text(
            (22, 22),
            char,
            font=_font(27),
            fill=secrets.choice(_COLORS),
            anchor="mm",
        )
        glyph = glyph.rotate(secrets.randbelow(31) - 15, resample=Image.Resampling.BICUBIC)
        x = int(step * (index + 1)) - 22
        y = 22 - 22 + secrets.randbelow(5) - 2
        image.paste(glyph, (x, y), glyph)

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode()
    return f"data:image/png;base64,{encoded}"


def issue_captcha() -> dict:
    """生成验证码并写入 Redis；返回给前端的仅包含图片与一次性 ID。"""
    captcha_id = secrets.token_urlsafe(18)
    code = _new_code()
    get_redis().setex(f"{CAPTCHA_PREFIX}{captcha_id}", CAPTCHA_TTL_SECONDS, code.lower())
    return {
        "captcha_id": captcha_id,
        "image": _png_data_url(code),
        "expires_in": CAPTCHA_TTL_SECONDS,
    }


def verify_captcha(captcha_id: str, code: str) -> bool:
    """校验并消费验证码；验证码无论对错都立即失效，需重新获取。"""
    if not captcha_id or not code:
        return False

    stored = get_redis().getdel(f"{CAPTCHA_PREFIX}{captcha_id}")
    if not stored:
        return False
    return secrets.compare_digest(stored, code.strip().lower())
