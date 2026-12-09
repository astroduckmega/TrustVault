# TrustVault Threat Model (`THREATS.md`)

This document lists the threat vectors considered for TrustVault, how the application stops each one, and the automated tests in `backend/tests/` that prove the controls work.

---

## 1. Unauthorised Document Access (Broken Object-Level Authorization / IDOR)

- **Threat**: A stranger or anonymous caller guesses or reuses a document UUID (`/documents/{id}/download`, `/documents/{id}/views`) or another user's `view_id` (`/views/{view_id}/pages/{n}`) to read confidential files.
- **How TrustVault stops it**:
  - Every document and view route calls `authorize()` in [`backend/app/authz.py`](backend/app/authz.py).
  - User identity is read strictly from the server-side session lookup (`sessions` table via `HttpOnly` cookie token hash) in [`backend/app/auth.py`](backend/app/auth.py), never from request bodies or query parameters.
  - Strangers (users with no `owner_id` match and no `grants` row) receive `404 Document not found` so the API never confirms whether a document ID exists.
  - View sessions (`view_sessions`) are bound to `(document_id, user_id)` and checked against the authenticated user on every page request.
- **Proof (Tests)**:
  - `test_g1_g2_g3_g4_access_and_immediate_revoke` in [`backend/tests/test_security.py`](backend/tests/test_security.py):
    - Asserts anonymous `GET /documents/mine` returns `401`.
    - Asserts stranger `GET /documents/{doc_id}/download` and `POST /documents/{doc_id}/views` return `404`.
    - Asserts using another user's `view_id` (`GET /views/{view_id}/pages/1`) returns `404`.

---

## 2. Stale Access After Revocation (TOCTOU & Cached Links)

- **Threat**: A previously authorised user keeps downloading a file, loading pages in an already-open viewer, or replaying a URL after the owner revokes their access.
- **How TrustVault stops it**:
  - No pre-signed URLs or public storage URLs are ever issued; all file access goes through FastAPI.
  - Revocation (`DELETE /documents/{doc_id}/shares/{target_user_id}` in [`backend/app/routes/shares.py`](backend/app/routes/shares.py)) acquires an exclusive `FOR UPDATE` lock on the document row and deletes both the `grants` row and all `view_sessions` rows for that user in a single transaction.
  - Every page load (`GET /views/{view_id}/pages/{n}`) re-runs `authorize()` with a `FOR SHARE` row lock and returns `Cache-Control: no-store`.
  - File downloads (`GET /documents/{doc_id}/download` in [`backend/app/routes/documents.py`](backend/app/routes/documents.py)) stream in 64 KB chunks and re-verify the `download` grant in a short transaction between chunks.
  - Frontend [`SecureViewer.tsx`](frontend/src/components/SecureViewer.tsx) immediately displays an `"Access revoked"` lock overlay on `404`/`403`/`401`.
- **Proof (Tests)**:
  - `test_g1_g2_g3_g4_access_and_immediate_revoke` in [`backend/tests/test_security.py`](backend/tests/test_security.py):
    - Verifies Bob can view and download while granted, then immediately receives `404` on both `/documents/{doc_id}/download` and `/views/{view_id}/pages/1` after Alice revokes his share.

---

## 3. Privilege Escalation Across Permission Levels & Ownership

- **Threat**:
  - A `view`-only user calls `/documents/{id}/download` directly to bypass UI restrictions.
  - A share recipient attempts to re-share, revoke, or delete a document they do not own.
