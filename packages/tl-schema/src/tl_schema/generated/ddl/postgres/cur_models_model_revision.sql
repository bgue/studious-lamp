CREATE TABLE IF NOT EXISTS cur_models_model_revision (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  model_id TEXT COLLATE "C" NOT NULL,
  seq BIGINT NOT NULL,
  locator TEXT COLLATE "C" NOT NULL,
  note TEXT COLLATE "C",
  recorded_by TEXT COLLATE "C" NOT NULL,
  last_seq BIGINT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cur_models_model_revision_model_seq ON cur_models_model_revision (model_id, seq);

CREATE INDEX IF NOT EXISTS ix_cur_models_model_revision_model ON cur_models_model_revision (model_id, seq);
