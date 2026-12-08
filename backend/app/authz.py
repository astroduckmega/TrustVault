from typing import Any
from uuid import UUID

import psycopg
from fastapi import HTTPException

from app import audit

RANK = {"view": 1, "download": 2}
MANAGE = {"share", "revoke", "delete", "restore", "audit"}


def authorize(
    conn: psycopg.Connection,
    user: dict[str, Any],
    doc_id: UUID | str,
    action: str,
) -> dict[str, Any]:
    """Single authorization gate enforcing G1-G4 (owners and granted recipients only)."""
    for_update = action in (MANAGE - {"audit"})
    lock_clause = "FOR UPDATE" if for_update else "FOR SHARE"

    doc = conn.execute(
        f"SELECT * FROM documents WHERE id = %s {lock_clause}",
        (str(doc_id),),
    ).fetchone()

    if doc is None or (doc["deleted_at"] is not None and action not in {"audit", "restore"}):
        audit.record_isolated(user["id"], "access_denied", document_id=doc_id, detail={"action": action})
        raise HTTPException(status_code=404, detail="Document not found")

    if doc["owner_id"] == user["id"]:
        return doc

    grant = conn.execute(
        "SELECT * FROM grants WHERE document_id = %s AND user_id = %s",
        (str(doc_id), str(user["id"])),
    ).fetchone()

    if grant is None:
        audit.record_isolated(user["id"], "access_denied", document_id=doc_id, detail={"action": action})
        raise HTTPException(status_code=404, detail="Document not found")

    if action in RANK and RANK[grant["level"]] >= RANK[action]:
        return doc

    audit.record_isolated(
        user["id"],
        "access_denied",
        document_id=doc_id,
        detail={"action": action, "grant_level": grant["level"]},
    )
    raise HTTPException(status_code=403, detail="Insufficient permissions")
