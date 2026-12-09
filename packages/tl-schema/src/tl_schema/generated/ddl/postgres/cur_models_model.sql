CREATE TABLE IF NOT EXISTS cur_models_model (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  storage TEXT COLLATE "C" NOT NULL,
  document_id TEXT COLLATE "C",
  lifecycle TEXT COLLATE "C" NOT NULL DEFAULT 'active',
  confidentiality TEXT COLLATE "C",
  registered_by TEXT COLLATE "C" NOT NULL,
  retired_by TEXT COLLATE "C",
  retire_reason TEXT COLLATE "C",
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_models_model_document ON cur_models_model (document_id);
