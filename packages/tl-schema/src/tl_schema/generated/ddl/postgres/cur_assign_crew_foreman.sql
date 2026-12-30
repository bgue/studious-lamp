CREATE TABLE IF NOT EXISTS cur_assign_crew_foreman (
  crew_id TEXT COLLATE "C" NOT NULL,
  account TEXT COLLATE "C" NOT NULL,
  from_day TEXT COLLATE "C" NOT NULL,
  to_day TEXT COLLATE "C"
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_assign_crew_foreman_crew_foreman_span ON cur_assign_crew_foreman (crew_id, from_day);
