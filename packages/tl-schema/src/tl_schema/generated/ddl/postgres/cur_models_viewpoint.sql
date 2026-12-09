CREATE TABLE IF NOT EXISTS cur_models_viewpoint (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  model_id TEXT COLLATE "C" NOT NULL,
  revision_id TEXT COLLATE "C",
  model_scope_id TEXT COLLATE "C",
  scope_document_id TEXT COLLATE "C",
  guid TEXT COLLATE "C",
  fragment TEXT COLLATE "C",
  viewpoint TEXT COLLATE "C" NOT NULL,
  created_by TEXT COLLATE "C" NOT NULL,
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_models_viewpoint_model ON cur_models_viewpoint (model_id);
