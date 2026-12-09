CREATE TABLE IF NOT EXISTS pending_upload (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  account_id TEXT NOT NULL,
  content_sha256 TEXT NOT NULL,
  size_bytes INTEGER NOT NULL,
  media_type TEXT NOT NULL,
  object_key TEXT NOT NULL,
  kind TEXT NOT NULL,
  received_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_pending_upload_account_project_sha ON pending_upload (account_id, project_id, content_sha256);

CREATE INDEX IF NOT EXISTS ix_pending_upload_account_id ON pending_upload (account_id);

CREATE INDEX IF NOT EXISTS ix_pending_upload_received_at ON pending_upload (received_at);
