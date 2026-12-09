CREATE TABLE IF NOT EXISTS pending_upload (
  id TEXT COLLATE "C" PRIMARY KEY,
  project_id TEXT COLLATE "C" NOT NULL,
  account_id TEXT COLLATE "C" NOT NULL,
  content_sha256 TEXT COLLATE "C" NOT NULL,
  size_bytes BIGINT NOT NULL,
  media_type TEXT COLLATE "C" NOT NULL,
  object_key TEXT COLLATE "C" NOT NULL,
  kind TEXT COLLATE "C" NOT NULL,
  received_at TEXT COLLATE "C" NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_pending_upload_account_project_sha ON pending_upload (account_id, project_id, content_sha256);

CREATE INDEX IF NOT EXISTS ix_pending_upload_account_id ON pending_upload (account_id);

CREATE INDEX IF NOT EXISTS ix_pending_upload_received_at ON pending_upload (received_at);
