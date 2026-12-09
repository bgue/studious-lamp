CREATE TABLE IF NOT EXISTS cur_models_model_revision (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  model_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  locator TEXT NOT NULL,
  note TEXT,
  recorded_by TEXT NOT NULL,
  last_seq INTEGER NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_models_model_revision_model_seq ON cur_models_model_revision (model_id, seq);

CREATE INDEX IF NOT EXISTS ix_cur_models_model_revision_model ON cur_models_model_revision (model_id, seq);
