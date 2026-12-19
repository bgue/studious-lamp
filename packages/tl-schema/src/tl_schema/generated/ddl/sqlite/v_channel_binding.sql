CREATE VIEW IF NOT EXISTS v_channel_binding AS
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
  t.account AS account,
  t.adapter AS adapter,
  t.adapter_instance AS adapter_instance,
  t.address_kind AS address_kind,
  t.address_hash AS address_hash,
  t.hash_key_id AS hash_key_id,
  t.state AS state,
  t.consent AS consent,
  t.consent_version AS consent_version,
  t.opt_out_reason AS opt_out_reason,
  t.relay_opt_in AS relay_opt_in
FROM cur_channel_binding AS t
JOIN cur_core_record AS r ON r.id = t.id;
