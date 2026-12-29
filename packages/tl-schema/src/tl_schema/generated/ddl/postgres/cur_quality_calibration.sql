CREATE TABLE IF NOT EXISTS cur_quality_calibration (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  instrument_id TEXT COLLATE "C" NOT NULL,
  entry TEXT COLLATE "C" NOT NULL,
  on_date TEXT COLLATE "C" NOT NULL,
  due_on TEXT COLLATE "C",
  lab TEXT COLLATE "C",
  certificate_no TEXT COLLATE "C",
  certificate_file_id TEXT COLLATE "C",
  certificate_name TEXT COLLATE "C",
  interval_days BIGINT,
  note TEXT COLLATE "C",
  replaced BOOLEAN NOT NULL,
  seq BIGINT NOT NULL,
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_quality_calibration_instrument ON cur_quality_calibration (instrument_id);
