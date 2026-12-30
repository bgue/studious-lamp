CREATE TABLE IF NOT EXISTS cur_completions_system (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  kind TEXT NOT NULL,
  parent_id TEXT,
  last_seq INTEGER NOT NULL
);
