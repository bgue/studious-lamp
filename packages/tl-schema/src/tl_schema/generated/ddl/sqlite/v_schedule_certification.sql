CREATE VIEW IF NOT EXISTS v_schedule_certification AS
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
  t.schedule_id AS schedule_id,
  t.schedule_code AS schedule_code,
  t.number AS number,
  t.snapshot_id AS snapshot_id,
  t.snapshot_number AS snapshot_number,
  t.kind AS kind,
  t.note AS note,
  t.certified_by AS certified_by,
  t.certified_at AS certified_at,
  t.data_date AS data_date,
  t.source_sha256 AS source_sha256,
  t.typed_sha256 AS typed_sha256
FROM cur_schedule_certification AS t
JOIN cur_core_record AS r ON r.id = t.id;
