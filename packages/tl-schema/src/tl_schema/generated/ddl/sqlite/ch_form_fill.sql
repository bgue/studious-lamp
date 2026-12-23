CREATE TABLE IF NOT EXISTS ch_form_fill (
  binding_id TEXT NOT NULL,
  fill_id TEXT NOT NULL,
  template_pin_json TEXT NOT NULL DEFAULT '{}',
  target_json TEXT NOT NULL DEFAULT '{}',
  state_json TEXT NOT NULL DEFAULT '{}',
  answers_json TEXT NOT NULL DEFAULT '{}',
  started_at TEXT NOT NULL,
  touched_at TEXT NOT NULL,
  nonce TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_form_fill_binding_id ON ch_form_fill (binding_id);

CREATE INDEX IF NOT EXISTS ix_ch_form_fill_touched ON ch_form_fill (touched_at);
