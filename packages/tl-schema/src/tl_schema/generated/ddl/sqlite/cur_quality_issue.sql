CREATE TABLE IF NOT EXISTS cur_quality_issue (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,
  issue_type TEXT NOT NULL,
  subject_id TEXT,
  about_id TEXT,
  severity TEXT,
  category TEXT,
  area TEXT,
  system TEXT,
  owner_kind TEXT,
  owner_ref TEXT,
  due_on TEXT,
  raised_by TEXT NOT NULL,
  traveler_id TEXT,
  issue_status TEXT NOT NULL DEFAULT 'Open',
  stage TEXT,
  closed_on TEXT,
  steps_json TEXT,
  last_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cur_quality_issue_about ON cur_quality_issue (about_id);

CREATE INDEX IF NOT EXISTS ix_cur_quality_issue_subject ON cur_quality_issue (subject_id);

CREATE INDEX IF NOT EXISTS ix_cur_quality_issue_traveler ON cur_quality_issue (traveler_id);
