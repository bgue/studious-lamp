CREATE TABLE IF NOT EXISTS cur_channel_binding (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  account TEXT COLLATE "C" NOT NULL,
  adapter TEXT COLLATE "C" NOT NULL,
  adapter_instance TEXT COLLATE "C" NOT NULL,
  address_kind TEXT COLLATE "C" NOT NULL,
  address_hash TEXT COLLATE "C" NOT NULL,
  hash_key_id BIGINT NOT NULL DEFAULT 1,
  state TEXT COLLATE "C" NOT NULL DEFAULT 'pending',
  consent TEXT COLLATE "C" NOT NULL DEFAULT 'none',
  consent_version TEXT COLLATE "C",
  opt_out_reason TEXT COLLATE "C",
  relay_opt_in BOOLEAN NOT NULL DEFAULT FALSE,
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_channel_binding_account ON cur_channel_binding (account);

CREATE INDEX IF NOT EXISTS ix_cur_channel_binding_address_hash ON cur_channel_binding (address_hash);
