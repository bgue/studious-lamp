CREATE TABLE IF NOT EXISTS cur_route_traveler (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  subject_id TEXT COLLATE "C" NOT NULL,
  subject_type TEXT COLLATE "C" NOT NULL,
  route_package TEXT COLLATE "C" NOT NULL,
  route_id TEXT COLLATE "C" NOT NULL,
  route_version BIGINT NOT NULL,
  route_hash TEXT COLLATE "C" NOT NULL,
  inputs_json JSONB NOT NULL DEFAULT '{}',
  steps_json JSONB NOT NULL DEFAULT '{}',
  gate_inspections_json JSONB NOT NULL DEFAULT '{}',
  activity_ref TEXT COLLATE "C",
  location_ref TEXT COLLATE "C",
  created_by TEXT COLLATE "C" NOT NULL,
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_route_traveler_route ON cur_route_traveler (route_id);

CREATE INDEX IF NOT EXISTS ix_cur_route_traveler_subject ON cur_route_traveler (subject_id);
