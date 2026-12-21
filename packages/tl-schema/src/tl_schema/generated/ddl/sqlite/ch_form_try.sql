CREATE TABLE IF NOT EXISTS ch_form_try (
  binding_id TEXT NOT NULL,
  try_day TEXT NOT NULL,
  try_count INTEGER NOT NULL DEFAULT 0,
  locked_at TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_form_try_binding_id ON ch_form_try (binding_id);
