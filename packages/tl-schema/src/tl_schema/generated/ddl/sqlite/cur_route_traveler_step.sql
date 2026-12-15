CREATE TABLE IF NOT EXISTS cur_route_traveler_step (
  traveler_id TEXT NOT NULL,
  step_key TEXT NOT NULL,
  attempt INTEGER NOT NULL,
  state TEXT NOT NULL DEFAULT 'not_ready',
  done_at TEXT,
  quantity TEXT,
  fact_event_ids_json TEXT,
  recorded_by_json TEXT,
  evidence_json TEXT,
  assignment_id TEXT,
  confirmed_by TEXT,
  confirmed_at TEXT,
  disagrees INTEGER NOT NULL DEFAULT 0,
  held_reason TEXT,
  refused_reason TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_route_traveler_step_traveler_step_attempt ON cur_route_traveler_step (traveler_id, step_key, attempt);

CREATE INDEX IF NOT EXISTS ix_cur_route_traveler_step_assignment ON cur_route_traveler_step (assignment_id);

CREATE INDEX IF NOT EXISTS ix_cur_route_traveler_step_state ON cur_route_traveler_step (state);
