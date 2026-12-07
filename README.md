# TrustVault

A secure document-sharing system where the wrong person cannot reach a file, access is provable, and revocation takes effect immediately.

## Live Architecture

- **Frontend**: React + Vite (`frontend/`) deployed on **Vercel** (`frontend/vercel.json` proxies `/api/*` to the backend so `SameSite=Strict` cookies and `Origin` checks stay on one origin).
- **API**: FastAPI (`backend/app/`) deployed on **Render** (`render.yaml`), connecting to PostgreSQL as the least-privilege `tv_app` role.
- **Database & Blob Storage**: **Neon PostgreSQL** (`backend/migrations/001_init.sql`) with `tv_migrator` owning tables, `tv_app` restricted to `SELECT` and `INSERT` on `audit_log`, an append-only trigger (`audit_no_change`), and `document_blobs` persistence.
- **Rendering**: Watermarked PNG page rendering via PyMuPDF and Pillow (`backend/app/render.py`).

## Cloud Deployment (Vercel + Render + Neon)

1. **Database (Neon)**:
   - Run [backend/migrations/001_init.sql](backend/migrations/001_init.sql) once in Neon's SQL Editor (replacing `tv_app_dev_pw` with your chosen `tv_app` password).
   - Create the first admin account from a local terminal:
     ```powershell
     $env:MIGRATOR_DATABASE_URL="postgresql://<neon-owner-url>?sslmode=require"
     .\backend\.venv\Scripts\python.exe backend\scripts\create_admin.py --email admin@example.com
     ```

2. **Backend (Render)**:
   - Deploy via [render.yaml](render.yaml) (Python Web Service, root directory `backend`).
   - Set `DATABASE_URL` (using `tv_app`), `MIGRATOR_DATABASE_URL`, `AUDIT_HMAC_KEY`, and `APP_ORIGIN` (`https://<your-app>.vercel.app`).

3. **Frontend (Vercel)**:
   - Set **Root Directory** to `frontend` and deploy.
   - Ensure `destination` in [frontend/vercel.json](frontend/vercel.json) points to your Render service URL.

## Local Development

### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

## Verifying the Audit Log

```powershell
$env:DATABASE_URL="postgresql://tv_app:<password>@<neon-host>/neondb?sslmode=require"
.\backend\.venv\Scripts\python.exe backend\scripts\verify_audit.py
```

Save an external checkpoint with:
```powershell
.\backend\.venv\Scripts\python.exe backend\scripts\checkpoint_audit.py
```

## Running Tests

Unit tests:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_unit_core.py -v
```

Full security & PostgreSQL integration tests (runs in an isolated `trustvault_test` database):
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

## Known Limits

- A view-only user can still take screenshots or photograph the screen.
- Revoke cannot recall a file already downloaded, or pages already shown on screen.
- A database superuser who also controls `AUDIT_HMAC_KEY` could rewrite history; external checkpoints in separate storage detect truncation.
- An admin can share a file with someone else (not themselves); the owner receives a notice and can revoke, but copies already taken cannot be recalled.
