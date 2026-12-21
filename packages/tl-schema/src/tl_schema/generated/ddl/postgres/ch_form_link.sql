CREATE TABLE IF NOT EXISTS ch_form_link (
  link_hash TEXT COLLATE "C" NOT NULL,
  binding_id TEXT COLLATE "C" NOT NULL,
  fill_id TEXT COLLATE "C" NOT NULL,
  digest TEXT COLLATE "C" NOT NULL,
  expires_at TEXT COLLATE "C" NOT NULL,
  used BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_form_link_link_hash ON ch_form_link (link_hash);

CREATE INDEX IF NOT EXISTS ix_ch_form_link_binding ON ch_form_link (binding_id);

CREATE INDEX IF NOT EXISTS ix_ch_form_link_expires ON ch_form_link (expires_at);
