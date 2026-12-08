# 05. Authentication and Access Control

## Authentication

- Passwords hashed with Argon2id. Minimum length 12.
- Login creates a random 256-bit token. Only its hash is stored.
- Cookie flags: `HttpOnly`, `Secure` (in HTTPS production), `SameSite=Strict`.
- Sessions expire and are deleted on logout.
- State-changing requests also require a matching `Origin` header.
- Login is rate limited per account and per IP.
- Failed logins return one generic message.

## Permission table

| Action | Owner | Download | View | Stranger |
|---|---|---|---|---|
| View | Yes | Yes | Yes | No |
| Download | Yes | Yes | No | No |
| Share / revoke | Yes | No | No | No |
| Delete | Yes | No | No | No |
| Read audit | Yes | No | No | No |
| Restore | Yes | No | No | No |

## The single check

```python
RANK = {"view": 1, "download": 2}
MANAGE = {"share", "revoke", "delete", "restore", "audit"}

def authorize(conn, user, doc_id, action):
    doc = lock_document(conn, doc_id, for_update=action in MANAGE - {"audit"})
    if doc is None:
        raise NotFound()
    if doc.deleted_at and action not in {"audit", "restore"}:
        raise NotFound()
    if doc.owner_id == user.id:
        return doc
    grant = get_grant(conn, doc_id, user.id)      # fresh read every time
    if grant is None:
        raise NotFound()
    if action in RANK and RANK[grant.level] >= RANK[action]:
        return doc
    raise Forbidden()                              # unknown/manage actions end here
```

## How each guarantee holds

### G1: No unauthorised access
- Every document route calls `authorize`. Anything not explicitly allowed is refused.
- The user identity comes from the session, never from the request body.
- UUIDs make guessing harder, but the check is the real protection.

### G2: Immediate revoke
- Revoke deletes the grant and that user's view sessions in one transaction.
- Every page request and download runs `authorize` again.
- Access requests take a shared lock on the document row. Revoke takes an exclusive lock. The two cannot interleave.
- Downloads are sent in chunks, with the grant rechecked between chunks. A revoke stops the rest of the transfer. Bytes already sent cannot be recalled.
- Those mid-transfer checks use short, separate transactions, so a slow download never blocks a revoke.

### G3: Permission levels
- Viewers receive only rendered images, watermarked with their email and the time.
- The download endpoint requires `download` level.
- Recipients cannot share.

### G4: Owners only
- Share, revoke, delete, restore, and audit all pass through the same check.
- `owner_id` is set from the session at upload and cannot be changed through the API.

## Upload safety

- Allow-list of file types, verified from file content, not just the extension.
- Size limit enforced while reading.
- User filenames are never used as storage paths.
- Rendering runs with time and memory limits.
- HTML and SVG uploads are rejected.
