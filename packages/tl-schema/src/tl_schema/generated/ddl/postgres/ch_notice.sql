CREATE TABLE IF NOT EXISTS ch_notice (
  notice_id TEXT COLLATE "C" NOT NULL,
  binding_id TEXT COLLATE "C" NOT NULL,
  record_id TEXT COLLATE "C" NOT NULL,
  record_key TEXT COLLATE "C" NOT NULL,
  template_id TEXT COLLATE "C" NOT NULL,
  class TEXT COLLATE "C" NOT NULL,
  kind TEXT COLLATE "C" NOT NULL,
  state TEXT COLLATE "C" NOT NULL DEFAULT 'queued',
  units BIGINT NOT NULL DEFAULT 0,
  created_at TEXT COLLATE "C" NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_notice_notice_id ON ch_notice (notice_id);

CREATE INDEX IF NOT EXISTS ix_ch_notice_binding ON ch_notice (binding_id);

CREATE INDEX IF NOT EXISTS ix_ch_notice_created ON ch_notice (created_at);

CREATE INDEX IF NOT EXISTS ix_ch_notice_record ON ch_notice (record_id);