- **How TrustVault stops it**:
  - `authorize()` enforces `RANK = {"view": 1, "download": 2}` and restricts `MANAGE = {"share", "revoke", "delete", "restore", "audit"}` exclusively to `doc["owner_id"] == user["id"]`.
  - `owner_id` is set from `user["id"]` at upload time and cannot be modified via any endpoint.
  - `view` sessions only serve watermarked PNG renders (`render.render_page_png` stamped with the viewer's email and UTC timestamp), never the raw file.
- **Proof (Tests)**:
  - `test_g1_g2_g3_g4_access_and_immediate_revoke` in [`backend/tests/test_security.py`](backend/tests/test_security.py):
    - Asserts `view`-only user calling `GET /documents/{doc_id}/download` gets `403`.
    - Asserts recipient calling `PUT /documents/{doc_id}/shares` gets `403`.
    - Asserts recipient calling `DELETE /documents/{doc_id}` gets `403`.
  - `test_render_watermarked_text_and_png` in [`backend/tests/test_unit_core.py`](backend/tests/test_unit_core.py):
    - Verifies text uploads are rendered as PNG images rather than raw text.

---

## 4. Audit Log Tampering, Gaps, or Silent Failures

- **Threat**:
  - An attacker or compromised app process deletes or modifies `audit_log` rows to hide unauthorised activity.
  - An action succeeds without its audit entry being recorded, or concurrent requests create sequence gaps.
  - A database superuser alters or truncates recent `audit_log` rows.
- **How TrustVault stops it**:
  - Database least privilege ([`001_init.sql`](backend/migrations/001_init.sql)): the API connects as `tv_app`, which only has `SELECT, INSERT` on `audit_log` (no `UPDATE`, `DELETE`, or `TRUNCATE`).
  - Append-only trigger (`audit_no_change`) blocks `UPDATE`, `DELETE`, and `TRUNCATE` on `audit_log`.
  - [`backend/app/audit.py`](backend/app/audit.py) serialises writers with `SELECT pg_advisory_xact_lock(...)`, computes canonical JSON bytes, and chains `prev_hash` → `hash` using `HMAC-SHA256` with an external `AUDIT_HMAC_KEY` kept outside the database.
  - Every action and its audit entry commit in the same transaction; refused requests (`access_denied`, `login_failed`) are written in an isolated transaction (`record_isolated`).
  - [`verify_audit.py`](backend/scripts/verify_audit.py) and [`checkpoint_audit.py`](backend/scripts/checkpoint_audit.py) detect sequence gaps, broken hash chains, HMAC mismatches, and log truncation.
- **Proof (Tests)**:
  - `test_g5_append_only_and_tamper_detection` in [`backend/tests/test_security.py`](backend/tests/test_security.py):
    - Asserts `tv_app` attempting `DELETE FROM audit_log` raises a PostgreSQL error.
    - Asserts `verify_log()` passes on clean logs, then catches superuser `UPDATE` tampering (`HMAC mismatch`).
  - `test_audit_canonical_hmac_deterministic` in [`backend/tests/test_unit_core.py`](backend/tests/test_unit_core.py):
    - Verifies canonical byte serialization is deterministic regardless of dictionary key order.

---

## 5. Malicious Uploads, XSS, and Path Traversal

- **Threat**:
  - Uploading HTML or SVG files containing `<script>` tags to trigger stored XSS, or disguising executables with a `.pdf`/`.txt` extension.
  - Using `../../` or null bytes in filenames to overwrite or read arbitrary server files.
- **How TrustVault stops it**:
  - [`backend/app/storage.py`](backend/app/storage.py) validates file type from **content magic bytes** (`%PDF-`, PNG header, JPEG header, valid UTF-8 text), explicitly rejecting `<html`, `<!doctype html`, `<svg`, `<script`, and binary files.
  - Enforces a 20 MB streaming read limit (`MAX_UPLOAD_BYTES`).
  - Files are stored under random UUID keys (`resolve_storage_path` enforces UUID format and parent directory containment); user filenames are sanitized (`sanitize_filename`) and stored only as database metadata.
  - Responses include `X-Content-Type-Options: nosniff` and `Content-Disposition: attachment` on downloads.
- **Proof (Tests)**:
  - `test_sanitize_filename_strips_traversal` in [`backend/tests/test_unit_core.py`](backend/tests/test_unit_core.py).
  - `test_detect_content_type_magic_bytes` and `test_disallowed_uploads_rejected` (HTML, DOCTYPE HTML, SVG, PE/MZ binary) in [`backend/tests/test_unit_core.py`](backend/tests/test_unit_core.py).

---

## 6. Cross-Site Request Forgery (CSRF), Session Theft, and Brute-Force Login

- **Threat**:
  - A malicious third-party site triggers state-changing requests using the victim's session cookie.
  - Cookie theft via JavaScript (`document.cookie`) or credential stuffing against `/auth/login`.
- **How TrustVault stops it**:
  - Session tokens are 256-bit random values (`secrets.token_urlsafe(32)`), stored in PostgreSQL only as SHA-256 digests (`sessions.token_hash`).
  - Cookies are set with `HttpOnly`, `SameSite=Strict`, and `Secure` (in HTTPS production).
  - `verify_origin()` in [`backend/app/auth.py`](backend/app/auth.py) rejects any state-changing request (`POST`, `PUT`, `DELETE`) whose `Origin` header does not match `APP_ORIGIN` (`403 Origin mismatch`).
  - Passwords are hashed with **Argon2id** (minimum 12 characters).
  - Login enforces per-IP and per-email sliding-window rate limiting (`429` after 5 failures in 60 seconds) and returns a generic `"Invalid email or password"` message.
- **Proof (Tests)**:
  - `test_password_hash_verify` in [`backend/tests/test_unit_core.py`](backend/tests/test_unit_core.py).
  - `verify_origin` and `sessions` integration exercised across [`backend/tests/test_security.py`](backend/tests/test_security.py) (requires matching `Origin` header on every mutating request).

---

## Known Limits

- A `view`-only recipient can still photograph or screenshot the rendered page on their screen (watermarked with their email and UTC timestamp for attribution).
- Revocation stops future page loads and remaining download chunks, but cannot recall bytes already downloaded or pages already rendered on screen.
- A database superuser who also has access to `AUDIT_HMAC_KEY` could rewrite the hash chain; storing checkpoints (`checkpoint_audit.py`) outside the database server is the defense against truncation.
