CREATE TABLE IF NOT EXISTS cur_models_scope (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  model_id TEXT NOT NULL,
  storage TEXT NOT NULL,
  document_id TEXT,
  locator TEXT,
  link_id TEXT,
  lifecycle TEXT NOT NULL DEFAULT 'active',
  added_by TEXT NOT NULL,
  retired_by TEXT,
  retire_reason TEXT,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_models_scope_model ON cur_models_scope (model_id);
