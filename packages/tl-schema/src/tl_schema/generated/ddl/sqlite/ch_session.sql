CREATE TABLE IF NOT EXISTS ch_session (
  binding_id TEXT NOT NULL,
  record_id TEXT,
  plan_json TEXT,
  nonce TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  used INTEGER NOT NULL DEFAULT 0,
  expires_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_session_binding_id ON ch_session (binding_id);

CREATE INDEX IF NOT EXISTS ix_ch_session_expires ON ch_session (expires_at);
