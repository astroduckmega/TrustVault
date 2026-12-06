import io
import os
from datetime import datetime, timezone

import pyotp
from fastapi import HTTPException
from PIL import Image
import pytest

from app import audit, auth, render, storage


def test_sanitize_filename_strips_traversal():
    assert storage.sanitize_filename("../../etc/passwd") == "passwd"
    assert storage.sanitize_filename("..\\..\\secret.pdf") == "secret.pdf"
    assert storage.sanitize_filename("report\x00.pdf") == "report.pdf"


def test_detect_content_type_magic_bytes():
    assert storage.detect_content_type(b"%PDF-1.7\n...") == "application/pdf"
    assert storage.detect_content_type(b"\x89PNG\r\n\x1a\n\x00\x00") == "image/png"
    assert storage.detect_content_type(b"\xff\xd8\xff\xe0JFIF") == "image/jpeg"
    assert storage.detect_content_type(b"Plain confidential text\n") == "text/plain"


@pytest.mark.parametrize(
    "payload",
    [
        b"<html><body><script>alert(1)</script></body></html>",
        b"<!DOCTYPE html><html></html>",
        b"<svg xmlns='http://www.w3.org/2000/svg'></svg>",
        b"MZ\x90\x00\x03\x00\x00\x00",
    ],
)
def test_disallowed_uploads_rejected(payload):
    with pytest.raises(HTTPException) as exc:
        storage.detect_content_type(payload)
    assert exc.value.status_code == 422


def test_password_hash_and_totp():
    h = auth.hash_password("correct-horse-battery-staple")
    assert auth.verify_password(h, "correct-horse-battery-staple")
    assert not auth.verify_password(h, "wrong-password")

    secret = pyotp.random_base32()
    code = pyotp.TOTP(secret).now()
    assert auth.verify_totp(secret, code)
    assert not auth.verify_totp(secret, "000000")


def test_audit_canonical_hmac_deterministic():
    ts = datetime(2026, 12, 6, 11, 0, 0, tzinfo=timezone.utc)
    b1 = audit.canonical_bytes(1, ts, "u1", "upload", "d1", None, {"b": 2, "a": 1}, audit.GENESIS_HASH)
    b2 = audit.canonical_bytes(1, ts, "u1", "upload", "d1", None, {"a": 1, "b": 2}, audit.GENESIS_HASH)
    assert b1 == b2
    assert audit.compute_hmac("k", b1) == audit.compute_hmac("k", b2)


def test_render_watermarked_text_and_png(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.config import get_settings

    get_settings.cache_clear()
    key = "11111111-1111-1111-1111-111111111111"
    storage.resolve_storage_path(key).write_text("Confidential line 1\nLine 2", encoding="utf-8")

    out = render.render_page_png(key, "text/plain", 1, "bob@acme.com")
    img = Image.open(io.BytesIO(out))
    assert img.format == "PNG"
    assert img.size[0] > 0 and img.size[1] > 0
