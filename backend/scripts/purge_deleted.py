#!/usr/bin/env python3
"""Purge soft-deleted documents whose 30-day restore window has expired."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg
from psycopg.rows import dict_row

from app import audit, storage
from app.config import get_settings


def purge_expired(conn: psycopg.Connection) -> int:
    rows = conn.execute(
        """
        SELECT id, filename, storage_key
        FROM documents
        WHERE deleted_at IS NOT NULL AND purge_after <= now()
        FOR UPDATE
        """
    ).fetchall()

    count = 0
    for doc in rows:
        conn.execute("DELETE FROM grants WHERE document_id = %s", (doc["id"],))
        conn.execute("DELETE FROM view_sessions WHERE document_id = %s", (doc["id"],))
        conn.execute("DELETE FROM admin_share_approvals WHERE document_id = %s", (doc["id"],))
        conn.execute("DELETE FROM documents WHERE id = %s", (doc["id"],))
        audit.record(conn, None, "purge", document_id=doc["id"], detail={"filename": doc["filename"]})
        storage.delete_stored_file(doc["storage_key"], conn=conn)
        count += 1
    return count


def main() -> int:
    settings = get_settings()
    with psycopg.connect(settings.database_url, row_factory=dict_row) as conn:
        count = purge_expired(conn)
        conn.commit()
    print(f"Purged {count} expired document(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
