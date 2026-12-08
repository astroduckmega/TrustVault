# 01. Discovery

## Problem

People upload confidential documents and share them with specific colleagues. Some may only view, some may download. Access can be revoked at any time.

## In scope

- Sign up, log in, log out
- Upload (private by default)
- Share at `view` or `download` level
- Revoke
- Delete and restore (within 30-day window)
- View and download
- Audit log for document owners
- "My documents" and "Shared with me" pages

## Out of scope for version 1

Public links, group sharing, re-sharing by recipients, in-browser editing, file versions, password reset by email, system-wide admin role.

## Questions and defaults

| Question | Decision |
|---|---|
| Who can share, revoke, delete, restore, and read a document's audit log? | Only the document owner. |
| What does "view" mean? | Rendered pages only. The original file is never sent. |
| Which file types? | PDF, PNG, JPEG, plain text |
| Maximum file size? | 20 MB |
| Are refused attempts logged? | Yes, as `access_denied` |
| How long are audit entries kept? | Indefinitely |

## Limits to state up front

- A view-only user can still take screenshots or photograph the screen.
- Revoke cannot recall a file already downloaded, or pages already shown on screen.
- A database superuser can alter data. The audit design makes that detectable, not impossible.

## Definition of done

Every test in [07-testing.md](07-testing.md) passes and the demo in [08-delivery.md](08-delivery.md) runs on the deployed system.
