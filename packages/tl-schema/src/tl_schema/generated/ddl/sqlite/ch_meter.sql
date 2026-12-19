CREATE TABLE IF NOT EXISTS ch_meter (
  project TEXT NOT NULL,
  month TEXT NOT NULL,
  kind TEXT NOT NULL,
  units INTEGER NOT NULL DEFAULT 0,
  usd_micro INTEGER NOT NULL DEFAULT 0
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_meter_project_month_kind ON ch_meter (project, month, kind);
