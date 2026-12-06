# 04. API and Pages

## Endpoints

| Method and path | Who | Audit action |
|---|---|---|
| `POST /auth/signup` | Anyone | `signup` |
| `POST /auth/login` | Anyone | `login` or `login_failed` |
| `POST /auth/logout` | Logged in | `logout` |
| `POST /documents` | Logged in | `upload` |
| `GET /documents/mine` | Logged in | none (list only) |
| `GET /documents/shared` | Logged in | none (list only) |
| `POST /documents/{id}/views` | Owner, view, download | `view` |
| `GET /views/{view_id}/pages/{n}` | The same user, access rechecked | none (part of that view) |
| `GET /documents/{id}/download` | Owner, download | `download` |
| `PUT /documents/{id}/shares` | Owner, admin (reason if admin) | `share` |
| `DELETE /documents/{id}/shares/{user_id}` | Owner, admin (reason if admin) | `revoke` |
| `DELETE /documents/{id}` | Owner, admin (reason if admin) | `delete` |
| `POST /documents/{id}/restore` | Owner, admin (reason if admin), within 30 days | `restore` |
| `GET /documents/{id}/audit` | Owner, admin | `audit_read` when an admin reads |
| `GET /admin/audit` | Admin | `audit_read` |
| `GET /notices` | Logged in | none (list only) |
| `POST /auth/totp` | Admin login step | `login` or `login_failed` |

There are no endpoints that update or delete audit entries.

## Responses

| Code | Meaning |
|---|---|
| 401 | Not logged in |
| 404 | Document does not exist, or you have no access to it |
| 403 | You have some access, but not enough for this action |
| 422 | Invalid input |
| 422 | Also returned when an admin action has no reason |
| 429 | Too many attempts, or the admin hourly cap is reached |

Using 404 for strangers avoids confirming that a document exists.

## File response headers

```
Cache-Control: no-store
X-Content-Type-Options: nosniff
Content-Disposition: attachment        (downloads)
```

## Pages

| Page | Shows |
|---|---|
| Sign up / Log in | Account forms |
| My documents | Owned files, upload, share, revoke, delete |
| Shared with me | Files and your permission level |
| Viewer | Watermarked page images |
| Audit | Entries for one document, or all for an admin |

The UI hides actions a user cannot perform. That is for convenience only. The server enforces every rule.
