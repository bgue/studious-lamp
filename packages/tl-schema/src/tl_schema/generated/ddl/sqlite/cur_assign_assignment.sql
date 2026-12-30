CREATE TABLE IF NOT EXISTS cur_assign_assignment (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  traveler_id TEXT,
  assignee_kind TEXT NOT NULL DEFAULT 'person',
  assignee_id TEXT NOT NULL,
  window_start TEXT NOT NULL,
  window_end TEXT NOT NULL,
  shift TEXT,
  place TEXT,
  location_ref TEXT,
  offered_by TEXT NOT NULL,
  accepted_at TEXT,
  done_at TEXT,
  confirmed_by TEXT,
  confirmed_at TEXT,
  cancel_reason TEXT,
  decline_reason TEXT,
  counter_start TEXT,
  counter_end TEXT,
  counter_shift TEXT,
  counter_reason TEXT,
  on_the_way_at TEXT,
  on_site_at TEXT,
  missed_reason TEXT,
  reassigned_from TEXT,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_assign_assignment_assignee ON cur_assign_assignment (assignee_id);

CREATE INDEX IF NOT EXISTS ix_cur_assign_assignment_traveler ON cur_assign_assignment (traveler_id);
