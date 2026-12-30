CREATE TABLE IF NOT EXISTS cur_assign_assignment (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  traveler_id TEXT COLLATE "C",
  assignee_kind TEXT COLLATE "C" NOT NULL DEFAULT 'person',
  assignee_id TEXT COLLATE "C" NOT NULL,
  window_start TEXT COLLATE "C" NOT NULL,
  window_end TEXT COLLATE "C" NOT NULL,
  shift TEXT COLLATE "C",
  place TEXT COLLATE "C",
  location_ref TEXT COLLATE "C",
  offered_by TEXT COLLATE "C" NOT NULL,
  accepted_at TEXT COLLATE "C",
  done_at TEXT COLLATE "C",
  confirmed_by TEXT COLLATE "C",
  confirmed_at TEXT COLLATE "C",
  cancel_reason TEXT COLLATE "C",
  decline_reason TEXT COLLATE "C",
  counter_start TEXT COLLATE "C",
  counter_end TEXT COLLATE "C",
  counter_shift TEXT COLLATE "C",
  counter_reason TEXT COLLATE "C",
  on_the_way_at TEXT COLLATE "C",
  on_site_at TEXT COLLATE "C",
  missed_reason TEXT COLLATE "C",
  reassigned_from TEXT COLLATE "C",
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_assign_assignment_assignee ON cur_assign_assignment (assignee_id);

CREATE INDEX IF NOT EXISTS ix_cur_assign_assignment_traveler ON cur_assign_assignment (traveler_id);
