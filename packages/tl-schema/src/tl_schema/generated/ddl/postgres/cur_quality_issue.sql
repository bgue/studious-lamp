CREATE TABLE IF NOT EXISTS cur_quality_issue (
  id TEXT COLLATE "C" PRIMARY KEY,
  scope TEXT COLLATE "C" NOT NULL,
  issue_type TEXT COLLATE "C" NOT NULL,
  subject_id TEXT COLLATE "C",
  about_id TEXT COLLATE "C",
  severity TEXT COLLATE "C",
  category TEXT COLLATE "C",
  area TEXT COLLATE "C",
  system TEXT COLLATE "C",
  owner_kind TEXT COLLATE "C",
  owner_ref TEXT COLLATE "C",
  due_on TEXT COLLATE "C",
  raised_by TEXT COLLATE "C" NOT NULL,
  traveler_id TEXT COLLATE "C",
  issue_status TEXT COLLATE "C" NOT NULL DEFAULT 'Open',
  stage TEXT COLLATE "C",
  closed_on TEXT COLLATE "C",
  steps_json TEXT COLLATE "C",
  last_seq BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_quality_issue_about ON cur_quality_issue (about_id);

CREATE INDEX IF NOT EXISTS ix_cur_quality_issue_subject ON cur_quality_issue (subject_id);

CREATE INDEX IF NOT EXISTS ix_cur_quality_issue_traveler ON cur_quality_issue (traveler_id);
