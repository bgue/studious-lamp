CREATE TABLE IF NOT EXISTS ch_proof (
  binding_id TEXT NOT NULL,
  code_hash TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  sends_hour INTEGER NOT NULL DEFAULT 0,
  expires_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_proof_binding_id ON ch_proof (binding_id);
