CREATE TABLE IF NOT EXISTS ch_instance (
  adapter TEXT COLLATE "C" NOT NULL,
  instance_id TEXT COLLATE "C" NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_instance_adapter ON ch_instance (adapter);
