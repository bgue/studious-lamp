CREATE TABLE IF NOT EXISTS cur_techreg_item (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  item_type TEXT NOT NULL,
  pack TEXT NOT NULL,
  item_key TEXT NOT NULL,
  local_no TEXT,
  parent_id TEXT,
  tag_id TEXT,
  revision TEXT,
  source_ref TEXT,
  credit_qty TEXT,
  credit_unit TEXT,
  class TEXT,
  class_act TEXT,
  key_status TEXT NOT NULL DEFAULT 'ok',
  pattern_code TEXT,
  origin TEXT NOT NULL,
  superseded_by TEXT,
  reconfig_due INTEGER NOT NULL DEFAULT 0,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_techreg_item_key ON cur_techreg_item (scope, item_type, item_key);

CREATE INDEX IF NOT EXISTS ix_cur_techreg_item_parent ON cur_techreg_item (scope, parent_id);

CREATE INDEX IF NOT EXISTS ix_cur_techreg_item_revision ON cur_techreg_item (scope, item_type, revision);
