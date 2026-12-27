"""The subject links as the core listed them before the modules declared their own (P2-HSQL D):
``(record type, table, id column, subject column)``. A literal on purpose: it is what the old
statement is built from and what the declarations are compared with. A new declaration adds its row
here only when a test of this list asks for it; no code reads it."""

OLD_LINKS = (
    ("requisitions.LaborRequisition", "cur_requisitions_labor_requisition", "id", "for_record_id"),
    (
        "requisitions.MaterialRequisition",
        "cur_requisitions_material_requisition",
        "id",
        "for_record_id",
    ),
    (
        "requisitions.GeneralRequisition",
        "cur_requisitions_general_requisition",
        "id",
        "for_record_id",
    ),
    ("requisitions.ScaffoldRequest", "cur_requisitions_scaffold_request", "id", "for_record_id"),
    ("requisitions.WorkOrder", "cur_requisitions_work_order", "id", "requisition_id"),
    ("quality.PunchItem", "cur_quality_punch_item", "id", "source_id"),
    ("forms.Submission", "cur_forms_submission", "id", "subject_id"),
    ("forms.IntakeItem", "cur_forms_intake_item", "id", "code_id"),
    ("forms.IntakeCode", "cur_forms_intake_code", "id", "context_id"),
    ("qr.ScanCode", "cur_qr_scan_code", "id", "target_id"),
    ("quality.Inspection", "cur_quality_inspection", "id", "subject_id"),
    ("quality.Issue", "cur_quality_issue", "id", "subject_id"),
    ("scaffold.Scaffold", "cur_scaffold_scaffold", "id", "for_record_id"),
    ("scaffold.ScaffoldInspection", "cur_scaffold_scaffold_inspection", "id", "scaffold_id"),
    ("permits.Permit", "cur_permits_permit", "id", "for_record_id"),
    ("permits.Isolation", "cur_permits_isolation", "id", "point_record_id"),
    ("permits.GasTest", "cur_permits_gas_test", "id", "permit_id"),
    ("models.Model", "cur_models_model", "id", "document_id"),
    ("models.ModelRevision", "cur_models_model_revision", "id", "model_id"),
    ("models.Scope", "cur_models_scope", "id", "model_id"),
    ("models.Viewpoint", "cur_models_viewpoint", "id", "model_id"),
    ("route.Traveler", "cur_route_traveler", "id", "subject_id"),
    ("assign.Assignment", "cur_assign_assignment", "id", "traveler_id"),
)
