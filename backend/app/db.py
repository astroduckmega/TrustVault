from contextlib import contextmanager
from typing import Iterator
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import get_settings

_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        settings = get_settings()
        _pool = ConnectionPool(
            conninfo=settings.database_url,
            min_size=1,
            max_size=20,
            kwargs={"row_factory": dict_row, "autocommit": False},
        )
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def get_tx() -> Iterator[psycopg.Connection]:
    """Yield a transactional connection that commits on clean exit and rolls back on error."""
    with get_pool().connection() as conn:
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def get_db_tx() -> Iterator[psycopg.Connection]:
    """FastAPI dependency yielding a transactional database connection."""
    with get_tx() as conn:
        yield conn


def ensure_blob_table() -> None:
    """Create document_blobs via migrator role if not present yet (for ephemeral-disk hosts)."""
    settings = get_settings()
    try:
        with psycopg.connect(settings.migrator_database_url, autocommit=True, connect_timeout=5) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS document_blobs (
                  storage_key text PRIMARY KEY,
                  data        bytea NOT NULL,
                  created_at  timestamptz NOT NULL DEFAULT now()
                )
                """
            )
            conn.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON document_blobs TO tv_app")
    except Exception:
        pass
