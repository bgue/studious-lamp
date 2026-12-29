CREATE TABLE IF NOT EXISTS cur_completions_system (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  kind TEXT COLLATE "C" NOT NULL,
  parent_id TEXT COLLATE "C",
  last_seq BIGINT NOT NULL
);
