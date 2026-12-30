CREATE TABLE IF NOT EXISTS cur_assign_crew_member (
  crew_id TEXT NOT NULL,
  account TEXT NOT NULL,
  from_day TEXT NOT NULL,
  to_day TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_assign_crew_member_crew_member_span ON cur_assign_crew_member (crew_id, account, from_day);

CREATE INDEX IF NOT EXISTS ix_cur_assign_crew_member_account ON cur_assign_crew_member (account);
