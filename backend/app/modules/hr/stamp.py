"""P23 (SOP JBE-ADM-008, "capture a selfie using the Squadzip camera"): the stamp burned into a clock photo.

The web app stamps the photo in the browser before upload. The Expo app cannot draw on a photo without a heavy native
library, so it sends `photo_source=app` and the server stamps it here: a dark band at the bottom with the person's
name, the local date and time, and where it was taken (the place in words when known, else the coordinates) with the
GPS accuracy. Never raises: a photo that cannot be read is kept as it came."""

import io
import logging

from app.core.dates import TZ

log = logging.getLogger("hr.stamp")


def lines_for(name: str, at, geo: dict | None) -> list[str]:
    when = at.astimezone(TZ).strftime("%b %-d, %Y, %-I:%M %p")
    if geo and geo.get("lat") is not None:
        where = geo.get("place") or f"{geo['lat']:.5f}, {geo['lng']:.5f}"
        acc = geo.get("accuracy_m")
        where = f"{where} · accuracy {round(acc)} m" if acc is not None else where
    else:
        where = "Location not available"
    return [name or "", f"{when}  ·  {where}"]


def stamp(data: bytes, lines: list[str]) -> bytes | None:
    """JPEG bytes with the stamp band, or None when the image could not be read."""
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageOps
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        w, h = img.size
        if w > 1600:  # keep uploads small; the stamp scales with the width
            img = img.resize((1600, round(h * 1600 / w)))
            w, h = img.size
        band = max(60, round(h * 0.13))
        draw = ImageDraw.Draw(img, "RGBA")
        draw.rectangle([0, h - band, w, h], fill=(0, 0, 0, 160))
        size1, size2 = max(14, band // 3), max(12, band // 4)
        try:
            f1 = ImageFont.load_default(size=size1)
            f2 = ImageFont.load_default(size=size2)
        except TypeError:  # older Pillow without sized default fonts
            f1 = f2 = ImageFont.load_default()
        pad = max(10, w // 40)
        draw.text((pad, h - band + band * 0.14), lines[0], fill=(255, 255, 255), font=f1)
        draw.text((pad, h - band + band * 0.56), lines[1], fill=(255, 255, 255), font=f2)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=85)
        return out.getvalue()
    except Exception:
        log.exception("clock photo stamp failed")
        return None
