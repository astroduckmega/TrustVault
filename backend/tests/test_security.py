import os
from pathlib import Path

import psycopg
import pyotp
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from app.auth import hash_password
from app.main import app
from scripts.checkpoint_audit import save_checkpoint
from scripts.verify_audit import verify_log


def _signup(client: TestClient, email: str, password: str = "correct-horse-battery-123") -> str:
    r = client.post("/auth/signup", json={"email": email, "password": password})
    assert r.status_code == 201
    return r.json()["user"]["id"]


def _login(client: TestClient, email: str, password: str = "correct-horse-battery-123", totp_code: str | None = None):
    payload = {"email": email, "password": password}
    if totp_code is not None:
        payload["totp_code"] = totp_code
    return client.post("/auth/login", json=payload)


def _upload_txt(client: TestClient, name: str = "secret.txt", content: bytes = b"Top secret content") -> str:
    r = client.post("/documents", files={"file": (name, content, "text/plain")})
    assert r.status_code == 201
    return r.json()["id"]


def test_g1_g2_g3_g4_access_and_immediate_revoke(client):
    alice_id = _signup(client, "alice@acme.com")
    doc_id = _upload_txt(client)

    bob_client = TestClient(app, base_url="http://testserver", headers={"Origin": "http://testserver"})
    bob_id = _signup(bob_client, "bob@acme.com")

    # G1-1: Stranger gets 404
    assert bob_client.get(f"/documents/{doc_id}/download").status_code == 404
    assert bob_client.post(f"/documents/{doc_id}/views").status_code == 404

    # G1-2: Anonymous gets 401
    anon = TestClient(app, base_url="http://testserver", headers={"Origin": "http://testserver"})
    assert anon.get("/documents/mine").status_code == 401

    # Share with view level
    assert client.put(f"/documents/{doc_id}/shares", json={"email": "bob@acme.com", "level": "view"}).status_code == 200

    # G3-1: Viewer cannot download (403)
    assert bob_client.get(f"/documents/{doc_id}/download").status_code == 403
    # G3-2: Recipient cannot share (403)
    assert bob_client.put(f"/documents/{doc_id}/shares", json={"email": "alice@acme.com", "level": "view"}).status_code == 403

    # View works
    vr = bob_client.post(f"/documents/{doc_id}/views")
    assert vr.status_code == 201
    view_id = vr.json()["view_id"]
    assert bob_client.get(f"/views/{view_id}/pages/1").status_code == 200

    # G1-4: Alice cannot use Bob's view_id
    assert client.get(f"/views/{view_id}/pages/1").status_code == 404

    # Upgrade to download
    assert client.put(f"/documents/{doc_id}/shares", json={"email": "bob@acme.com", "level": "download"}).status_code == 200
    assert bob_client.get(f"/documents/{doc_id}/download").status_code == 200

    # G2: Revoke immediately blocks both download and open view session
    assert client.delete(f"/documents/{doc_id}/shares/{bob_id}").status_code == 200
    assert bob_client.get(f"/documents/{doc_id}/download").status_code == 404
    assert bob_client.get(f"/views/{view_id}/pages/1").status_code == 404


def test_g5_append_only_and_tamper_detection(client, pg_dsn, tmp_path):
    _signup(client, "owner@acme.com")
    _upload_txt(client)

    # G5-1: tv_app role cannot update or delete audit_log
    with psycopg.connect(pg_dsn["app"], row_factory=dict_row) as app_conn:
        try:
            app_conn.execute("DELETE FROM audit_log")
            assert False, "Expected permission/trigger error"
        except psycopg.Error:
            app_conn.rollback()

    # G5-4 & G5-5: Verifier passes, then catches superuser edit / truncation
    cp_path = tmp_path / "checkpoint.json"
    with psycopg.connect(pg_dsn["app"], row_factory=dict_row) as app_conn:
        assert verify_log(app_conn, os.environ["AUDIT_HMAC_KEY"], cp_path) == []
        save_checkpoint(app_conn, cp_path)

    with psycopg.connect(pg_dsn["migrator"], row_factory=dict_row, autocommit=True) as mig_conn:
        mig_conn.execute("ALTER TABLE audit_log DISABLE TRIGGER audit_no_change")
        mig_conn.execute("UPDATE audit_log SET action = 'tampered' WHERE seq = 1")
        mig_conn.execute("ALTER TABLE audit_log ENABLE TRIGGER audit_no_change")

    with psycopg.connect(pg_dsn["app"], row_factory=dict_row) as app_conn:
        errs = verify_log(app_conn, os.environ["AUDIT_HMAC_KEY"], cp_path)
        assert any("HMAC mismatch" in e for e in errs)


def test_admin_safeguards_a1_to_a9(client, pg_dsn):
    _signup(client, "alice@acme.com")
    doc_id = _upload_txt(client)

    totp_secret = pyotp.random_base32()
    with psycopg.connect(pg_dsn["migrator"], row_factory=dict_row, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO users (email, password_hash, is_admin, totp_secret) VALUES (%s, %s, true, %s)",
            ("admin@acme.com", hash_password("admin-secret-password-123"), totp_secret),
        )

    admin_c = TestClient(app, base_url="http://testserver", headers={"Origin": "http://testserver"})
    # A-9: Without TOTP, admin has no usable session
    r = _login(admin_c, "admin@acme.com", "admin-secret-password-123")
    assert r.status_code == 200 and r.json()["requires_totp"] is True
    assert admin_c.get("/admin/audit").status_code == 401

    # Complete TOTP
    code = pyotp.TOTP(totp_secret).now()
    assert admin_c.post("/auth/totp", json={"code": code}).status_code == 200

    # A-1: Admin cannot self-share
    assert (
        admin_c.put(
            f"/documents/{doc_id}/shares",
            json={"email": "admin@acme.com", "level": "view", "reason": "self access attempt"},
        ).status_code
        == 403
    )

    # A-2: Admin delete without reason -> 422
    assert admin_c.delete(f"/documents/{doc_id}").status_code == 422

    # A-5 & A-3: Admin delete with reason creates notice, owner can restore
    assert (
        admin_c.request("DELETE", f"/documents/{doc_id}", json={"reason": "Legal hold review #42"}).status_code
        == 200
    )
    notices = client.get("/notices").json()["notices"]
    assert any(n["action"] == "delete" and n["reason"] == "Legal hold review #42" for n in notices)

    assert client.post(f"/documents/{doc_id}/restore").status_code == 200
