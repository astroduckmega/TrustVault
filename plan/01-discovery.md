# 01. Discovery

## Problem

People upload confidential documents and share them with specific colleagues. Some may only view, some may download. Access can be revoked at any time.

## In scope

- Sign up, log in, log out
- Upload (private by default)
- Share at `view` or `download` level
- Revoke
- Delete
- View and download
- Audit log for owners and admins
- "My documents" and "Shared with me" pages

## Out of scope for version 1

Public links, group sharing, re-sharing by recipients, in-browser editing, file versions, password reset by email.

## Questions for the client

| Question | Default until answered |
|---|---|
| Can an admin read file contents? | No. Admins can share, revoke, delete and read audit logs, under the safeguards in [09-admin-safeguards.md](09-admin-safeguards.md). |
| Can an admin read the log for all documents, or only some? | All documents |
| Is admin 2FA and optional two-admin approval wanted? | 2FA yes, approval off by default |
| What does "view" mean? | Rendered pages only. The original file is never sent. |
| Which file types? | PDF, PNG, JPEG, plain text |
| Maximum file size? | 20 MB |
| Are refused attempts logged? | Yes, as `access_denied` |
| How is the first admin created? | A command-line script, never through sign-up |
| How long are audit entries kept? | Indefinitely |

## Limits to state up front

- A view-only user can still take screenshots or photograph the screen.
- Revoke cannot recall a file already downloaded, or pages already shown on screen.
- A database superuser can alter data. The audit design makes that detectable, not impossible.
- An admin could try to share a file with themselves. The plan blocks this, but an admin can still share with someone else. The owner is notified and can revoke, but copies already taken cannot be recalled. See [09-admin-safeguards.md](09-admin-safeguards.md).

## Definition of done

Every test in [07-testing.md](07-testing.md) passes and the demo in [08-delivery.md](08-delivery.md) runs on the deployed system.
