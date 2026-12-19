CREATE TABLE IF NOT EXISTS ch_notice (
  notice_id TEXT NOT NULL,
  binding_id TEXT NOT NULL,
  record_id TEXT NOT NULL,
  record_key TEXT NOT NULL,
  template_id TEXT NOT NULL,
  class TEXT NOT NULL,
  kind TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'queued',
  units INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_notice_notice_id ON ch_notice (notice_id);

CREATE INDEX IF NOT EXISTS ix_ch_notice_binding ON ch_notice (binding_id);

CREATE INDEX IF NOT EXISTS ix_ch_notice_created ON ch_notice (created_at);

CREATE INDEX IF NOT EXISTS ix_ch_notice_record ON ch_notice (record_id);
