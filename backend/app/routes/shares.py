from typing import Any, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app import audit, auth, authz
from app.db import get_db_tx

router = APIRouter(tags=["shares"])


class ShareRequest(BaseModel):
    email: str
    level: Literal["view", "download"]


@router.put("/documents/{doc_id}/shares")
def share_document(
    doc_id: UUID,
    body: ShareRequest,
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    target_email = body.email.strip().lower()
    target = conn.execute("SELECT id, email FROM users WHERE email = %s", (target_email,)).fetchone()
    if not target:
        raise HTTPException(status_code=404, detail="Target user not found")

    doc = authz.authorize(conn, user, doc_id, "share")

    if target["id"] == doc["owner_id"]:
        raise HTTPException(status_code=422, detail="Cannot share a document with its owner")

    existing = conn.execute(
        "SELECT level FROM grants WHERE document_id = %s AND user_id = %s",
        (doc["id"], target["id"]),
    ).fetchone()

    if existing and existing["level"] == body.level:
        return {"status": "unchanged", "user_id": str(target["id"]), "level": body.level}

    conn.execute(
        """
        INSERT INTO grants (document_id, user_id, level)
        VALUES (%s, %s, %s)
        ON CONFLICT (document_id, user_id)
        DO UPDATE SET level = EXCLUDED.level
        """,
        (doc["id"], target["id"], body.level),
    )

    detail: dict[str, Any] = {
        "target_email": target["email"],
        "new_level": body.level,
    }
    if existing:
        detail["old_level"] = existing["level"]

    audit.record(
        conn,
        user["id"],
        "share",
        document_id=doc["id"],
        target_user_id=target["id"],
        detail=detail,
    )

    return {
        "status": "shared",
        "user_id": str(target["id"]),
        "email": target["email"],
        "level": body.level,
    }


@router.delete("/documents/{doc_id}/shares/{target_user_id}")
def revoke_share(
    doc_id: UUID,
    target_user_id: UUID,
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    doc = authz.authorize(conn, user, doc_id, "revoke")

    deleted = conn.execute(
        "DELETE FROM grants WHERE document_id = %s AND user_id = %s RETURNING user_id",
        (doc["id"], str(target_user_id)),
    ).fetchone()

    conn.execute(
        "DELETE FROM view_sessions WHERE document_id = %s AND user_id = %s",
        (doc["id"], str(target_user_id)),
    )

    if not deleted:
        return {"status": "not_shared"}

    target_row = conn.execute("SELECT email FROM users WHERE id = %s", (str(target_user_id),)).fetchone()
    detail: dict[str, Any] = {
        "target_email": target_row["email"] if target_row else str(target_user_id),
    }

    audit.record(
        conn,
        user["id"],
        "revoke",
        document_id=doc["id"],
        target_user_id=target_user_id,
        detail=detail,
    )

    return {"status": "revoked", "user_id": str(target_user_id)}
