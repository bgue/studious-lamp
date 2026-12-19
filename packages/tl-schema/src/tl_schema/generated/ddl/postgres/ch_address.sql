CREATE TABLE IF NOT EXISTS ch_address (
  binding_id TEXT COLLATE "C" NOT NULL,
  adapter_instance TEXT COLLATE "C" NOT NULL,
  address_kind TEXT COLLATE "C" NOT NULL,
  address TEXT COLLATE "C" NOT NULL,
  purge_after TEXT COLLATE "C" NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_address_binding_id ON ch_address (binding_id);

CREATE INDEX IF NOT EXISTS ix_ch_address_purge ON ch_address (purge_after);
