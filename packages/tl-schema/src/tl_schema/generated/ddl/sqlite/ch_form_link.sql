CREATE TABLE IF NOT EXISTS ch_form_link (
  link_hash TEXT NOT NULL,
  binding_id TEXT NOT NULL,
  fill_id TEXT NOT NULL,
  digest TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  used INTEGER NOT NULL DEFAULT 0
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_form_link_link_hash ON ch_form_link (link_hash);

CREATE INDEX IF NOT EXISTS ix_ch_form_link_binding ON ch_form_link (binding_id);

CREATE INDEX IF NOT EXISTS ix_ch_form_link_expires ON ch_form_link (expires_at);
