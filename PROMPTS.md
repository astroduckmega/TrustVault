# Prompt & Debugging Log (`PROMPTS.md`)

A record of where the AI's initial output or assumptions were wrong during the TrustVault build, how the failures showed up, and what we changed to fix them.

---

## 1. Hardcoded `tv_app` Password Mismatch in Docker Init SQL

- **What the AI got wrong**:
  - [`backend/migrations/001_init.sql`](backend/migrations/001_init.sql) created the `tv_app` PostgreSQL role with a hardcoded default password (`'tv_app_dev_pw'`), while [`docker-compose.yml`](docker-compose.yml) configured `api` to connect using `${TV_APP_PASSWORD}` from `.env`.
- **How it failed**:
  - Running `docker compose exec api python scripts/verify_audit.py` failed with:
    `psycopg.OperationalError: ... FATAL: password authentication failed for user "tv_app"`.
  - A first attempt to fix it using nested single quotes in PowerShell (`sh -c 'psql ... '\''$TV_APP_PASSWORD'\'''`) also failed because PowerShell splits single quotes differently than bash.
- **What we did about it**:
  - Synced the running container's `tv_app` password cleanly via Python (`psycopg.sql.Literal`) reading `api`'s own parsed `DATABASE_URL`.
  - Added [`backend/migrations/002_sync_tv_app_password.sh`](backend/migrations/002_sync_tv_app_password.sh) with LF line endings so future fresh Docker database initializations automatically sync `tv_app` to `TV_APP_PASSWORD`.

---

## 2. Docker Test Suite Missing `tests/`, `PYTHONPATH`, and Isolated Test Database

- **What the AI got wrong**:
  - [`backend/Dockerfile`](backend/Dockerfile) originally omitted `tests/` and `pyproject.toml`, so `docker compose exec api pytest -v` collected `0 items`, and then hit `ModuleNotFoundError: No module named 'app'`.
  - [`backend/tests/conftest.py`](backend/tests/conftest.py) originally ran against the main `trustvault` database (risking wiping real user data) and truncated `audit_log` separately from `notices`, which caused PostgreSQL to raise `FeatureNotSupported: cannot truncate a table referenced in a foreign key constraint`.
- **How it failed**:
  - `docker compose exec api pytest -v` errored during collection and fixture setup.
- **What we did about it**:
  - Created [`backend/pyproject.toml`](backend/pyproject.toml) with `pythonpath = ["."]` and copied both `pyproject.toml` and `tests/` in `backend/Dockerfile`.
  - Updated `conftest.py` to automatically create and use an isolated `trustvault_test` database and truncate tables together with `CASCADE`.
  - Verified all tests pass inside Docker (`12 passed` before admin removal; `9 passed` unit tests + updated `test_security.py` after).

---

## 3. Wrong Default `APP_ORIGIN` in `.env.example`

- **What the AI got wrong**:
  - `.env.example` defaulted `APP_ORIGIN=http://localhost:5173` (Vite's dev port) while Docker served the app on `http://localhost:8080`.
- **How it failed**:
  - Sign-up and sign-in in the browser returned `403 Origin mismatch` because `Origin: http://localhost:8080` did not match `APP_ORIGIN`.
- **What we did about it**:
  - Updated `.env.example` to default to `http://localhost:8080`, fixed `.env` (which also had a duplicated `APP_ORIGIN=` prefix), and recreated the `api` container.

---

## 4. Ephemeral `/tmp` Storage on Render & Silent Viewer Errors (`500`)

- **What the AI got wrong**:
  - When deploying to Render's free tier (`render.yaml`), uploaded files were only written to `/tmp/trustvault_files`. Render's free tier wipes `/tmp` whenever the container sleeps or restarts.
  - Meanwhile, [`SecureViewer.tsx`](frontend/src/components/SecureViewer.tsx) only handled `401`/`403`/`404` errors (`setRevoked(true)`) and silently ignored `500` responses, leaving the viewer completely blank instead of showing an error.
- **How it failed**:
  - Opening an uploaded or shared document on `https://trust-vault-2yod.vercel.app` showed a blank viewer, and DevTools Network showed `GET /api/views/.../pages/1 -> 500 Internal Server Error`.
- **What we did about it**:
  - Added a `document_blobs` table in PostgreSQL (`001_init.sql` + `ensure_blob_table()` in [`backend/app/db.py`](backend/app/db.py) at startup) and updated [`backend/app/storage.py`](backend/app/storage.py) and [`backend/app/routes/documents.py`](backend/app/routes/documents.py) to persist file bytes in PostgreSQL and restore them to local cache if `/tmp` is wiped.
  - Updated `SecureViewer.tsx` to display `loadError` messages visibly instead of rendering an empty stage.

---

## 5. Over-Scoped Admin + TOTP Feature for Demo Requirements

- **What the AI got wrong**:
  - Following the initial plan, the AI built a system-wide admin role with mandatory TOTP 2FA (`pyotp`) and admin consoles/notices. For a recruiter-facing demo, requiring an external authenticator app added friction, and ultimately the admin role wasn't wanted in the product at all.
- **How it failed**:
  - Recruiters could not easily test the app without TOTP setup, and the admin model added unnecessary complexity across auth, authorization, UI, and tests.
- **What we did about it**:
  - First added `REQUIRE_ADMIN_TOTP` toggle, then cleanly removed the entire admin feature across backend (`auth.py`, `authz.py`, `routes/`, `001_init.sql`), frontend (`App.tsx`, `AuthPage.tsx`, `Modals.tsx`), tests, `README.md`, and `plan/`, leaving a focused owner-and-recipient security model.
