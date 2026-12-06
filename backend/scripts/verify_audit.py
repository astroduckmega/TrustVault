#!/usr/bin/env python3
"""Verify TrustVault audit_log completeness, hash chain, HMAC signatures, and external checkpoint."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg
from psycopg.rows import dict_row

from app.audit import GENESIS_HASH, canonical_bytes, compute_hmac
from app.config import get_settings


def verify_log(conn: psycopg.Connection, hmac_key: str, checkpoint_path: Path | None = None) -> list[str]:
    errors: list[str] = []
    rows = conn.execute(
        """
        SELECT seq, at, actor_id, action, document_id, target_user_id, detail, prev_hash, hash
        FROM audit_log
        ORDER BY seq ASC
        """
    ).fetchall()

    expected_seq = 1
    expected_prev = GENESIS_HASH
    last_seq = 0
    last_hash_hex = GENESIS_HASH.hex()

    for r in rows:
        seq = r["seq"]
        if seq != expected_seq:
            errors.append(f"Sequence gap: expected seq={expected_seq}, got seq={seq}")
            expected_seq = seq

        prev_hash = bytes(r["prev_hash"])
        if prev_hash != expected_prev:
            errors.append(f"Broken chain at seq={seq}: prev_hash mismatch")

        msg = canonical_bytes(
            seq=seq,
            at=r["at"],
            actor_id=r["actor_id"],
            action=r["action"],
            document_id=r["document_id"],
            target_user_id=r["target_user_id"],
            detail=r["detail"] or {},
            prev_hash=prev_hash,
        )
        recomputed = compute_hmac(hmac_key, msg)
        actual_hash = bytes(r["hash"])
        if recomputed != actual_hash:
            errors.append(f"HMAC mismatch at seq={seq} (action={r['action']})")

        expected_seq += 1
        expected_prev = actual_hash
        last_seq = seq
        last_hash_hex = actual_hash.hex()

    if checkpoint_path and checkpoint_path.exists():
        cp = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        cp_seq = int(cp.get("seq", 0))
        cp_hash = cp.get("hash", "")
        if last_seq < cp_seq:
            errors.append(
                f"Truncation detected: checkpoint seq={cp_seq} is ahead of log seq={last_seq}"
            )
        elif cp_seq > 0:
            row_at_cp = conn.execute("SELECT hash FROM audit_log WHERE seq = %s", (cp_seq,)).fetchone()
            if not row_at_cp or bytes(row_at_cp["hash"]).hex() != cp_hash:
                errors.append(f"Checkpoint hash mismatch at seq={cp_seq}")

    if not errors:
        print(f"OK: verified {len(rows)} audit entries (latest seq={last_seq}, hash={last_hash_hex[:16]}...)")
    return errors


def main() -> int:
    settings = get_settings()
    cp_path = Path(settings.checkpoint_file)
    with psycopg.connect(settings.database_url, row_factory=dict_row) as conn:
        errors = verify_log(conn, settings.audit_hmac_key, cp_path)
    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
