CREATE TABLE IF NOT EXISTS cur_forms_distribution (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  form_code TEXT NOT NULL,
  version_policy TEXT NOT NULL,
  audience_json TEXT NOT NULL DEFAULT '[]',
  cadence TEXT NOT NULL,
  due_time TEXT,
  surfaces_json TEXT NOT NULL DEFAULT '["web"]',
  active_from TEXT NOT NULL,
  active_until TEXT,
  heading TEXT NOT NULL,
  issued_by TEXT,
  issued_at TEXT,
  withdrawn_at TEXT,
  withdrawn_by TEXT,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_forms_distribution_form_code ON cur_forms_distribution (form_code);
