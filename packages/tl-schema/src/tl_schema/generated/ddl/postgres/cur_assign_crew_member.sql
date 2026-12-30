CREATE TABLE IF NOT EXISTS cur_assign_crew_member (
  crew_id TEXT COLLATE "C" NOT NULL,
  account TEXT COLLATE "C" NOT NULL,
  from_day TEXT COLLATE "C" NOT NULL,
  to_day TEXT COLLATE "C"
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_assign_crew_member_crew_member_span ON cur_assign_crew_member (crew_id, account, from_day);

CREATE INDEX IF NOT EXISTS ix_cur_assign_crew_member_account ON cur_assign_crew_member (account);
