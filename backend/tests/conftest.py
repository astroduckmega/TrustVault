import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

MIGRATION_SQL = (Path(__file__).resolve().parent.parent / "migrations" / "001_init.sql").read_text(
    encoding="utf-8"
)


def _pg_available(dsn: str) -> bool:
    try:
        with psycopg.connect(dsn, connect_timeout=2):
            return True
    except Exception:
        return False


from urllib.parse import urlparse, urlunparse


def _with_db_name(dsn: str, db_name: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{db_name}"))


@pytest.fixture(scope="session")
def pg_dsn():
    base_migrator = os.environ.get(
        "MIGRATOR_DATABASE_URL",
        "postgresql://tv_migrator:tv_migrator_dev_pw@localhost:5432/trustvault",
    )
    base_app = os.environ.get(
        "DATABASE_URL",
        "postgresql://tv_app:tv_app_dev_pw@localhost:5432/trustvault",
    )
    if not _pg_available(base_migrator):
        pytest.skip("PostgreSQL is not running; start db service to run integration security tests")

    test_db = "trustvault_test"
    with psycopg.connect(base_migrator, autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (test_db,)).fetchone()
        if not exists:
            conn.execute(f"CREATE DATABASE {test_db}")

    migrator_dsn = _with_db_name(base_migrator, test_db)
    app_dsn = _with_db_name(base_app, test_db)
    with psycopg.connect(migrator_dsn, autocommit=True) as conn:
        conn.execute(MIGRATION_SQL)
    return {"migrator": migrator_dsn, "app": app_dsn}


@pytest.fixture()
def client(pg_dsn, tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", pg_dsn["app"])
    monkeypatch.setenv("MIGRATOR_DATABASE_URL", pg_dsn["migrator"])
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "files"))
    monkeypatch.setenv("CHECKPOINT_FILE", str(tmp_path / "checkpoint.json"))
    monkeypatch.setenv("APP_ORIGIN", "http://testserver")
    monkeypatch.setenv("REQUIRE_ADMIN_TOTP", "true")

    from app.config import get_settings
    from app.db import close_pool

    get_settings.cache_clear()
    close_pool()

    with psycopg.connect(pg_dsn["migrator"], row_factory=dict_row, autocommit=True) as conn:
        conn.execute("ALTER TABLE audit_log DISABLE TRIGGER audit_no_change")
        conn.execute("TRUNCATE notices, view_sessions, grants, admin_share_approvals, documents, sessions, users, audit_log CASCADE")
        conn.execute("ALTER TABLE audit_log ENABLE TRIGGER audit_no_change")

    from app.main import app

    with TestClient(app, base_url="http://testserver", headers={"Origin": "http://testserver"}) as tc:
        yield tc
    close_pool()
