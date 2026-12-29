CREATE TABLE IF NOT EXISTS cur_quality_inspection_instrument (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  inspection_id TEXT NOT NULL,
  instrument_id TEXT NOT NULL,
  reading_on TEXT NOT NULL,
  warning TEXT,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_quality_inspection_instrument_inspection ON cur_quality_inspection_instrument (inspection_id);

CREATE INDEX IF NOT EXISTS ix_cur_quality_inspection_instrument_instrument ON cur_quality_inspection_instrument (instrument_id);
