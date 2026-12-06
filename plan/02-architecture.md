# 02. Architecture

## Stack

| Layer | Choice | Reason |
|---|---|---|
| API | FastAPI (Python) | Dependency injection makes one shared access check easy |
| Database | PostgreSQL | Transactions, row locks, role permissions, triggers |
| Frontend | React with Vite | Simple pages, same origin as the API |
| Passwords | Argon2id | Current standard for password hashing |
| Rendering | PyMuPDF and Pillow | Turn pages into watermarked images (check PyMuPDF's AGPL licence for client use) |
| File storage | Private directory or private bucket | Never publicly addressable |
| Deployment | Docker Compose with a TLS reverse proxy | Reproducible |

## Request flow

```
Browser
   |  HTTPS, session cookie
   v
Reverse proxy
   v
FastAPI
   |-- 1. authenticate (session lookup)
   |-- 2. authorize (owner, grant or admin)
   |-- 3. act and write audit entry (one transaction)
   |-- 4. respond
   v
PostgreSQL          Private file storage
```

## Rules

- The browser never talks to storage directly.
- No pre-signed or public file URLs, because they can outlive a revoke.
- Permissions are read from the database on every request. No caching.
- Files are saved under random names. The original filename is only a database value.

## Project layout

```
trustvault/
  backend/
    app/
      main.py
      auth.py          # passwords, sessions
      authz.py         # the single access check
      audit.py         # the only code that writes the log
      storage.py
      render.py
      routes/
        auth.py
        documents.py
        shares.py
        audit.py
    migrations/
    scripts/
      create_admin.py
      verify_audit.py
    tests/
  frontend/
    src/pages/
  docker-compose.yml
  .env.example
```
