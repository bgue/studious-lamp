CREATE TABLE IF NOT EXISTS cur_forms_distribution (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  form_code TEXT COLLATE "C" NOT NULL,
  version_policy TEXT COLLATE "C" NOT NULL,
  audience_json JSONB NOT NULL DEFAULT '[]',
  cadence TEXT COLLATE "C" NOT NULL,
  due_time TEXT COLLATE "C",
  surfaces_json JSONB NOT NULL DEFAULT '["web"]',
  active_from TEXT COLLATE "C" NOT NULL,
  active_until TEXT COLLATE "C",
  heading TEXT COLLATE "C" NOT NULL,
  issued_by TEXT COLLATE "C",
  issued_at TIMESTAMPTZ,
  withdrawn_at TIMESTAMPTZ,
  withdrawn_by TEXT COLLATE "C",
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_forms_distribution_form_code ON cur_forms_distribution (form_code);
