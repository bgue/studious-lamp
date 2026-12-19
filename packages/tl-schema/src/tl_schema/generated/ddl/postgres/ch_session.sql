CREATE TABLE IF NOT EXISTS ch_session (
  binding_id TEXT COLLATE "C" NOT NULL,
  record_id TEXT COLLATE "C",
  plan_json JSONB,
  nonce TEXT COLLATE "C",
  attempts BIGINT NOT NULL DEFAULT 0,
  used BOOLEAN NOT NULL DEFAULT FALSE,
  expires_at TEXT COLLATE "C" NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_session_binding_id ON ch_session (binding_id);

CREATE INDEX IF NOT EXISTS ix_ch_session_expires ON ch_session (expires_at);
