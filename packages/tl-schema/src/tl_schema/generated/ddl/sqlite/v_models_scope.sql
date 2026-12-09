CREATE VIEW IF NOT EXISTS v_models_scope AS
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
  t.storage AS storage,
  t.document_id AS document_id,
  t.locator AS locator,
  t.link_id AS link_id,
  t.lifecycle AS lifecycle,
  t.added_by AS added_by,
  t.retired_by AS retired_by,
  t.retire_reason AS retire_reason
FROM cur_models_scope AS t
JOIN cur_core_record AS r ON r.id = t.id;
