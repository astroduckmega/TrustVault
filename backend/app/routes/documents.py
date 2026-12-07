from typing import Any
from urllib.parse import quote
from uuid import UUID

import psycopg
from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app import audit, auth, authz, render, storage
from app.db import get_db_tx, get_tx

router = APIRouter(tags=["documents"])


class ReasonBody(BaseModel):
    reason: str | None = None


@router.post("/documents", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    filename = storage.sanitize_filename(file.filename)
    storage_key, content_type, size_bytes, data = await storage.save_upload(file)
    try:
        page_count = render.count_pages(storage_key, content_type)
        storage.save_blob_to_db(conn, storage_key, data)
        doc = conn.execute(
            """
            INSERT INTO documents (owner_id, filename, content_type, size_bytes, page_count, storage_key)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, owner_id, filename, content_type, size_bytes, page_count, created_at
            """,
            (user["id"], filename, content_type, size_bytes, page_count, storage_key),
        ).fetchone()
        audit.record(
            conn,
            user["id"],
            "upload",
            document_id=doc["id"],
            detail={"filename": filename, "content_type": content_type, "size_bytes": size_bytes},
        )
    except Exception:
        storage.delete_stored_file(storage_key)
        raise

    return {
        "id": str(doc["id"]),
        "filename": doc["filename"],
        "content_type": doc["content_type"],
        "size_bytes": doc["size_bytes"],
        "page_count": doc["page_count"],
        "created_at": doc["created_at"].isoformat(),
    }


@router.get("/documents/mine")
def list_my_documents(
    include_deleted: bool = Query(default=False),
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    where_deleted = "" if include_deleted else "AND d.deleted_at IS NULL"
    docs = conn.execute(
        f"""
        SELECT d.id, d.filename, d.content_type, d.size_bytes, d.page_count,
               d.created_at, d.deleted_at, d.purge_after,
               (SELECT MAX(a.at) FROM audit_log a WHERE a.document_id = d.id) AS last_activity
        FROM documents d
        WHERE d.owner_id = %s {where_deleted}
        ORDER BY d.created_at DESC
        """,
        (user["id"],),
    ).fetchall()

    doc_ids = [d["id"] for d in docs]
    grants_by_doc: dict[str, list[dict[str, Any]]] = {str(did): [] for did in doc_ids}
    if doc_ids:
        grant_rows = conn.execute(
            """
            SELECT g.document_id, g.user_id, g.level, u.email
            FROM grants g
            JOIN users u ON u.id = g.user_id
            WHERE g.document_id = ANY(%s)
            ORDER BY g.created_at ASC
            """,
            (doc_ids,),
        ).fetchall()
        for gr in grant_rows:
            grants_by_doc[str(gr["document_id"])].append(
                {
                    "user_id": str(gr["user_id"]),
                    "email": gr["email"],
                    "level": gr["level"],
                }
            )

    revoked_row = conn.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM audit_log a
        JOIN documents d ON d.id = a.document_id
        WHERE d.owner_id = %s AND a.action = 'revoke'
        """,
        (user["id"],),
    ).fetchone()

    items = []
    active_shares = 0
    for d in docs:
        shares = grants_by_doc.get(str(d["id"]), [])
        if d["deleted_at"] is None:
            active_shares += len(shares)
        items.append(
            {
                "id": str(d["id"]),
                "filename": d["filename"],
                "content_type": d["content_type"],
                "size_bytes": d["size_bytes"],
                "page_count": d["page_count"],
                "created_at": d["created_at"].isoformat(),
                "deleted_at": d["deleted_at"].isoformat() if d["deleted_at"] else None,
                "purge_after": d["purge_after"].isoformat() if d["purge_after"] else None,
                "last_activity": (d["last_activity"] or d["created_at"]).isoformat(),
                "shares": shares,
            }
        )

    return {
        "documents": items,
        "stats": {
            "documents": sum(1 for d in docs if d["deleted_at"] is None),
            "active_shares": active_shares,
            "revoked_access": int(revoked_row["cnt"]) if revoked_row else 0,
        },
    }


@router.get("/documents/shared")
def list_shared_documents(
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT d.id, d.filename, d.content_type, d.size_bytes, d.page_count,
               d.created_at, g.level, u.email AS owner_email
        FROM grants g
        JOIN documents d ON d.id = g.document_id
        JOIN users u ON u.id = d.owner_id
        WHERE g.user_id = %s AND d.deleted_at IS NULL
        ORDER BY g.created_at DESC
        """,
        (user["id"],),
    ).fetchall()

    return {
        "documents": [
            {
                "id": str(r["id"]),
                "filename": r["filename"],
                "content_type": r["content_type"],
                "size_bytes": r["size_bytes"],
                "page_count": r["page_count"],
                "created_at": r["created_at"].isoformat(),
                "level": r["level"],
                "owner_email": r["owner_email"],
            }
            for r in rows
        ]
    }


@router.post("/documents/{doc_id}/views", status_code=201)
def create_view_session(
    doc_id: UUID,
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    doc = authz.authorize(conn, user, doc_id, "view")
    vs = conn.execute(
        """
        INSERT INTO view_sessions (document_id, user_id, expires_at)
        VALUES (%s, %s, now() + interval '2 hours')
        RETURNING id, expires_at
        """,
        (doc["id"], user["id"]),
    ).fetchone()

    audit.record(conn, user["id"], "view", document_id=doc["id"], detail={"view_id": str(vs["id"])})

    level = "owner"
    if doc["owner_id"] != user["id"]:
        g = conn.execute(
            "SELECT level FROM grants WHERE document_id = %s AND user_id = %s",
            (doc["id"], user["id"]),
        ).fetchone()
        level = g["level"] if g else "view"

    return {
        "view_id": str(vs["id"]),
        "document_id": str(doc["id"]),
        "filename": doc["filename"],
        "page_count": doc["page_count"],
        "level": level,
        "expires_at": vs["expires_at"].isoformat(),
    }


@router.get("/views/{view_id}/pages/{page_num}")
def get_view_page(
    view_id: UUID,
    page_num: int,
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> Response:
    vs = conn.execute(
        """
        SELECT document_id, user_id, expires_at
        FROM view_sessions
        WHERE id = %s AND user_id = %s AND expires_at > now()
        """,
        (str(view_id), str(user["id"])),
    ).fetchone()
    if not vs:
        raise HTTPException(status_code=404, detail="View session not found")

    # Re-authorize on every page load (G2)
    doc = authz.authorize(conn, user, vs["document_id"], "view")
    storage.ensure_local_file(conn, doc["storage_key"])
    png_bytes = render.render_page_png(doc["storage_key"], doc["content_type"], page_num, user["email"])

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/documents/{doc_id}/download")
def download_document(
    doc_id: UUID,
    user: dict[str, Any] = Depends(auth.get_current_user),
) -> StreamingResponse:
    # Authorize and commit the `download` audit entry BEFORE sending the first byte
    with get_tx() as conn:
        doc = authz.authorize(conn, user, doc_id, "download")
        storage.ensure_local_file(conn, doc["storage_key"])
        audit.record(conn, user["id"], "download", document_id=doc["id"])
        storage_key = doc["storage_key"]
        filename = doc["filename"]
        content_type = doc["content_type"]
        owner_id = doc["owner_id"]

    def _chunk_generator():
        for chunk in storage.iter_file_chunks(storage_key):
            # Re-verify grant in a short separate transaction between chunks (G2-3)
            if owner_id != user["id"]:
                with get_tx() as check_conn:
                    still_ok = check_conn.execute(
                        """
                        SELECT 1
                        FROM documents d
                        JOIN grants g ON g.document_id = d.id
                        WHERE d.id = %s AND d.deleted_at IS NULL
                          AND g.user_id = %s AND g.level = 'download'
                        """,
                        (str(doc_id), str(user["id"])),
                    ).fetchone()
                    if not still_ok:
                        break
            yield chunk

    encoded_name = quote(filename)
    return StreamingResponse(
        _chunk_generator(),
        media_type=content_type,
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}",
        },
    )


@router.delete("/documents/{doc_id}")
def delete_document(
    doc_id: UUID,
    reason: str | None = Query(default=None),
    body: ReasonBody | None = Body(default=None),
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    effective_reason = (body.reason if body else None) or reason
    doc = authz.authorize(conn, user, doc_id, "delete", reason=effective_reason)

    conn.execute(
        """
        UPDATE documents
        SET deleted_at = now(), purge_after = now() + interval '30 days'
        WHERE id = %s
        """,
        (doc["id"],),
    )
    conn.execute("DELETE FROM view_sessions WHERE document_id = %s", (doc["id"],))

    is_admin_act = user["is_admin"] and doc["owner_id"] != user["id"]
    detail = {"filename": doc["filename"]}
    if is_admin_act and effective_reason:
        detail["reason"] = effective_reason.strip()

    seq = audit.record(conn, user["id"], "delete", document_id=doc["id"], detail=detail)
    if is_admin_act:
        conn.execute(
            "INSERT INTO notices (user_id, audit_seq) VALUES (%s, %s)",
            (doc["owner_id"], seq),
        )

    return {"status": "deleted", "id": str(doc["id"])}


@router.post("/documents/{doc_id}/restore")
def restore_document(
    doc_id: UUID,
    reason: str | None = Query(default=None),
    body: ReasonBody | None = Body(default=None),
    user: dict[str, Any] = Depends(auth.get_current_user),
    conn: psycopg.Connection = Depends(get_db_tx),
) -> dict[str, Any]:
    effective_reason = (body.reason if body else None) or reason
    doc = authz.authorize(conn, user, doc_id, "restore", reason=effective_reason)

    if doc["deleted_at"] is None:
        return {"status": "active", "id": str(doc["id"])}

    expired = conn.execute(
        "SELECT 1 FROM documents WHERE id = %s AND purge_after <= now()",
        (doc["id"],),
    ).fetchone()
    if expired:
        raise HTTPException(status_code=410, detail="Restore window (30 days) has expired")

    conn.execute(
        "UPDATE documents SET deleted_at = NULL, purge_after = NULL WHERE id = %s",
        (doc["id"],),
    )

    is_admin_act = user["is_admin"] and doc["owner_id"] != user["id"]
    detail = {"filename": doc["filename"]}
    if is_admin_act and effective_reason:
        detail["reason"] = effective_reason.strip()

    seq = audit.record(conn, user["id"], "restore", document_id=doc["id"], detail=detail)
    if is_admin_act:
        conn.execute(
            "INSERT INTO notices (user_id, audit_seq) VALUES (%s, %s)",
            (doc["owner_id"], seq),
        )

    return {"status": "restored", "id": str(doc["id"])}
