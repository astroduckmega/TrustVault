#!/usr/bin/env python3
"""Save the latest audit_log seq and hash to external checkpoint storage."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg
from psycopg.rows import dict_row

from app.audit import GENESIS_HASH
from app.config import get_settings


def save_checkpoint(conn: psycopg.Connection, checkpoint_path: Path) -> dict:
    last = conn.execute("SELECT seq, hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
    payload = {
        "seq": int(last["seq"]) if last else 0,
        "hash": bytes(last["hash"]).hex() if last else GENESIS_HASH.hex(),
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    checkpoint_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> int:
    settings = get_settings()
    with psycopg.connect(settings.database_url, row_factory=dict_row) as conn:
        cp = save_checkpoint(conn, Path(settings.checkpoint_file))
    print(f"Checkpoint saved: seq={cp['seq']} hash={cp['hash'][:16]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
