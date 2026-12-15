CREATE TABLE IF NOT EXISTS cur_assign_assignment_line (
  assignment_id TEXT COLLATE "C" NOT NULL,
  line_no BIGINT NOT NULL,
  kind TEXT COLLATE "C" NOT NULL,
  traveler_id TEXT COLLATE "C",
  step_key TEXT COLLATE "C",
  text TEXT COLLATE "C",
  qty TEXT COLLATE "C",
  unit TEXT COLLATE "C"
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_assign_assignment_line_assignment_line ON cur_assign_assignment_line (assignment_id, line_no);

CREATE INDEX IF NOT EXISTS ix_cur_assign_assignment_line_step ON cur_assign_assignment_line (traveler_id, step_key);
