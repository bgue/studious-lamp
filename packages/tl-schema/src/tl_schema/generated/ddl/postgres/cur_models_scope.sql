CREATE TABLE IF NOT EXISTS cur_models_scope (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  model_id TEXT COLLATE "C" NOT NULL,
  storage TEXT COLLATE "C" NOT NULL,
  document_id TEXT COLLATE "C",
  locator TEXT COLLATE "C",
  link_id TEXT COLLATE "C",
  lifecycle TEXT COLLATE "C" NOT NULL DEFAULT 'active',
  added_by TEXT COLLATE "C" NOT NULL,
  retired_by TEXT COLLATE "C",
  retire_reason TEXT COLLATE "C",
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_models_scope_model ON cur_models_scope (model_id);
