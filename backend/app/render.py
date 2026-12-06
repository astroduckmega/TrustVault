import io
import textwrap
from datetime import datetime, timezone

import fitz  # PyMuPDF
from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFont

from app.storage import resolve_storage_path

LINES_PER_TEXT_PAGE = 48
MAX_RENDER_PIXELS = 4096 * 4096


def count_pages(storage_key: str, content_type: str) -> int:
    path = resolve_storage_path(storage_key)
    if content_type == "application/pdf":
        with fitz.open(path) as pdf:
            return max(1, pdf.page_count)
    if content_type in ("image/png", "image/jpeg"):
        return 1
    if content_type == "text/plain":
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = _wrap_text_lines(text)
        return max(1, (len(lines) + LINES_PER_TEXT_PAGE - 1) // LINES_PER_TEXT_PAGE)
    return 1


def _wrap_text_lines(text: str) -> list[str]:
    wrapped: list[str] = []
    for raw_line in text.splitlines() or [""]:
        parts = textwrap.wrap(raw_line, width=92, replace_whitespace=False, drop_whitespace=False)
        wrapped.extend(parts if parts else [""])
    return wrapped


def _apply_watermark(img: Image.Image, viewer_email: str) -> Image.Image:
    base = img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    watermark_text = f"{viewer_email}  |  {ts}"

    try:
        font = ImageFont.load_default(size=18)
    except TypeError:
        font = ImageFont.load_default()

    # Tile diagonal-style watermark across the page
    w, h = base.size
    step_x = max(320, w // 3)
    step_y = max(180, h // 5)
    for y in range(40, h, step_y):
        offset = 80 if (y // step_y) % 2 else 0
        for x in range(20 + offset, w, step_x):
            draw.text((x, y), watermark_text, fill=(10, 25, 47, 52), font=font)

    combined = Image.alpha_composite(base, overlay)
    return combined.convert("RGB")


def render_page_png(storage_key: str, content_type: str, page_num: int, viewer_email: str) -> bytes:
    """Render 1-indexed page_num to a watermarked PNG."""
    if page_num < 1:
        raise HTTPException(status_code=404, detail="Page not found")

    path = resolve_storage_path(storage_key)

    if content_type == "application/pdf":
        with fitz.open(path) as pdf:
            if page_num > pdf.page_count:
                raise HTTPException(status_code=404, detail="Page not found")
            page = pdf[page_num - 1]
            pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), alpha=False)
            if pix.width * pix.height > MAX_RENDER_PIXELS:
                pix = page.get_pixmap(matrix=fitz.Matrix(1.0, 1.0), alpha=False)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    elif content_type in ("image/png", "image/jpeg"):
        if page_num != 1:
            raise HTTPException(status_code=404, detail="Page not found")
        with Image.open(path) as src:
            src.load()
            img = src.convert("RGB")
            if img.width * img.height > MAX_RENDER_PIXELS:
                img.thumbnail((2400, 2400))

    elif content_type == "text/plain":
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = _wrap_text_lines(text)
        total_pages = max(1, (len(lines) + LINES_PER_TEXT_PAGE - 1) // LINES_PER_TEXT_PAGE)
        if page_num > total_pages:
            raise HTTPException(status_code=404, detail="Page not found")

        start = (page_num - 1) * LINES_PER_TEXT_PAGE
        page_lines = lines[start : start + LINES_PER_TEXT_PAGE]
        img = Image.new("RGB", (1100, 1420), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.load_default(size=16)
        except TypeError:
            font = ImageFont.load_default()
        y = 56
        for line in page_lines:
            draw.text((56, y), line, fill=(15, 23, 42), font=font)
            y += 26
    else:
        raise HTTPException(status_code=422, detail="Unsupported file type")

    watermarked = _apply_watermark(img, viewer_email)
    buf = io.BytesIO()
    watermarked.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
