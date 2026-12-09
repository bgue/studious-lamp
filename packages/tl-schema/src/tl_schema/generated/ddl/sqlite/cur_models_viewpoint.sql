CREATE TABLE IF NOT EXISTS cur_models_viewpoint (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  model_id TEXT NOT NULL,
  revision_id TEXT,
  model_scope_id TEXT,
  scope_document_id TEXT,
  guid TEXT,
  fragment TEXT,
  viewpoint TEXT NOT NULL,
  created_by TEXT NOT NULL,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_models_viewpoint_model ON cur_models_viewpoint (model_id);
