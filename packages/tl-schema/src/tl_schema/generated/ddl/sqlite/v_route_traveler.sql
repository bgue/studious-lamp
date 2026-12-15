CREATE VIEW IF NOT EXISTS v_route_traveler AS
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
  t.subject_id AS subject_id,
  t.subject_type AS subject_type,
  t.route_package AS route_package,
  t.route_id AS route_id,
  t.route_version AS route_version,
  t.route_hash AS route_hash,
  t.inputs_json AS inputs_json,
  t.steps_json AS steps_json,
  t.gate_inspections_json AS gate_inspections_json,
  t.activity_ref AS activity_ref,
  t.location_ref AS location_ref,
  t.created_by AS created_by
FROM cur_route_traveler AS t
JOIN cur_core_record AS r ON r.id = t.id;
