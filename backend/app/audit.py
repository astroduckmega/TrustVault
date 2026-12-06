import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import psycopg

from app.config import get_settings
from app.db import get_tx

AUDIT_LOCK_ID = 84729103
GENESIS_HASH = b"\x00" * 32


def _fmt_uuid(val: UUID | str | None) -> str:
    return str(val) if val is not None else ""


def _fmt_ts(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat(timespec="microseconds")


def canonical_bytes(
    seq: int,
    at: datetime,
    actor_id: UUID | str | None,
    action: str,
    document_id: UUID | str | None,
    target_user_id: UUID | str | None,
    detail: dict[str, Any],
    prev_hash: bytes,
) -> bytes:
    """Serialize audit entry fields in a fixed canonical format for HMAC signing."""
    payload = {
        "seq": seq,
        "at": _fmt_ts(at),
        "actor_id": _fmt_uuid(actor_id),
        "action": action,
        "document_id": _fmt_uuid(document_id),
        "target_user_id": _fmt_uuid(target_user_id),
        "detail": detail,
        "prev_hash": prev_hash.hex(),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def compute_hmac(key: str, data: bytes) -> bytes:
    return hmac.new(key.encode("utf-8"), data, hashlib.sha256).digest()


def record(
    conn: psycopg.Connection,
    actor_id: UUID | str | None,
    action: str,
    document_id: UUID | str | None = None,
    target_user_id: UUID | str | None = None,
    detail: dict[str, Any] | None = None,
) -> int:
    """Append a single tamper-evident audit entry inside the caller's transaction."""
    settings = get_settings()
    detail_obj = detail or {}

    conn.execute("SELECT pg_advisory_xact_lock(%s)", (AUDIT_LOCK_ID,))
    last = conn.execute("SELECT seq, hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
    seq = (last["seq"] + 1) if last else 1
    prev_hash = bytes(last["hash"]) if last else GENESIS_HASH

    at_row = conn.execute("SELECT now() AT TIME ZONE 'UTC' AS ts").fetchone()
    at: datetime = at_row["ts"].replace(tzinfo=timezone.utc)

    msg = canonical_bytes(seq, at, actor_id, action, document_id, target_user_id, detail_obj, prev_hash)
    entry_hash = compute_hmac(settings.audit_hmac_key, msg)

    conn.execute(
        """
        INSERT INTO audit_log (seq, at, actor_id, action, document_id, target_user_id, detail, prev_hash, hash)
        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
        """,
        (
            seq,
            at,
            str(actor_id) if actor_id else None,
            action,
            str(document_id) if document_id else None,
            str(target_user_id) if target_user_id else None,
            json.dumps(detail_obj, sort_keys=True),
            prev_hash,
            entry_hash,
        ),
    )
    return seq


def record_isolated(
    actor_id: UUID | str | None,
    action: str,
    document_id: UUID | str | None = None,
    target_user_id: UUID | str | None = None,
    detail: dict[str, Any] | None = None,
) -> int:
    """Write an audit entry in its own transaction (used for refused requests)."""
    with get_tx() as conn:
        return record(conn, actor_id, action, document_id, target_user_id, detail)
