CREATE TABLE IF NOT EXISTS cur_quality_instrument (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  serial TEXT NOT NULL,
  instrument_kind TEXT NOT NULL,
  range_text TEXT,
  owner TEXT,
  interval_days INTEGER NOT NULL,
  calibrated_on TEXT,
  due_on TEXT,
  failed_on TEXT,
  retired_on TEXT,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_quality_instrument_serial ON cur_quality_instrument (serial);
