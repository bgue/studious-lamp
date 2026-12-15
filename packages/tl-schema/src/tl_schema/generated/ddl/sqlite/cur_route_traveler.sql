CREATE TABLE IF NOT EXISTS cur_route_traveler (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  subject_id TEXT NOT NULL,
  subject_type TEXT NOT NULL,
  route_package TEXT NOT NULL,
  route_id TEXT NOT NULL,
  route_version INTEGER NOT NULL,
  route_hash TEXT NOT NULL,
  inputs_json TEXT NOT NULL DEFAULT '{}',
  steps_json TEXT NOT NULL DEFAULT '{}',
  gate_inspections_json TEXT NOT NULL DEFAULT '{}',
  activity_ref TEXT,
  location_ref TEXT,
  created_by TEXT NOT NULL,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_route_traveler_route ON cur_route_traveler (route_id);

CREATE INDEX IF NOT EXISTS ix_cur_route_traveler_subject ON cur_route_traveler (subject_id);
