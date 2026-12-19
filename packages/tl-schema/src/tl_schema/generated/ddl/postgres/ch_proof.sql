CREATE TABLE IF NOT EXISTS ch_proof (
  binding_id TEXT COLLATE "C" NOT NULL,
  code_hash TEXT COLLATE "C" NOT NULL,
  attempts BIGINT NOT NULL DEFAULT 0,
  sends_hour BIGINT NOT NULL DEFAULT 0,
  expires_at TEXT COLLATE "C" NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_proof_binding_id ON ch_proof (binding_id);
