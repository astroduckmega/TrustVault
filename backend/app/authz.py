from typing import Any
from uuid import UUID

import psycopg
from fastapi import HTTPException

from app import audit
from app.config import get_settings

RANK = {"view": 1, "download": 2}
MANAGE = {"share", "revoke", "delete", "restore", "audit"}
ADMIN_RATE_LIMITED_ACTIONS = ("share", "revoke", "delete", "restore")


def valid_reason(reason: str | None) -> bool:
    return bool(reason and len(reason.strip()) >= 10)


def get_admin_hourly_count(conn: psycopg.Connection, admin_id: UUID | str) -> int:
    row = conn.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM audit_log
        WHERE actor_id = %s
          AND action = ANY(%s)
          AND at >= now() - interval '1 hour'
        """,
        (str(admin_id), list(ADMIN_RATE_LIMITED_ACTIONS)),
    ).fetchone()
    return int(row["cnt"]) if row else 0


def authorize(
    conn: psycopg.Connection,
    user: dict[str, Any],
    doc_id: UUID | str,
    action: str,
    reason: str | None = None,
    target_id: UUID | str | None = None,
) -> dict[str, Any]:
    """Single authorization gate enforcing G1-G4 and admin safeguards."""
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

    if user["is_admin"] and action in MANAGE:
        if action == "share" and target_id is not None and str(target_id) == str(user["id"]):
            audit.record_isolated(
                user["id"],
                "access_denied",
                document_id=doc_id,
                target_user_id=target_id,
                detail={"action": action, "reason": "self_share_blocked"},
            )
            raise HTTPException(status_code=403, detail="Admins cannot share documents with themselves")

        if action != "audit" and not valid_reason(reason):
            raise HTTPException(
                status_code=422,
                detail="Admin actions require a reason of at least 10 characters",
            )

        if action != "audit":
            settings = get_settings()
            used = get_admin_hourly_count(conn, user["id"])
            if used >= settings.admin_hourly_action_limit:
                audit.record_isolated(
                    user["id"],
                    "admin_rate_limited",
                    document_id=doc_id,
                    detail={"action": action, "limit": settings.admin_hourly_action_limit},
                )
                raise HTTPException(status_code=429, detail="Admin hourly action limit reached")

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
