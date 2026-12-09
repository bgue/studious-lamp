CREATE TABLE IF NOT EXISTS cur_models_model (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  storage TEXT NOT NULL,
  document_id TEXT,
  lifecycle TEXT NOT NULL DEFAULT 'active',
  confidentiality TEXT,
  registered_by TEXT NOT NULL,
  retired_by TEXT,
  retire_reason TEXT,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_models_model_document ON cur_models_model (document_id);
