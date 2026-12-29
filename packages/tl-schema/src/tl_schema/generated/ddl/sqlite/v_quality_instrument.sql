CREATE VIEW IF NOT EXISTS v_quality_instrument AS
SELECT
  r.id AS id,
  r.key AS key,
  r.type AS record_type,
  r.scope AS scope,
  r.title AS title,
  r.description AS description,
  r.status AS status,
  r.voided AS voided,
  r.version AS version,
  r.conformance AS conformance,
  r.psets_json AS psets_json,
  r.created_at AS created_at,
  r.updated_at AS updated_at,
  t.serial AS serial,
  t.instrument_kind AS instrument_kind,
  t.range_text AS range_text,
  t.owner AS owner,
  t.interval_days AS interval_days,
  t.calibrated_on AS calibrated_on,
  t.due_on AS due_on,
  t.failed_on AS failed_on,
  t.retired_on AS retired_on
FROM cur_quality_instrument AS t
JOIN cur_core_record AS r ON r.id = t.id;
