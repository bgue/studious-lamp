CREATE TABLE IF NOT EXISTS cur_schedule_certification (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  schedule_id TEXT COLLATE "C" NOT NULL,
  schedule_code TEXT COLLATE "C" NOT NULL,
  number BIGINT NOT NULL,
  snapshot_id TEXT COLLATE "C" NOT NULL,
  snapshot_number BIGINT NOT NULL,
  kind TEXT COLLATE "C" NOT NULL,
  note TEXT COLLATE "C",
  certified_by TEXT COLLATE "C" NOT NULL,
  certified_at TEXT COLLATE "C" NOT NULL,
  data_date TEXT COLLATE "C",
  source_sha256 TEXT COLLATE "C",
  typed_sha256 TEXT COLLATE "C",
  last_seq BIGINT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_schedule_certification_schedule_number ON cur_schedule_certification (schedule_id, number);

CREATE INDEX IF NOT EXISTS ix_cur_schedule_certification_schedule_id ON cur_schedule_certification (schedule_id);

CREATE INDEX IF NOT EXISTS ix_cur_schedule_certification_snapshot_id ON cur_schedule_certification (snapshot_id);

CREATE INDEX IF NOT EXISTS ix_cur_schedule_certification_schedule_kind ON cur_schedule_certification (schedule_id, kind, number);
