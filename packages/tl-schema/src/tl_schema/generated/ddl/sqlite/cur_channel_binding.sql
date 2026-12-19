CREATE TABLE IF NOT EXISTS cur_channel_binding (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  account TEXT NOT NULL,
  adapter TEXT NOT NULL,
  adapter_instance TEXT NOT NULL,
  address_kind TEXT NOT NULL,
  address_hash TEXT NOT NULL,
  hash_key_id INTEGER NOT NULL DEFAULT 1,
  state TEXT NOT NULL DEFAULT 'pending',
  consent TEXT NOT NULL DEFAULT 'none',
  consent_version TEXT,
  opt_out_reason TEXT,
  relay_opt_in INTEGER NOT NULL DEFAULT 0,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_channel_binding_account ON cur_channel_binding (account);

CREATE INDEX IF NOT EXISTS ix_cur_channel_binding_address_hash ON cur_channel_binding (address_hash);
