# 09. Admin Safeguards

The spec requires that an admin can share, revoke, delete and read audit logs for any document. These safeguards keep those powers and make misuse harder, visible and reversible.

## Who the admin is

A trusted, named person who oversees the system, such as an IT or security officer. Admin is a system-wide flag set only by `scripts/create_admin.py`. It is never available at sign-up. Owner is per document.

## Safeguards

| # | Safeguard | Rule |
|---|---|---|
| 1 | No self-sharing | An admin cannot grant themselves access. The server refuses it and logs `access_denied`. |
| 2 | Reason required | Admin share, revoke, delete and restore need a reason of at least 10 characters. It is stored in the audit entry's `detail`. |
| 3 | Owner notice | Each admin action on a document creates a notice for its owner: who, what, why, when. Shown on "My documents". |
| 4 | Reversible | Delete is soft with a 30-day restore window. Revoke is undone by sharing again. Share is undone by revoke. |
| 5 | Admin reads logged | Reading an audit trail writes `audit_read`. The owner can see these entries. |
| 6 | Rate limit | At most 20 admin share, revoke and delete actions per hour per admin. Over the cap, further actions are refused and `admin_rate_limited` is logged. |
| 7 | Account hardening | Named accounts only. Two-factor (TOTP) required to log in as admin. Admin sessions expire after 1 hour. |
| 8 | Strict mode (optional) | A setting, off by default, that needs a second admin to approve any admin share. |

Strict mode is off by default because G4 says an admin can share alone.

## Rules in code

- The acting admin is always taken from the session.
- Reason checks run before the action, and the action, audit entry and notice commit in one transaction.
- An owner acting on their own document needs no reason and creates no notice.
- Restoring is allowed to the owner or any admin, until `purge_after`.
- Purging after 30 days is a separate script that writes a `purge` entry. File bytes are removed only then.

## Limits to state to the client

- An admin can still share a file with someone else. The owner is notified and can revoke, but anything already viewed or downloaded cannot be recalled.
- Two admins working together can get around self-sharing. Strict mode reduces this.
- Anyone who controls the database and the audit key sits outside these rules. They should not also be an admin.
- Admin 2FA and strict mode go beyond what the spec lists. Confirm with the client.

## Open question

The spec says admins read the audit log "for their documents". This plan assumes an admin can read the log for all documents. Confirm.
