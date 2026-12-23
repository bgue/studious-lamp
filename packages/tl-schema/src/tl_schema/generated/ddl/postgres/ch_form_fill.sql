CREATE TABLE IF NOT EXISTS ch_form_fill (
  binding_id TEXT COLLATE "C" NOT NULL,
  fill_id TEXT COLLATE "C" NOT NULL,
  template_pin_json JSONB NOT NULL DEFAULT '{}',
  target_json JSONB NOT NULL DEFAULT '{}',
  state_json JSONB NOT NULL DEFAULT '{}',
  answers_json JSONB NOT NULL DEFAULT '{}',
  started_at TEXT COLLATE "C" NOT NULL,
  touched_at TEXT COLLATE "C" NOT NULL,
  nonce TEXT COLLATE "C" NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_form_fill_binding_id ON ch_form_fill (binding_id);

CREATE INDEX IF NOT EXISTS ix_ch_form_fill_touched ON ch_form_fill (touched_at);
