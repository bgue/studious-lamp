CREATE TABLE IF NOT EXISTS cur_route_traveler_step (
  traveler_id TEXT COLLATE "C" NOT NULL,
  step_key TEXT COLLATE "C" NOT NULL,
  attempt BIGINT NOT NULL,
  state TEXT COLLATE "C" NOT NULL DEFAULT 'not_ready',
  done_at TEXT COLLATE "C",
  quantity TEXT COLLATE "C",
  fact_event_ids_json JSONB,
  recorded_by_json JSONB,
  evidence_json JSONB,
  assignment_id TEXT COLLATE "C",
  confirmed_by TEXT COLLATE "C",
  confirmed_at TEXT COLLATE "C",
  disagrees BOOLEAN NOT NULL DEFAULT FALSE,
  held_reason TEXT COLLATE "C",
  refused_reason TEXT COLLATE "C"
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_route_traveler_step_traveler_step_attempt ON cur_route_traveler_step (traveler_id, step_key, attempt);

CREATE INDEX IF NOT EXISTS ix_cur_route_traveler_step_assignment ON cur_route_traveler_step (assignment_id);

CREATE INDEX IF NOT EXISTS ix_cur_route_traveler_step_state ON cur_route_traveler_step (state);
