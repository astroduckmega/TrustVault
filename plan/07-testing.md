# 07. Testing

Tests run against a real PostgreSQL instance using the `tv_app` role.

## Permission matrix

Run every document endpoint as each of: anonymous, owner, viewer, downloader, revoked user, stranger, admin.

For each case assert:
- the status code
- that refused responses contain no document data
- the exact audit entries written

A test also lists all routes and fails if a new document route has no matrix entry.

## Attack tests

| ID | Attack | Expected |
|---|---|---|
| G1-1 | Stranger requests another document's ID | 404 |
| G1-2 | Anonymous calls the API directly | 401 |
| G1-3 | User sends a forged `owner_id` | Ignored |
| G1-4 | User uses someone else's view ID | 404 |
| G2-1 | Revoked user replays the download URL | 404 |
| G2-2 | Revoked user loads the next page of an open view | 404 |
| G2-3 | Revoke during a large download | Transfer stops |
| G2-4 | Revoke and download sent at the same moment | No access granted after revoke commits |
| G3-1 | Viewer calls download directly | 403 |
| G3-2 | Recipient tries to share | 403 |
| G4-1 | Stranger revokes or deletes by ID | 404 |
| G5-1 | App role tries to update or delete a log row | Database error |
| G5-2 | Audit insert is forced to fail during share | No grant created |
| G5-3 | Many actions run in parallel | Continuous `seq`, valid chain |
| G5-4 | Superuser edits a row | Verifier reports it |
| G5-5 | Superuser removes the newest rows | Checkpoint comparison reports it |

## Admin safeguard tests

| ID | Check | Expected |
|---|---|---|
| A-1 | Admin shares a document with themselves | 403, `access_denied` logged |
| A-2 | Admin share, revoke or delete without a reason | 422, nothing changes |
| A-3 | Admin shares or revokes | Owner gets a notice with who, what and why |
| A-4 | Owner acts on their own document | No reason needed, no notice |
| A-5 | Admin deletes, then owner restores | Document works again, `delete` and `restore` logged |
| A-6 | Restore after 30 days | Refused, file purged |
| A-7 | Admin reads an audit trail | `audit_read` appears in the owner's view |
| A-8 | Admin exceeds 20 actions in an hour | 429 and `admin_rate_limited` logged |
| A-9 | Admin logs in without a TOTP code | No admin session |
| A-10 | Notice creation fails during an admin action | The action does not happen |
| A-11 | Non-admin sends a reason field | Ignored, no admin powers |

## Other security tests

- Cross-site request with a foreign `Origin` is refused
- Session is unusable after logout or expiry
- Repeated bad logins return 429
- Oversized, disguised and HTML uploads are refused
- Filenames containing `../` cause no path access
- Script text in a filename is displayed as plain text

## Example

```python
def test_revoke_blocks_old_link(owner, bob, doc):
    owner.share(doc, bob, "download")
    url = f"/documents/{doc}/download"
    assert bob.get(url).status_code == 200

    owner.revoke(doc, bob)

    assert bob.get(url).status_code == 404
```
