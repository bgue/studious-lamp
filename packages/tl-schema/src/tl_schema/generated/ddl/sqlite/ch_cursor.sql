CREATE TABLE IF NOT EXISTS ch_cursor (
  name TEXT NOT NULL,
  seq INTEGER NOT NULL DEFAULT 0
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_cursor_name ON ch_cursor (name);
