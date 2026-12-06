from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query

from app import audit, auth, authz
from app.config import get_settings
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

    if user["is_admin"] and doc["owner_id"] != user["id"]:
        audit.record(conn, user["id"], "audit_read", document_id=doc["id"], detail={"scope": "document"})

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
    """Return audit entries for documents owned by the current user (for Dashboard & Audit view)."""
    rows = conn.execute(
        """
        SELECT a.seq, a.at, a.actor_id, au.email AS actor_email,
               a.action, a.document_id, d.filename AS document_name,
               a.target_user_id, tu.email AS target_email, a.detail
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
    return {"entries": [_format_audit_row(r) for r in rows]}


@router.get("/admin/audit")
def get_admin_audit(
    limit: int = Query(default=100, ge=1, le=500),
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    if not user["is_admin"]:
        raise HTTPException(status_code=403, detail="Admin access required")

    audit.record(conn, user["id"], "audit_read", detail={"scope": "all"})

    rows = conn.execute(
        """
        SELECT a.seq, a.at, a.actor_id, au.email AS actor_email,
               a.action, a.document_id, d.filename AS document_name,
               a.target_user_id, tu.email AS target_email, a.detail
        FROM audit_log a
        LEFT JOIN users au ON au.id = a.actor_id
        LEFT JOIN documents d ON d.id = a.document_id
        LEFT JOIN users tu ON tu.id = a.target_user_id
        ORDER BY a.seq DESC
        LIMIT %s
        """,
        (limit,),
    ).fetchall()

    return {"entries": [_format_audit_row(r) for r in rows]}


@router.get("/admin/summary")
def get_admin_summary(
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    if not user["is_admin"]:
        raise HTTPException(status_code=403, detail="Admin access required")

    settings = get_settings()
    actions_this_hour = authz.get_admin_hourly_count(conn, user["id"])

    deleted_docs = conn.execute(
        """
        SELECT d.id, d.filename, d.deleted_at, d.purge_after, u.email AS owner_email
        FROM documents d
        JOIN users u ON u.id = d.owner_id
        WHERE d.deleted_at IS NOT NULL
        ORDER BY d.deleted_at DESC
        LIMIT 100
        """
    ).fetchall()

    now = datetime.now(timezone.utc)
    deleted_items = []
    for d in deleted_docs:
        purge_after = d["purge_after"]
        days_left = max(0, (purge_after - now).days) if purge_after else 0
        deleted_items.append(
            {
                "id": str(d["id"]),
                "filename": d["filename"],
                "owner_email": d["owner_email"],
                "deleted_at": d["deleted_at"].isoformat(),
                "days_remaining": days_left,
            }
        )

    return {
        "actions_this_hour": actions_this_hour,
        "hourly_limit": settings.admin_hourly_action_limit,
        "deleted_documents": deleted_items,
    }


@router.get("/notices")
def get_notices(
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT n.id, n.audit_seq, n.seen_at, n.created_at,
               a.action, a.document_id, a.detail,
               au.email AS actor_email, d.filename AS document_name,
               tu.email AS target_email
        FROM notices n
        JOIN audit_log a ON a.seq = n.audit_seq
        LEFT JOIN users au ON au.id = a.actor_id
        LEFT JOIN users tu ON tu.id = a.target_user_id
        LEFT JOIN documents d ON d.id = a.document_id
        WHERE n.user_id = %s
        ORDER BY n.created_at DESC
        LIMIT 50
        """,
        (user["id"],),
    ).fetchall()

    return {
        "notices": [
            {
                "id": str(r["id"]),
                "audit_seq": r["audit_seq"],
                "seen_at": r["seen_at"].isoformat() if r["seen_at"] else None,
                "created_at": r["created_at"].isoformat(),
                "action": r["action"],
                "document_id": str(r["document_id"]) if r["document_id"] else None,
                "document_name": r["document_name"],
                "actor_email": r["actor_email"],
                "target_email": r["target_email"],
                "reason": (r["detail"] or {}).get("reason"),
            }
            for r in rows
        ]
    }


@router.post("/notices/{notice_id}/seen")
def mark_notice_seen(
    notice_id: UUID,
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, str]:
    conn.execute(
        "UPDATE notices SET seen_at = now() WHERE id = %s AND user_id = %s",
        (str(notice_id), str(user["id"])),
    )
    return {"status": "seen"}
