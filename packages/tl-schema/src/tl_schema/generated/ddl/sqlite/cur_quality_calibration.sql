CREATE TABLE IF NOT EXISTS cur_quality_calibration (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  instrument_id TEXT NOT NULL,
  entry TEXT NOT NULL,
  on_date TEXT NOT NULL,
  due_on TEXT,
  lab TEXT,
  certificate_no TEXT,
  certificate_file_id TEXT,
  certificate_name TEXT,
  interval_days INTEGER,
  note TEXT,
  replaced INTEGER NOT NULL,
  seq INTEGER NOT NULL,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_quality_calibration_instrument ON cur_quality_calibration (instrument_id);
