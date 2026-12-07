import os
import re
import uuid
from pathlib import Path
from typing import AsyncIterator

from fastapi import HTTPException, UploadFile

from app.config import get_settings

ALLOWED_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "text/plain",
}

_DANGEROUS_TEXT_PREFIXES = (
    b"<html",
    b"<!doctype html",
    b"<svg",
    b"<script",
)


def sanitize_filename(raw: str | None) -> str:
    if not raw:
        return "untitled"
    # Strip any directory traversal or control characters
    name = raw.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return name[:255] or "untitled"


def detect_content_type(data: bytes) -> str:
    """Detect allowed file types strictly from file content magic bytes."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"

    # Check plain text: must not contain NUL bytes, must decode as UTF-8, and must not be HTML/SVG
    if b"\x00" in data[:8192]:
        raise HTTPException(status_code=422, detail="Unsupported or binary file type")

    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="Unsupported file type")

    head = data[:2048].lstrip().lower()
    if any(head.startswith(prefix) for prefix in _DANGEROUS_TEXT_PREFIXES):
        raise HTTPException(status_code=422, detail="HTML and SVG uploads are not allowed")
    if b"<svg" in head or b"<html" in head or b"<script" in head:
        raise HTTPException(status_code=422, detail="HTML and SVG uploads are not allowed")

    return "text/plain"


def _ensure_storage_dir() -> Path:
    root = Path(get_settings().storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve_storage_path(storage_key: str) -> Path:
    # Enforce strict UUID/hex-like key format so path traversal is impossible
    if not re.fullmatch(r"[a-f0-9-]{32,36}", storage_key):
        raise ValueError("Invalid storage key")
    root = _ensure_storage_dir()
    path = (root / storage_key).resolve()
    if path.parent != root:
        raise ValueError("Storage path escape detected")
    return path


async def save_upload(file: UploadFile) -> tuple[str, str, int, bytes]:
    """Read upload with streaming size limit, validate magic bytes, and save under a random key."""
    max_bytes = get_settings().max_upload_bytes
    chunks: list[bytes] = []
    total = 0

    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=422, detail=f"File exceeds maximum size of {max_bytes // (1024 * 1024)} MB")
        chunks.append(chunk)

    if total == 0:
        raise HTTPException(status_code=422, detail="Empty file uploads are not allowed")

    data = b"".join(chunks)
    content_type = detect_content_type(data)
    storage_key = str(uuid.uuid4())
    dest = resolve_storage_path(storage_key)
    dest.write_bytes(data)
    return storage_key, content_type, total, data


def delete_stored_file(storage_key: str, conn=None) -> None:
    try:
        path = resolve_storage_path(storage_key)
        if path.exists():
            os.remove(path)
    except OSError:
        pass
    if conn is not None:
        conn.execute("DELETE FROM document_blobs WHERE storage_key = %s", (storage_key,))


def save_blob_to_db(conn, storage_key: str, data: bytes) -> None:
    conn.execute(
        "INSERT INTO document_blobs (storage_key, data) VALUES (%s, %s) ON CONFLICT (storage_key) DO NOTHING",
        (storage_key, data),
    )


def ensure_local_file(conn, storage_key: str) -> Path:
    """Return local path, restoring from PostgreSQL document_blobs if ephemeral disk was wiped."""
    path = resolve_storage_path(storage_key)
    if path.exists():
        return path
    row = conn.execute("SELECT data FROM document_blobs WHERE storage_key = %s", (storage_key,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document file not found")
    path.write_bytes(bytes(row["data"]))
    return path


def iter_file_chunks(storage_key: str, chunk_size: int = 65536):
    path = resolve_storage_path(storage_key)
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            yield chunk
