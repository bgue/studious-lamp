CREATE TABLE IF NOT EXISTS cur_schedule_certification (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  schedule_id TEXT NOT NULL,
  schedule_code TEXT NOT NULL,
  number INTEGER NOT NULL,
  snapshot_id TEXT NOT NULL,
  snapshot_number INTEGER NOT NULL,
  kind TEXT NOT NULL,
  note TEXT,
  certified_by TEXT NOT NULL,
  certified_at TEXT NOT NULL,
  data_date TEXT,
  source_sha256 TEXT,
  typed_sha256 TEXT,
  last_seq INTEGER NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_schedule_certification_schedule_number ON cur_schedule_certification (schedule_id, number);

CREATE INDEX IF NOT EXISTS ix_cur_schedule_certification_schedule_id ON cur_schedule_certification (schedule_id);

CREATE INDEX IF NOT EXISTS ix_cur_schedule_certification_snapshot_id ON cur_schedule_certification (snapshot_id);

CREATE INDEX IF NOT EXISTS ix_cur_schedule_certification_schedule_kind ON cur_schedule_certification (schedule_id, kind, number);
