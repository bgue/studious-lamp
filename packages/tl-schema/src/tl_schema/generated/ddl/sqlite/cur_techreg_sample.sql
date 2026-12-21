CREATE TABLE IF NOT EXISTS cur_techreg_sample (
  item_id TEXT NOT NULL,
  exam TEXT NOT NULL,
  lot TEXT,
  reason TEXT NOT NULL,
  selected_by_event TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_techreg_sample_item_exam ON cur_techreg_sample (item_id, exam);

CREATE INDEX IF NOT EXISTS ix_cur_techreg_sample_lot ON cur_techreg_sample (lot);
