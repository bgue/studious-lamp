CREATE TABLE IF NOT EXISTS ch_form_try (
  binding_id TEXT COLLATE "C" NOT NULL,
  try_day TEXT COLLATE "C" NOT NULL,
  try_count BIGINT NOT NULL DEFAULT 0,
  locked_at TEXT COLLATE "C"
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_form_try_binding_id ON ch_form_try (binding_id);
