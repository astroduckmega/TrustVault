from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends

from app import auth, authz
from app.db import get_db_tx

router = APIRouter(tags=["audit"])


def _format_audit_row(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "seq": r["seq"],
        "at": r["at"].isoformat(),
        "actor_id": str(r["actor_id"]) if r["actor_id"] else None,
        "actor_email": r["actor_email"],
        "action": r["action"],
        "document_id": str(r["document_id"]) if r["document_id"] else None,
        "document_name": r["document_name"],
        "target_user_id": str(r["target_user_id"]) if r["target_user_id"] else None,
        "target_email": r["target_email"],
        "detail": r["detail"],
    }


@router.get("/documents/{doc_id}/audit")
def get_document_audit(
    doc_id: UUID,
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    doc = authz.authorize(conn, user, doc_id, "audit")

    rows = conn.execute(
        """
        SELECT a.seq, a.at, a.actor_id, au.email AS actor_email,
               a.action, a.document_id, d.filename AS document_name,
               a.target_user_id, tu.email AS target_email, a.detail
        FROM audit_log a
        LEFT JOIN users au ON au.id = a.actor_id
        LEFT JOIN documents d ON d.id = a.document_id
        LEFT JOIN users tu ON tu.id = a.target_user_id
        WHERE a.document_id = %s
        ORDER BY a.seq DESC
        LIMIT 200
        """,
        (doc["id"],),
    ).fetchall()

    return {"entries": [_format_audit_row(r) for r in rows]}


@router.get("/audit/mine")
def get_my_activity_audit(
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    """Return audit entries for documents owned by the current user."""
    rows = conn.execute(
        """
        SELECT a.seq, a.at, a.actor_id, au.email AS actor_email,
               a.action, a.document_id, d.filename AS document_name,
               a.target_user_id, tu.email AS target_user_id_email, a.detail
        FROM audit_log a
        JOIN documents d ON d.id = a.document_id
        LEFT JOIN users au ON au.id = a.actor_id
        LEFT JOIN users tu ON tu.id = a.target_user_id
        WHERE d.owner_id = %s
        ORDER BY a.seq DESC
        LIMIT 100
        """,
        (user["id"],),
    ).fetchall()
    # Map target_user_id_email back to target_email for _format_audit_row
    formatted = []
    for r in rows:
        r["target_email"] = r.pop("target_user_id_email")
        formatted.append(_format_audit_row(r))
    return {"entries": formatted}
