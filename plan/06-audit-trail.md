# 06. Audit Trail (G5)

## Requirements

Exactly one entry per action. No gaps. No edits or deletion through the app. Tampering outside the app must be detectable.

## Writing entries

- Only `audit.py` writes to the log.
- The action and its entry commit in the same transaction. If the entry fails, the action fails.
- A transaction lock serialises writers, so `seq` has no gaps and the chain cannot fork.

```python
def record(tx, actor, action, doc=None, target=None, detail=None):
    tx.execute("SELECT pg_advisory_xact_lock(%s)", [AUDIT_LOCK])
    last = tx.last_audit_entry()          # genesis values if empty
    entry = {
        "seq": last.seq + 1,
        "at": tx.now(),
        "actor_id": actor,
        "action": action,
        "document_id": doc,
        "target_user_id": target,
        "detail": detail or {},
        "prev_hash": last.hash,
    }
    entry["hash"] = hmac_sha256(AUDIT_KEY, canonical_bytes(entry))
    tx.insert_audit(entry)
```

`canonical_bytes` must serialise fields in a fixed order and format, so verification gives the same result every time.

## What counts as one action

| Case | Entry |
|---|---|
| Opening a document | One `view`, however many pages are loaded |
| Download | One `download`, committed before the first byte. It records that the download was authorised and started. |
| Repeating a share with no change | No state change, no entry |
| Changing a level | One `share` with old and new level |
| Refused request | One `access_denied`, written in its own transaction |
| Admin reads an audit trail | One `audit_read`, visible to the document's owner |
| Restore | One `restore` |
| Admin over the hourly cap | One `admin_rate_limited` |
| Purge after 30 days | One `purge`, written by the purge script |
| Admin action | The reason is stored in `detail`, and an owner notice is created in the same transaction |

## Tamper evidence

1. The app role cannot `UPDATE`, `DELETE` or `TRUNCATE` the log.
2. A trigger blocks the same operations.
3. Each entry carries an HMAC covering its fields and the previous hash.
4. The HMAC key lives outside the database.
5. The latest `seq` and hash are copied regularly to separate storage, which reveals removal of recent entries.

## Verification

`scripts/verify_audit.py` walks the log in order and reports:

- a missing sequence number
- a `prev_hash` that does not match the previous entry
- a recomputed HMAC that differs
- a mismatch with the saved external checkpoint

## Who can read it

- Owners see entries for their own documents, including deleted ones.
- Admins see everything, including account events. Their reads are logged.

## Limit

Someone who controls both the database and the HMAC key could rewrite history. The external checkpoints are the defence, so they should be stored where the app server cannot overwrite them.
