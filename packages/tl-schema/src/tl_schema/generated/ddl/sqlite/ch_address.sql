CREATE TABLE IF NOT EXISTS ch_address (
  binding_id TEXT NOT NULL,
  adapter_instance TEXT NOT NULL,
  address_kind TEXT NOT NULL,
  address TEXT NOT NULL,
  purge_after TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_address_binding_id ON ch_address (binding_id);

CREATE INDEX IF NOT EXISTS ix_ch_address_purge ON ch_address (purge_after);
