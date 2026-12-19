CREATE TABLE IF NOT EXISTS ch_meter (
  project TEXT COLLATE "C" NOT NULL,
  month TEXT COLLATE "C" NOT NULL,
  kind TEXT COLLATE "C" NOT NULL,
  units BIGINT NOT NULL DEFAULT 0,
  usd_micro BIGINT NOT NULL DEFAULT 0
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_ch_meter_project_month_kind ON ch_meter (project, month, kind);
