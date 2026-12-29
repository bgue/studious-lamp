CREATE TABLE IF NOT EXISTS cur_quality_instrument (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  serial TEXT COLLATE "C" NOT NULL,
  instrument_kind TEXT COLLATE "C" NOT NULL,
  range_text TEXT COLLATE "C",
  owner TEXT COLLATE "C",
  interval_days BIGINT NOT NULL,
  calibrated_on TEXT COLLATE "C",
  due_on TEXT COLLATE "C",
  failed_on TEXT COLLATE "C",
  retired_on TEXT COLLATE "C",
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_quality_instrument_serial ON cur_quality_instrument (serial);
