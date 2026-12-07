-- TrustVault Initial Schema & Roles
-- Executed by tv_migrator (table owner). The running API connects as tv_app.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Create restricted application role if it does not exist
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tv_app') THEN
    CREATE ROLE tv_app LOGIN PASSWORD 'tv_app_dev_pw';
  END IF;
END $$;

-- 2. Tables
CREATE TABLE IF NOT EXISTS users (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email         text NOT NULL UNIQUE,
  password_hash text NOT NULL,
  is_admin      boolean NOT NULL DEFAULT false,
  totp_secret   text,
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sessions (
  token_hash      bytea PRIMARY KEY,
  user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  totp_verified   boolean NOT NULL DEFAULT false,
  expires_at      timestamptz NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS documents (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_id      uuid NOT NULL REFERENCES users(id),
  filename      text NOT NULL,
  content_type  text NOT NULL,
  size_bytes    bigint NOT NULL DEFAULT 0,
  page_count    integer NOT NULL DEFAULT 1,
  storage_key   text NOT NULL UNIQUE,
  created_at    timestamptz NOT NULL DEFAULT now(),
  deleted_at    timestamptz,
  purge_after   timestamptz
);

CREATE TABLE IF NOT EXISTS grants (
  document_id   uuid NOT NULL REFERENCES documents(id),
  user_id       uuid NOT NULL REFERENCES users(id),
  level         text NOT NULL CHECK (level IN ('view', 'download')),
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (document_id, user_id)
);

CREATE TABLE IF NOT EXISTS view_sessions (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id   uuid NOT NULL REFERENCES documents(id),
  user_id       uuid NOT NULL REFERENCES users(id),
  expires_at    timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
  seq            bigint PRIMARY KEY,
  at             timestamptz NOT NULL,
  actor_id       uuid,
  action         text NOT NULL,
  document_id    uuid,
  target_user_id uuid,
  detail         jsonb NOT NULL DEFAULT '{}'::jsonb,
  prev_hash      bytea NOT NULL,
  hash           bytea NOT NULL
);

CREATE TABLE IF NOT EXISTS notices (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES users(id),
  audit_seq     bigint NOT NULL REFERENCES audit_log(seq),
  seen_at       timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now()
);

-- Optional strict mode: two-admin approval queue for admin shares
CREATE TABLE IF NOT EXISTS admin_share_approvals (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id     uuid NOT NULL REFERENCES documents(id),
  target_user_id  uuid NOT NULL REFERENCES users(id),
  level           text NOT NULL CHECK (level IN ('view', 'download')),
  reason          text NOT NULL,
  requested_by    uuid NOT NULL REFERENCES users(id),
  approved_by     uuid REFERENCES users(id),
  status          text NOT NULL CHECK (status IN ('pending', 'approved', 'rejected')) DEFAULT 'pending',
  created_at      timestamptz NOT NULL DEFAULT now(),
  resolved_at     timestamptz
);

CREATE TABLE IF NOT EXISTS document_blobs (
  storage_key   text PRIMARY KEY,
  data          bytea NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_documents_owner ON documents(owner_id);
CREATE INDEX IF NOT EXISTS idx_grants_user ON grants(user_id);
CREATE INDEX IF NOT EXISTS idx_view_sessions_doc_user ON view_sessions(document_id, user_id);
CREATE INDEX IF NOT EXISTS idx_audit_doc_seq ON audit_log(document_id, seq DESC);
CREATE INDEX IF NOT EXISTS idx_audit_actor_action_at ON audit_log(actor_id, action, at DESC);
CREATE INDEX IF NOT EXISTS idx_notices_user ON notices(user_id, created_at DESC);

-- 3. Append-only protection on audit_log
CREATE OR REPLACE FUNCTION audit_is_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_log is append-only';
END $$;

DROP TRIGGER IF EXISTS audit_no_change ON audit_log;
CREATE TRIGGER audit_no_change
BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_log
FOR EACH STATEMENT EXECUTE FUNCTION audit_is_append_only();

-- 4. Least-privilege grants for tv_app
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO tv_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON users, sessions, documents, grants, view_sessions, notices, admin_share_approvals, document_blobs TO tv_app;
GRANT SELECT, INSERT ON audit_log TO tv_app;
