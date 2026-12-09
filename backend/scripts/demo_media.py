"""Generated demo pictures for `scripts/demo_reset.py`: friendly flat-illustration portraits, clock-in selfies with the
time and place stamp, and a few work scenes for the feed. Everything is drawn locally with Pillow (no downloads, no real
people). Deterministic per person, so a rerun gives the same faces."""

import hashlib
import io
import random

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # the dev venv has Pillow; say how to get it instead of a bare traceback
    raise SystemExit("demo_reset needs Pillow: backend/.venv/bin/pip install pillow")

SKIN = [(246, 214, 189), (234, 190, 153), (214, 160, 120), (176, 120, 84), (131, 88, 62), (240, 200, 170)]
HAIR = [(32, 26, 24), (58, 40, 30), (92, 62, 42), (22, 22, 28), (120, 84, 50), (66, 52, 48)]
SHIRT = [(31, 153, 221), (52, 73, 94), (86, 120, 160), (62, 130, 110), (150, 90, 120), (210, 120, 70), (88, 88, 110)]
WALL = [((226, 232, 240), (196, 208, 224)), ((238, 232, 222), (214, 204, 188)), ((222, 236, 232), (190, 214, 208)),
        ((236, 226, 236), (208, 194, 214))]


def _h(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:12], 16)


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # an older Pillow has one fixed size
        return ImageFont.load_default()


def _gradient(w: int, h: int, top, bottom) -> Image.Image:
    img = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return img


def _person(img: Image.Image, key: str, cx: float, cy: float, s: float, tilt: float = 0.0):
    """A head and shoulders centred on (cx, cy); s is the head radius in pixels. The same key gives the same person."""
    h = _h("person", key)
    skin, hair, shirt = SKIN[h % len(SKIN)], HAIR[(h >> 4) % len(HAIR)], SHIRT[(h >> 8) % len(SHIRT)]
    long_hair, glasses = bool((h >> 12) & 1), bool((h >> 13) % 4 == 0)
    d = ImageDraw.Draw(img)
    cx += tilt * s * 0.1
    if long_hair:  # hair behind the shoulders
        d.rounded_rectangle([cx - 1.02 * s, cy - 0.9 * s, cx + 1.02 * s, cy + 1.9 * s], radius=int(s * 0.7), fill=hair)
    d.ellipse([cx - 1.9 * s, cy + 1.05 * s, cx + 1.9 * s, cy + 3.6 * s], fill=shirt)  # shoulders
    d.polygon([(cx - 0.45 * s, cy + 1.05 * s), (cx, cy + 1.7 * s), (cx + 0.45 * s, cy + 1.05 * s)], fill=tuple(max(0, c - 18) for c in skin))
    d.rectangle([cx - 0.3 * s, cy + 0.6 * s, cx + 0.3 * s, cy + 1.2 * s], fill=tuple(max(0, c - 12) for c in skin))  # neck
    d.ellipse([cx - 0.82 * s, cy - 1.0 * s, cx + 0.82 * s, cy + 0.98 * s], fill=skin)  # head
    d.pieslice([cx - 0.9 * s, cy - 1.12 * s, cx + 0.9 * s, cy + 0.5 * s], 180, 360, fill=hair)  # hair on top
    if not long_hair:
        d.ellipse([cx - 0.92 * s, cy - 0.55 * s, cx - 0.72 * s, cy + 0.05 * s], fill=hair)
        d.ellipse([cx + 0.72 * s, cy - 0.55 * s, cx + 0.92 * s, cy + 0.05 * s], fill=hair)
    ey = cy - 0.05 * s
    for ex in (cx - 0.33 * s, cx + 0.33 * s):
        d.ellipse([ex - 0.09 * s, ey - 0.09 * s, ex + 0.09 * s, ey + 0.09 * s], fill=(40, 36, 36))
        if glasses:
            d.ellipse([ex - 0.24 * s, ey - 0.2 * s, ex + 0.24 * s, ey + 0.2 * s], outline=(50, 50, 60), width=max(2, int(s * 0.04)))
    if glasses:
        d.line([cx - 0.09 * s, ey, cx + 0.09 * s, ey], fill=(50, 50, 60), width=max(2, int(s * 0.04)))
    d.arc([cx - 0.3 * s, cy + 0.18 * s, cx + 0.3 * s, cy + 0.6 * s], 20, 160, fill=(150, 70, 70), width=max(2, int(s * 0.06)))


def _jpeg(img: Image.Image, quality: int = 84) -> bytes:
    b = io.BytesIO()
    img.save(b, "JPEG", quality=quality, optimize=True)
    return b.getvalue()


