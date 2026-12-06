# TrustVault

A secure document-sharing system where the wrong person cannot reach a file, access is provable, and revocation takes effect immediately.

## Architecture

- **API**: FastAPI (`backend/app/`) connecting as the least-privilege PostgreSQL role `tv_app`.
- **Database**: PostgreSQL (`backend/migrations/001_init.sql`) with `tv_migrator` owning tables, `tv_app` restricted to `SELECT` and `INSERT` on `audit_log`, and an append-only trigger.
- **Frontend**: React + Vite (`frontend/`) with a deep-navy & teal UI matching the TrustVault UI/UX deck.
- **Rendering**: Watermarked PNG page rendering via PyMuPDF and Pillow (`backend/app/render.py`).

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` and set strong random secrets for `AUDIT_HMAC_KEY`, `POSTGRES_PASSWORD`, and `TV_APP_PASSWORD`.
2. Start the stack:
   ```sh
   docker compose up --build -d
   ```
3. Open `http://localhost:8080` in your browser.

## Creating the First Admin

Admins are never created through sign-up. Run:

```sh
docker compose exec api python scripts/create_admin.py --email admin@example.com
```

Scan or enter the printed TOTP secret into an authenticator app.

## Verifying the Audit Log

```sh
docker compose exec api python scripts/verify_audit.py
```

Save an external checkpoint with:

```sh
docker compose exec api python scripts/checkpoint_audit.py
```

## Running Tests

Unit tests:
```sh
cd backend
pytest tests/test_unit_core.py
```

Full security & PostgreSQL integration tests (requires a running PostgreSQL instance with `001_init.sql` applied):
```sh
cd backend
pytest
```

## Known Limits

- A view-only user can still take screenshots or photograph the screen.
- Revoke cannot recall a file already downloaded, or pages already shown on screen.
- A database superuser who also controls `AUDIT_HMAC_KEY` could rewrite history; external checkpoints in separate storage detect truncation.
- An admin can share a file with someone else (not themselves); the owner receives a notice and can revoke, but copies already taken cannot be recalled.
