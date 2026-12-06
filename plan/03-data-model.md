# 03. Data Model

```sql
CREATE TABLE users (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email         text NOT NULL UNIQUE,      -- stored lowercase
  password_hash text NOT NULL,
  is_admin      boolean NOT NULL DEFAULT false,
  totp_secret   text,                      -- required for admins
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
  token_hash    bytea PRIMARY KEY,         -- SHA-256 of the cookie token
  user_id       uuid NOT NULL REFERENCES users(id),
  expires_at    timestamptz NOT NULL
);

CREATE TABLE documents (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_id      uuid NOT NULL REFERENCES users(id),
  filename      text NOT NULL,
  content_type  text NOT NULL,
  storage_key   text NOT NULL UNIQUE,
  created_at    timestamptz NOT NULL DEFAULT now(),
  deleted_at    timestamptz,               -- soft delete keeps history
  purge_after   timestamptz                -- deleted_at + 30 days
);

CREATE TABLE notices (                     -- owner notice of admin actions
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES users(id),   -- the owner
  audit_seq     bigint NOT NULL,           -- the audit entry it refers to
  seen_at       timestamptz
);

CREATE TABLE grants (
  document_id   uuid NOT NULL REFERENCES documents(id),
  user_id       uuid NOT NULL REFERENCES users(id),
  level         text NOT NULL CHECK (level IN ('view','download')),
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (document_id, user_id)
);

CREATE TABLE view_sessions (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id   uuid NOT NULL REFERENCES documents(id),
  user_id       uuid NOT NULL REFERENCES users(id),
  expires_at    timestamptz NOT NULL
);

CREATE TABLE audit_log (
  seq            bigint PRIMARY KEY,       -- assigned under a lock, no gaps
  at             timestamptz NOT NULL,
  actor_id       uuid,                     -- null if the actor is unknown
  action         text NOT NULL,
  document_id    uuid,                     -- null for account events
  target_user_id uuid,
  detail         jsonb NOT NULL DEFAULT '{}',
  prev_hash      bytea NOT NULL,
  hash           bytea NOT NULL
);
```

## Database roles

| Role | Used by | Rights |
|---|---|---|
| `tv_migrator` | Migrations only | Owns the tables |
| `tv_app` | The running API | Normal access to app tables; only `SELECT` and `INSERT` on `audit_log` |

Because `tv_app` does not own `audit_log`, it cannot disable its protections.

## Append-only trigger

```sql
CREATE FUNCTION audit_is_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_log is append-only';
END $$;

CREATE TRIGGER audit_no_change
BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_log
FOR EACH STATEMENT EXECUTE FUNCTION audit_is_append_only();

GRANT SELECT, INSERT ON audit_log TO tv_app;
```
