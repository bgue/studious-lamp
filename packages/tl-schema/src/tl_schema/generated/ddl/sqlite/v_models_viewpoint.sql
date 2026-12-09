CREATE VIEW IF NOT EXISTS v_models_viewpoint AS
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
  t.revision_id AS revision_id,
  t.model_scope_id AS model_scope_id,
  t.scope_document_id AS scope_document_id,
  t.guid AS guid,
  t.fragment AS fragment,
  t.viewpoint AS viewpoint,
  t.created_by AS created_by
FROM cur_models_viewpoint AS t
JOIN cur_core_record AS r ON r.id = t.id;