def avatar(key: str, size: int = 256) -> bytes:
    """A square profile portrait (JPEG)."""
    h = _h("avatar", key)
    top, bottom = WALL[h % len(WALL)]
    img = _gradient(size, size, top, bottom)
    _person(img, key, size * 0.5, size * 0.42, size * 0.2)
    return _jpeg(img, 86)


def selfie(key: str, variant: int, lines: list[str], w: int = 800, h: int = 600) -> bytes:
    """A clock-in picture: the person in front of an office wall, with the name, time and place stamped along the bottom
    the way the app stamps real clock-ins."""
    rng = random.Random(_h("selfie", key, variant))
    top, bottom = WALL[(_h("wall", key) + variant // 3) % len(WALL)]
    img = _gradient(w, h, top, bottom)
    d = ImageDraw.Draw(img)
    d.rectangle([w * 0.05, h * 0.1, w * 0.3, h * 0.5], fill=(214, 232, 246))  # a window
    d.line([w * 0.175, h * 0.1, w * 0.175, h * 0.5], fill=(240, 246, 250), width=5)
    d.rectangle([0, h * 0.86, w, h], fill=tuple(max(0, c - 40) for c in bottom))  # a desk edge
    _person(img, key, w * (0.5 + rng.uniform(-0.04, 0.04)), h * (0.4 + rng.uniform(-0.02, 0.03)), h * rng.uniform(0.17, 0.2))
    d.rectangle([0, h - 112, w, h], fill=(0, 0, 0))
    over = Image.new("RGBA", (w, 112), (0, 0, 0, 158))
    img.paste(over, (0, h - 112), over)
    d = ImageDraw.Draw(img)
    d.text((24, h - 98), lines[0], fill=(255, 255, 255), font=_font(30))
    d.text((24, h - 56), f"{lines[1]}  -  {lines[2]}", fill=(235, 235, 235), font=_font(22))
    return _jpeg(img, 82)


def scene(kind: str, w: int = 960, h: int = 640) -> bytes:
    """A simple work picture for the feed: a test handler, parcels, a meeting or a tray of sockets."""
    rng = random.Random(_h("scene", kind))
    img = _gradient(w, h, (214, 220, 228), (150, 160, 172))
    d = ImageDraw.Draw(img)
    d.rectangle([0, h * 0.72, w, h], fill=(120, 128, 138))
    if kind == "handler":
        d.rounded_rectangle([w * 0.18, h * 0.22, w * 0.82, h * 0.76], radius=18, fill=(236, 238, 242), outline=(90, 98, 110), width=4)
        d.rectangle([w * 0.24, h * 0.3, w * 0.56, h * 0.58], fill=(34, 40, 52))
        d.rectangle([w * 0.26, h * 0.33, w * 0.54, h * 0.55], fill=(31, 153, 221))
        for i in range(4):
            d.ellipse([w * (0.62 + i * 0.045), h * 0.32, w * (0.64 + i * 0.045), h * 0.35], fill=(60, 200, 110) if i < 3 else (240, 170, 50))
        d.rectangle([w * 0.62, h * 0.42, w * 0.78, h * 0.7], fill=(204, 208, 216))
        d.rectangle([w * 0.2, h * 0.76, w * 0.8, h * 0.8], fill=(70, 76, 86))
    elif kind == "parcels":
        for i in range(9):
            x, y = w * (0.1 + (i % 3) * 0.28) + rng.uniform(-12, 12), h * (0.6 - (i // 3) * 0.17)
            bw, bh = w * 0.24, h * 0.16
            d.rectangle([x, y, x + bw, y + bh], fill=(196, 150, 100), outline=(120, 86, 52), width=3)
            d.rectangle([x + bw * 0.45, y, x + bw * 0.55, y + bh], fill=(224, 196, 150))
    elif kind == "meeting":
        d.ellipse([w * 0.12, h * 0.5, w * 0.88, h * 0.82], fill=(168, 128, 92))
        for i in range(5):
            _person(img, f"meet{i}", w * (0.18 + i * 0.16), h * 0.4, h * 0.075)
        d.ellipse([w * 0.18, h * 0.54, w * 0.82, h * 0.78], fill=(190, 148, 108))
    else:  # sockets
        for r in range(5):
            for c in range(8):
                x, y = w * (0.12 + c * 0.1), h * (0.2 + r * 0.11)
                d.rounded_rectangle([x, y, x + w * 0.08, y + h * 0.085], radius=6, fill=(48, 54, 66), outline=(31, 153, 221), width=3)
                d.rectangle([x + w * 0.02, y + h * 0.02, x + w * 0.06, y + h * 0.065], fill=(214, 178, 70))
    return _jpeg(img, 82)
