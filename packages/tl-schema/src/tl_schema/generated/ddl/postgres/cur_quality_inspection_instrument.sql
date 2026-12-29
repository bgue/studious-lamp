CREATE TABLE IF NOT EXISTS cur_quality_inspection_instrument (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  inspection_id TEXT COLLATE "C" NOT NULL,
  instrument_id TEXT COLLATE "C" NOT NULL,
  reading_on TEXT COLLATE "C" NOT NULL,
  warning TEXT COLLATE "C",
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_quality_inspection_instrument_inspection ON cur_quality_inspection_instrument (inspection_id);

CREATE INDEX IF NOT EXISTS ix_cur_quality_inspection_instrument_instrument ON cur_quality_inspection_instrument (instrument_id);
