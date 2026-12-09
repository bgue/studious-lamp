CREATE VIEW IF NOT EXISTS v_models_model_revision AS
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
  t.model_id AS model_id,
  t.seq AS seq,
  t.locator AS locator,
  t.note AS note,
  t.recorded_by AS recorded_by
FROM cur_models_model_revision AS t
JOIN cur_core_record AS r ON r.id = t.id;
