CREATE TABLE IF NOT EXISTS cur_techreg_item (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  item_type TEXT COLLATE "C" NOT NULL,
  pack TEXT COLLATE "C" NOT NULL,
  item_key TEXT COLLATE "C" NOT NULL,
  local_no TEXT COLLATE "C",
  parent_id TEXT COLLATE "C",
  tag_id TEXT COLLATE "C",
  revision TEXT COLLATE "C",
  source_ref TEXT COLLATE "C",
  credit_qty TEXT COLLATE "C",
  credit_unit TEXT COLLATE "C",
  class TEXT COLLATE "C",
  class_act TEXT COLLATE "C",
  key_status TEXT COLLATE "C" NOT NULL DEFAULT 'ok',
  pattern_code TEXT COLLATE "C",
  origin TEXT COLLATE "C" NOT NULL,
  superseded_by TEXT COLLATE "C",
  reconfig_due BOOLEAN NOT NULL DEFAULT FALSE,
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_techreg_item_key ON cur_techreg_item (scope, item_type, item_key);

CREATE INDEX IF NOT EXISTS ix_cur_techreg_item_parent ON cur_techreg_item (scope, parent_id);

CREATE INDEX IF NOT EXISTS ix_cur_techreg_item_revision ON cur_techreg_item (scope, item_type, revision);
