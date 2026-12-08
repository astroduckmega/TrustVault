# 02. Architecture

## Stack

| Layer | Choice | Reason |
|---|---|---|
| API | FastAPI (Python) | Dependency injection makes one shared access check easy |
| Database | PostgreSQL (Neon / Docker) | Transactions, row locks, role permissions, triggers |
| Frontend | React with Vite (Vercel) | Simple pages, same origin as the API via proxy |
| Passwords | Argon2id | Current standard for password hashing |
| Rendering | PyMuPDF and Pillow | Turn pages into watermarked images |
| File storage | Private local cache + PostgreSQL `document_blobs` | Never publicly addressable; survives ephemeral restarts |
| Deployment | Vercel + Render + Neon (or Docker Compose) | Reproducible |

## Request flow

```
Browser
   |  HTTPS, session cookie
   v
Reverse proxy (Vercel / Nginx)
   v
FastAPI
   |-- 1. authenticate (session lookup)
   |-- 2. authorize (owner or grant)
   |-- 3. act and write audit entry (one transaction)
   |-- 4. respond
   v
PostgreSQL          Private file storage
```

## Rules

- The browser never talks to storage directly.
- No pre-signed or public file URLs, because they can outlive a revoke.
- Permissions are read from the database on every request. No caching.
- Files are saved under random UUID keys. The original filename is only a database value.

## Project layout

```
TrustVault/
  backend/
    app/
      main.py
      config.py
      db.py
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
      verify_audit.py
      checkpoint_audit.py
      purge_deleted.py
    tests/
  frontend/
    src/
      components/
      App.tsx
  render.yaml
  docker-compose.yml
  .env.example
```
