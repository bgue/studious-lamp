CREATE TABLE IF NOT EXISTS cur_assign_assignment_line (
  assignment_id TEXT NOT NULL,
  line_no INTEGER NOT NULL,
  kind TEXT NOT NULL,
  traveler_id TEXT,
  step_key TEXT,
  text TEXT,
  qty TEXT,
  unit TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_assign_assignment_line_assignment_line ON cur_assign_assignment_line (assignment_id, line_no);

CREATE INDEX IF NOT EXISTS ix_cur_assign_assignment_line_step ON cur_assign_assignment_line (traveler_id, step_key);
