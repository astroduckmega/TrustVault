import os

import psycopg
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from app.main import app
from scripts.checkpoint_audit import save_checkpoint
from scripts.verify_audit import verify_log


def _signup(client: TestClient, email: str, password: str = "correct-horse-battery-123") -> str:
    r = client.post("/auth/signup", json={"email": email, "password": password})
    assert r.status_code == 201
    return r.json()["user"]["id"]


def _upload_txt(client: TestClient, name: str = "secret.txt", content: bytes = b"Top secret content") -> str:
    r = client.post("/documents", files={"file": (name, content, "text/plain")})
    assert r.status_code == 201
    return r.json()["id"]


def test_g1_g2_g3_g4_access_and_immediate_revoke(client):
    _signup(client, "alice@acme.com")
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
    # G4-1: Recipient cannot revoke or delete (403)
    assert bob_client.delete(f"/documents/{doc_id}").status_code == 403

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
