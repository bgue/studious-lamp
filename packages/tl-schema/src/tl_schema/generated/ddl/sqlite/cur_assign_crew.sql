CREATE TABLE IF NOT EXISTS cur_assign_crew (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  trade TEXT,
  last_seq INTEGER NOT NULL
);
