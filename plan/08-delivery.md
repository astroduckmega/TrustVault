# 08. Delivery

## Build phases

Each phase ends only when its tests pass.

| Phase | Work | Exit check |
|---|---|---|
| 0 | Confirm scope in 01, set up repo, database roles | App starts with `tv_app` |
| 1 | Audit writer, trigger, verifier | G5-1, G5-3, G5-4 |
| 2 | Sign up, login, sessions | Session and rate-limit tests |
| 3 | Upload and owner-only access | G1-1 to G1-3 |
| 4 | Share, revoke, delete, restore, access check | G4-1, G3-2, G5-2 |
| 5 | Viewer and download | G1-4, G2, G3-1 |
| 6 | Frontend pages | Manual walkthrough |
| 7 | Hardening, checkpoints, deployment | Full test suite, G5-5 |

The audit writer comes first so that no feature is ever built without logging.

## Deployment checklist

- [x] HTTPS only (Vercel + Render)
- [x] Secrets in environment, not in the repo
- [x] App connects as `tv_app`
- [x] File storage is not publicly served
- [ ] Database and files are backed up
- [ ] Audit checkpoints scheduled to separate storage
- [x] Debug mode off
- [ ] Purge script scheduled

## Demo script

1. Alice uploads a file. Bob tries its URL and is refused.
2. Alice shares it with view access. Bob reads it (watermarked) but cannot download.
3. Alice upgrades Bob to download. He downloads it.
4. Alice revokes. Bob replays the same link / next page and is refused immediately.
5. Alice opens the audit trail and sees each step.
6. On a copy of the database, edit a log row as superuser. The verifier catches it.

## Handover

- Setup and run instructions (`README.md`)
- How to run the audit verifier and read its output (`scripts/verify_audit.py`)
- Backup and restore steps
- Known limits from [01-discovery.md](01-discovery.md)
