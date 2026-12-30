CREATE TABLE IF NOT EXISTS cur_assign_crew_foreman (
  crew_id TEXT NOT NULL,
  account TEXT NOT NULL,
  from_day TEXT NOT NULL,
  to_day TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_assign_crew_foreman_crew_foreman_span ON cur_assign_crew_foreman (crew_id, from_day);
