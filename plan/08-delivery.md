# 08. Delivery

## Build phases

Each phase ends only when its tests pass.

| Phase | Work | Exit check |
|---|---|---|
| 0 | Confirm questions in 01, set up repo, database roles, CI | App starts with `tv_app` |
| 1 | Audit writer, trigger, verifier | G5-1, G5-3, G5-4 |
| 2 | Sign up, login, sessions | Session and rate-limit tests |
| 3 | Upload and owner-only access | G1-1 to G1-3 |
| 4 | Share, revoke, delete, restore, access check | G4-1, G3-2, G5-2 |
| 4b | Admin safeguards: reasons, notices, rate limit, admin 2FA | A-1 to A-11 |
| 5 | Viewer and download | G1-4, G2, G3-1 |
| 6 | Frontend pages | Manual walkthrough |
| 7 | Hardening, checkpoints, deployment | Full test suite, G5-5 |

The audit writer comes first so that no feature is ever built without logging.

## Deployment checklist

- [ ] HTTPS only
- [ ] Secrets in environment or a secret manager, not in the repo
- [ ] App connects as `tv_app`
- [ ] File storage is not served by the web server
- [ ] Database and files are backed up
- [ ] Audit checkpoints scheduled to separate storage
- [ ] Debug mode off
- [ ] Admin accounts are named and use 2FA
- [ ] Purge script scheduled
- [ ] Server and audit key are managed by someone who is not an admin

## Demo script

1. Alice uploads a file. Bob tries its URL and is refused.
2. Alice shares it with view access. Bob reads it but cannot download.
3. Alice upgrades Bob to download. He downloads it.
4. Alice revokes. Bob replays the same link and is refused.
5. Alice opens the audit trail and sees each step.
6. On a copy of the database, edit a log row as superuser. The verifier catches it.
7. An admin tries to share a file with themselves and is refused. They revoke Bob without a reason and are refused. With a reason it works, and Alice sees the notice.

## Handover

- Setup and run instructions
- How to create an admin
- How to run the audit verifier and read its output
- Backup and restore steps
- Known limits from [01-discovery.md](01-discovery.md)
