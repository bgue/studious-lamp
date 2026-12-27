"""P2-IP-PERF1, V3-P1: the faster ``hidden_sql`` answers exactly what the old statement answered.

The old builder (one part per confidential source, each joined to every ``SUBJECT_LINKS`` table
twice on a ``COALESCE`` chain) is copied below as the reference (``old_hidden_sql``): it is
``tl_core.confidentiality`` as of commit 316c5a02, before PERF1 and V3-P1 changed it. The world is
written straight into the current-state tables so that every source, every child, both hops, a
dangling or missing subject, a chain deeper than two hops and the author-only draft rule are all in
play at once; the same ids must come back for each kind of viewer, as a whole set and one record at
a time (``only``), on SQLite and on Postgres.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.confidentiality import (
    _DRAFT_TABLE,  # pyright: ignore[reportPrivateUsage]
    _HOPS,  # pyright: ignore[reportPrivateUsage]
    _LEVELS,  # pyright: ignore[reportPrivateUsage]
    ACCOUNT_PARAM,
    ACTOR_PARAM,
    DRAFT_TYPE,
    OWN_CLASS_TYPES,
    PRIVILEGED,
    Viewer,
    current_viewer,
)
from tl_core.modules import (
    ChildSource,
    ConfidentialSource,
    confidential_sources,
    is_module_record_type,
)
from tl_testkit.subjects import fill_subjects

# the list the core held, a literal: the old statement must not be built from the declarations
from tests.confidentiality.old_links import OLD_LINKS as SUBJECT_LINKS

# --- the old builder, verbatim (reference) ------------------------------------------------------


def _types(types: Iterable[str]) -> str:
    return ", ".join(f"'{t}'" for t in sorted(types))  # names were checked by ConfidentialSource


def _allowed(source: ConfidentialSource, viewer: Viewer) -> str:
    null = source.null_class or ""
    cls = f"COALESCE(s.{source.class_column}, '{null}')"
    classes = ", ".join(f"'{c}'" for c in sorted(_LEVELS) if _LEVELS[c] <= viewer.level)
    clause = f"{cls} IN ({classes})"
    if source.clearance_table is not None and viewer.account:
        clause += (
            f" OR ({cls} = '{PRIVILEGED}' AND EXISTS (SELECT 1 FROM {source.clearance_table} c "
            f"WHERE c.{source.clearance_record_column} = s.{source.id_column} "
            f"AND c.{source.clearance_account_column} = :{ACCOUNT_PARAM}))"
        )
    return clause


def _only(only: str | None) -> str:
    """The extra condition that limits a part to the records asked about (``hr.id = :_cf_id``)."""
    return f" AND {only}" if only else ""


def _subject_chain() -> tuple[str, str]:
    """``(joins, id expression)`` of the record whose class governs ``hr``; only the tables of
    installed modules are named."""
    links = [link for link in SUBJECT_LINKS if is_module_record_type(link[0])]
    joins = " LEFT JOIN cur_core_constraint k ON k.id = hr.id AND hr.type = 'core.Constraint'"
    # the subject columns reached so far, the latest hop first (a flat COALESCE)
    found: list[str] = []
    for hop in range(_HOPS if links else 0):
        current = f"COALESCE({', '.join([*found, 'k.subject_id', 'hr.id'])})"
        hopped: list[str] = []
        for number, (_, table, id_column, subject_column) in enumerate(links):
            alias = f"q{hop}{number}"
            joins += f" LEFT JOIN {table} {alias} ON {alias}.{id_column} = {current}"
            hopped.append(f"{alias}.{subject_column}")
        found = [*hopped, *found]
    final = f"COALESCE({', '.join([*found, 'k.subject_id', 'hr.id'])})"
    return joins + f" LEFT JOIN cur_core_record rr ON rr.id = {final}", final


def _of_types(types: frozenset[str]) -> str:
    return f"rr.type IN ({_types(types)})"


def _own_draft(viewer: Viewer) -> str:
    """SQL that is true when ``hr`` is a submission the viewer wrote, a draft or submitted: its
    class does not hide it from its author, who knows the answers (its subject still can)."""
    if not viewer.account or not is_module_record_type(DRAFT_TYPE):
        return "1 = 0"
    return (
        f"EXISTS (SELECT 1 FROM {_DRAFT_TABLE} d WHERE d.id = hr.id AND d.author = :{ACTOR_PARAM})"
    )


def _source_hidden(source: ConfidentialSource, viewer: Viewer, only: str | None = None) -> str:
    joins, subj = _subject_chain()
    exempt = (
        f" AND NOT (hr.id = rr.id AND {_own_draft(viewer)})"
        if source.record_types & OWN_CLASS_TYPES
        else ""
    )
    return (
        f"SELECT hr.id FROM cur_core_record hr{joins} "
        f"WHERE {_of_types(source.record_types)}"
        f"{_only(only)}{exempt} "
        f"AND NOT EXISTS (SELECT 1 FROM {source.table} s WHERE s.{source.id_column} = {subj} "
        f"AND ({_allowed(source, viewer)}))"
    )


def _child_hidden(
    source: ConfidentialSource, child: ChildSource, viewer: Viewer, only: str | None = None
) -> str:
    """The children whose root is not readable. A flat join to the root: nesting one subquery
    inside another per level overflows SQLite's parser stack."""
    if child.hop is None:
        via, root_key = "", f"ch.{child.root_column}"
    else:
        table, key, root = child.hop
        via = f" JOIN {table} hop ON hop.{key} = ch.{child.root_column}"
        root_key = f"hop.{root}"
    joins, subj = _subject_chain()
    return (
        f"SELECT hr.id FROM cur_core_record hr{joins} "
        f"WHERE {_of_types(child.record_types)}"
        f"{_only(only)} "
        f"AND NOT EXISTS (SELECT 1 FROM {child.table} ch{via} "
        f"JOIN {source.table} s ON s.{source.id_column} = {root_key} "
        f"WHERE ch.{child.id_column} = {subj} AND ({_allowed(source, viewer)}))"
    )


def _own_hidden(source: ConfidentialSource, viewer: Viewer, only: str | None = None) -> str:
    """The records of ``OWN_CLASS_TYPES`` whose own row is not readable (no subject, no join); a
    draft is its author's whatever its class."""
    types = source.record_types & OWN_CLASS_TYPES
    return (
        f"SELECT hr.id FROM cur_core_record hr WHERE hr.type IN ({_types(types)})"
        f"{_only(only)} AND NOT {_own_draft(viewer)} "
        f"AND NOT EXISTS (SELECT 1 FROM {source.table} s WHERE s.{source.id_column} = hr.id "
        f"AND ({_allowed(source, viewer)}))"
    )


def _draft_parts(viewer: Viewer, only: str | None = None) -> list[str]:
    """The drafts the viewer is not the author of: the draft itself, and a record whose governing
    subject is such a draft. Nothing when the forms module is not installed."""
    if not is_module_record_type(DRAFT_TYPE):
        return []
    # a viewer with no account (the default, an agent) is nobody's author; a draft with no
    # author is nobody's too
    other = f"(d.author IS NULL OR d.author <> :{ACTOR_PARAM})" if viewer.account else "1 = 1"
    own = (
        f"SELECT hr.id FROM cur_core_record hr JOIN {_DRAFT_TABLE} d ON d.id = hr.id "
        f"WHERE hr.type = '{DRAFT_TYPE}'{_only(only)} AND d.submitted_on IS NULL "
        f"AND {other}"
    )
    joins, subj = _subject_chain()
    governed = (
        f"SELECT hr.id FROM cur_core_record hr{joins} JOIN {_DRAFT_TABLE} d ON d.id = {subj} "
        f"WHERE hr.id <> {subj} AND rr.type = '{DRAFT_TYPE}'{_only(only)} "
        f"AND d.submitted_on IS NULL AND {other}"
    )
    return [own, governed]


def _source_parts(source: ConfidentialSource, viewer: Viewer, only: str | None = None) -> list[str]:
    """The root's hidden records, then each child's, then the records of an own-class type whose
    own row is not readable."""
    parts = [_source_hidden(source, viewer, only)] + [
        _child_hidden(source, child, viewer, only) for child in source.children
    ]
    if source.record_types & OWN_CLASS_TYPES:
        parts.append(_own_hidden(source, viewer, only))
    return parts


def old_hidden_sql(viewer: Viewer | None = None, *, only: str | None = None) -> str | None:
    """A ``SELECT id`` of every record ``viewer`` must not read; ``None`` when nothing is hidden.

    The text holds only names the modules declared and the bind parameter ``_cf_acct`` (see
    ``params_for``). A system viewer hides nothing (the author-only draft rule included).

    ``only`` is a condition on ``hr.id`` (``hr`` is the record under test) written by the caller
    (``hr.id = :_cf_id``, ``hr.id IN :_cf_ids`` or ``hr.id = l.from_id``, never user input): the
    answer is then the hidden records that also meet it, the same ids as the whole set would
    hold, but the database looks at those records and not at every confidential record.
    """
    who = viewer if viewer is not None else current_viewer()
    if who.system:
        return None
    parts: list[str] = []
    for source in confidential_sources():
        parts.extend(_source_parts(source, who, only))
    parts.extend(_draft_parts(who, only))
    return " UNION ALL ".join(parts) if parts else None


# --- the world ---

SCOPE = "project:P123"
ANN = Viewer(actor="user:ann", level=0, account="user:ann")  # cleared on c_priv, author of drafts
BO = Viewer(actor="user:bo", level=0, account="user:bo")  # author of other drafts
CTL = Viewer(actor="user:ctl", level=1, account="user:ctl")  # restricted, not named anywhere
CTL_ANN = Viewer(actor="user:ann", level=1, account="user:ann")  # restricted and cleared
AGENT = Viewer(actor="agent:x", level=0, account="")
VIEWERS = {
    "lowest": cf.LOWEST,
    "ann": ANN,
    "bo": BO,
    "ctl": CTL,
    "ctl_ann": CTL_ANN,
    "agent": AGENT,
    "restricted_agent": Viewer(actor="agent:y", level=1, account=""),
}

CORR = "correspondence.Correspondence"
DOC = "documents.Document"
LAB = "requisitions.LaborRequisition"
SUB = "forms.Submission"
PUNCH = "quality.PunchItem"
PERMIT = "permits.Permit"
TABLES = {
    CORR: "cur_correspondence_correspondence",
    DOC: "cur_documents_document",
    "legacy.LoadRun": "cur_legacy_load_run",
    LAB: "cur_requisitions_labor_requisition",
    "requisitions.MaterialRequisition": "cur_requisitions_material_requisition",
    "requisitions.GeneralRequisition": "cur_requisitions_general_requisition",
    "requisitions.ScaffoldRequest": "cur_requisitions_scaffold_request",
    "requisitions.WorkOrder": "cur_requisitions_work_order",
    PUNCH: "cur_quality_punch_item",
    SUB: "cur_forms_submission",
    "forms.IntakeItem": "cur_forms_intake_item",
    "forms.IntakeCode": "cur_forms_intake_code",
    "qr.ScanCode": "cur_qr_scan_code",
    "quality.Inspection": "cur_quality_inspection",
    "quality.Issue": "cur_quality_issue",
    PERMIT: "cur_permits_permit",
    "permits.Isolation": "cur_permits_isolation",
    "permits.GasTest": "cur_permits_gas_test",
    "scaffold.Scaffold": "cur_scaffold_scaffold",
    "scaffold.ScaffoldInspection": "cur_scaffold_scaffold_inspection",
    "correspondence.CorrespondenceThread": "cur_correspondence_correspondence_thread",
    "correspondence.ResponseClock": "cur_correspondence_response_clock",
    "documents.Revision": "cur_documents_revision",
    "documents.DerivedDocument": "cur_documents_derived_document",
    "documents.ProcessingJob": "cur_documents_processing_job",
    "core.Constraint": "cur_core_constraint",
    "models.Model": "cur_models_model",
    "models.ModelRevision": "cur_models_model_revision",
    "models.Scope": "cur_models_scope",
    "models.Viewpoint": "cur_models_viewpoint",
    "route.Traveler": "cur_route_traveler",
    "assign.Assignment": "cur_assign_assignment",
    "techreg.Item": "cur_techreg_item",
}
Row = tuple[str, str, Mapping[str, Any]]  # (record id, type, columns of its type table)


def world_rows() -> list[Row]:
    """Every record the equivalence test reads; ``None`` as a type table skips the row."""
    r: list[Row] = []

    def add(rid: str, typ: str, **cols: Any) -> None:
        r.append((rid, typ, cols))

    # sources and their children
    add("c_int", CORR, confidentiality="internal")
    add("c_res", CORR, confidentiality="restricted")
    add("c_priv", CORR, confidentiality="privileged")
    add("c_bogus", CORR, confidentiality="bogus")
    add("c_none", "correspondence.TechnicalItem")  # confidential type, no source row
    add("th_res", "correspondence.CorrespondenceThread", governing_item_id="c_res")
    add("th_int", "correspondence.CorrespondenceThread", governing_item_id="c_int")
    add("th_priv", "correspondence.CorrespondenceThread", governing_item_id="c_priv")
    add("ck_res", "correspondence.ResponseClock", item_id="c_res")
    add("d_int", DOC, confidentiality="internal")
    add("d_res", DOC, confidentiality="restricted")
    add("d_null", DOC, confidentiality=None)
    add("d_priv", DOC, confidentiality="privileged")
    add("rev_res", "documents.Revision", document_id="d_res")
    add("rev_int", "documents.Revision", document_id="d_int")
    add("dd_res", "documents.DerivedDocument", source_document_id="d_res")
    add("dd_int", "documents.DerivedDocument", source_document_id="d_int")
    add("job_res", "documents.ProcessingJob", derived_id="dd_res")
    add("job_int", "documents.ProcessingJob", derived_id="dd_int")
    add("l_res", "legacy.LoadRun", confidentiality="restricted")
    add("l_int", "legacy.LoadRun", confidentiality="internal")
    # requisitions, work orders, punch items, constraints (one and two hops, dangling, deep)
    add("lab_res", LAB, for_record_id="c_res")
    add("lab_int", LAB, for_record_id="c_int")
    add("lab_none", LAB)
    add("lab_dangling", LAB, for_record_id="nowhere")
    add("lab_chain", LAB, for_record_id="lab_res")
    add("lab_deep", LAB, for_record_id="lab_chain")
    add("lab_priv", LAB, for_record_id="c_priv")
    add("mat_res", "requisitions.MaterialRequisition", for_record_id="c_res")
    add("gen_res", "requisitions.GeneralRequisition", for_record_id="c_res")
    add("scf_res", "requisitions.ScaffoldRequest", for_record_id="c_res")
    add("scf_int", "requisitions.ScaffoldRequest", for_record_id="c_int")
    add("wo_res", "requisitions.WorkOrder", requisition_id="lab_res")
    add("wo_int", "requisitions.WorkOrder", requisition_id="lab_int")
    add("wo_priv", "requisitions.WorkOrder", requisition_id="lab_priv")
    add("pu_c", PUNCH, source_id="c_res")
    add("pu_wo", PUNCH, source_id="wo_res")
    add("pu_int", PUNCH, source_id="c_int")
    add("pu_none", PUNCH)
    add("con_c", "core.Constraint", subject_id="c_res")
    add("con_int", "core.Constraint", subject_id="c_int")
    add("con_wo", "core.Constraint", subject_id="wo_res")
    add("con_priv", "core.Constraint", subject_id="c_priv")
    add("con_nowhere", "core.Constraint", subject_id="nowhere")
    # permits, gas tests, isolations, scan codes, inspections
    add("pm_res", PERMIT, for_record_id="c_res")
    add("pm_int", PERMIT, for_record_id="c_int")
    add("pm_priv", PERMIT, for_record_id="c_priv")
    add("pm_free", PERMIT)
    add("gt_res", "permits.GasTest", permit_id="pm_res")
    add("gt_priv", "permits.GasTest", permit_id="pm_priv")
    add("gt_int", "permits.GasTest", permit_id="pm_int")
    add("iso_res", "permits.Isolation", point_record_id="c_res")
    add("iso_none", "permits.Isolation")
    add("sc_pm", "qr.ScanCode", target_id="pm_res")
    add("sc_c", "qr.ScanCode", target_id="c_res")
    add("sc_int", "qr.ScanCode", target_id="pm_int")
    add("in_res", "quality.Inspection", subject_id="c_res")
    add("in_pm", "quality.Inspection", subject_id="pm_res")
    add("in_int", "quality.Inspection", subject_id="c_int")
    # issues (P2-QUAL U1a): one hop to the root, the traveler on one two
    add("is_res", "quality.Issue", subject_id="c_res")
    add("is_int", "quality.Issue", subject_id="c_int")
    add("is_free", "quality.Issue")
    add("tv_is_res", "route.Traveler", subject_id="is_res")
    add("tv_is_int", "route.Traveler", subject_id="is_int")
    # scaffolds (one hop to a requisition's record, two hops through the request) and inspections
    add("sf_res", "scaffold.Scaffold", for_record_id="c_res")
    add("sf_int", "scaffold.Scaffold", for_record_id="c_int")
    add("sf_req", "scaffold.Scaffold", for_record_id="scf_res")
    add("sf_none", "scaffold.Scaffold")
    add("si_res", "scaffold.ScaffoldInspection", scaffold_id="sf_res")
    add("si_int", "scaffold.ScaffoldInspection", scaffold_id="sf_int")
    add("si_req", "scaffold.ScaffoldInspection", scaffold_id="sf_req")
    # models (P2-VP2 S4): a stored model by its document, an external one by its own class, and
    # a revision, a scope (no document of its own: the second subject of ``ALSO_SUBJECT_LINKS``
    # is the old statement's blind spot, tested in the models module) and a viewpoint by model
    add("mo_res", "models.Model", document_id="d_res")
    add("mo_int", "models.Model", document_id="d_int")
    add("mo_ext_res", "models.Model", confidentiality="restricted")
    add("mo_ext_int", "models.Model")
    add("mr_res", "models.ModelRevision", model_id="mo_ext_res")
    add("mr_int", "models.ModelRevision", model_id="mo_ext_int")
    add("ms_res", "models.Scope", model_id="mo_res")
    add("ms_int", "models.Scope", model_id="mo_int")
    add("ms_ext", "models.Scope", model_id="mo_ext_res")
    add("mv_res", "models.Viewpoint", model_id="mo_res")
    add("mv_int", "models.Viewpoint", model_id="mo_int")
    # route and assign (P2-RT1 S4): a traveler by its scope item, an assignment by its traveler
    # (two hops to the scope item), one with no traveler is its own subject
    add("tv_res", "route.Traveler", subject_id="c_res")
    add("tv_int", "route.Traveler", subject_id="c_int")
    add("tv_cls", "route.Traveler", held_class="restricted")  # hidden by its own class row
    add("as_res", "assign.Assignment", traveler_id="tv_res")
    add("as_int", "assign.Assignment", traveler_id="tv_int")
    add("as_free", "assign.Assignment")
    # register items (P2-REGISTER S1): an item is its own source, a NULL class is internal, and a
    # requisition raised for an item is hidden with it (one hop)
    add("ti_int", "techreg.Item", **{"class": "internal"})
    add("ti_res", "techreg.Item", **{"class": "restricted"})
    add("ti_null", "techreg.Item")
    add("ti_priv", "techreg.Item", **{"class": "privileged"})
    add("ti_bogus", "techreg.Item", **{"class": "bogus"})
    add("ti_none", "techreg.Item#norow")  # a confidential type with no source row is hidden
    add("lab_item_res", LAB, for_record_id="ti_res")
    add("lab_item_int", LAB, for_record_id="ti_null")
    # forms: classes, drafts, authors, subjects, intake
    done = "2026-11-01"
    add("f_int", SUB, answer_class="internal", author="user:ann", submitted_on=done)
    add("f_res", SUB, answer_class="restricted", author="user:bo", submitted_on=done)
    add("f_priv", SUB, answer_class="privileged", author="user:bo", submitted_on=done)
    add("f_own_res", SUB, answer_class="restricted", author="user:ann", submitted_on=done)
    add("f_on_c", SUB, answer_class="internal", subject_id="c_res", submitted_on=done)
    add("f_on_int", SUB, answer_class="internal", subject_id="c_int", submitted_on=done)
    add("f_on_pu", SUB, answer_class="internal", subject_id="pu_c", submitted_on=done)
    add("f_on_wo", SUB, answer_class="internal", subject_id="pu_wo", submitted_on=done)
    add("d_ann", SUB, answer_class="internal", author="user:ann")
    add("d_bo", SUB, answer_class="internal", author="user:bo")
    add("d_noauth", SUB, answer_class="internal")
    add("d_ann_res", SUB, answer_class="restricted", author="user:ann")
    add("d_ann_nocls", SUB, author="user:ann")
    add("f_missing", SUB + "#norow")
    add("pu_on_dbo", PUNCH, source_id="d_bo")
    add("pu_on_dann", PUNCH, source_id="d_ann")
    add("in_on_dbo", "quality.Inspection", subject_id="d_bo")
    add("sc_on_dann", "qr.ScanCode", target_id="d_ann")
    add("f_on_dbo", SUB, answer_class="internal", subject_id="d_bo", submitted_on=done)
    add("ic_res", "forms.IntakeCode", context_id="c_res")
    add("ic_int", "forms.IntakeCode", context_id="c_int")
    add("ic_none", "forms.IntakeCode")
    add("ii_res", "forms.IntakeItem", code_id="ic_res")
    add("ii_int", "forms.IntakeItem", code_id="ic_int")
    add("ii_none", "forms.IntakeItem", code_id="ic_none")
    add("ii_ctx", "forms.IntakeItem", code_id="d_bo")
    # records no module knows
    add("other_1", "core.Note")
    add("other_2", "awp.IWP")
    return r


def _required(conn: Connection, table: str) -> dict[str, Any]:
    """A value for each column a row must give (not null, no default); ``count`` makes it unique."""
    if conn.dialect.name == "sqlite":
        rows = conn.execute(text(f"PRAGMA table_info({table})")).all()
        return {
            r[1]: "int" if "INT" in r[2].upper() else "text" for r in rows if r[3] and r[4] is None
        }
    found = conn.execute(
        text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name = :t AND table_schema = current_schema() "
            "AND is_nullable = 'NO' AND column_default IS NULL ORDER BY ordinal_position"
        ),
        {"t": table},
    ).all()
    kinds = {
        "integer": "int",
        "bigint": "int",
        "smallint": "int",
        "boolean": "int",
        "numeric": "int",
    }
    return {
        r[0]: "when" if r[1].startswith(("timestamp", "date")) else kinds.get(r[1], "text")
        for r in found
    }


def build_world(conn: Connection, rows: list[Row] | None = None) -> list[str]:
    """Write the rows (each of a distinct value in every required column, so a unique key never
    clashes); ``cur_core_record`` gets one for each, its type table one when it has a row."""
    required: dict[str, dict[str, str]] = {}
    count = 0

    def insert(table: str, cols: Mapping[str, Any]) -> None:
        nonlocal count
        count += 1
        if table not in required:
            required[table] = _required(conn, table)
        make = {"int": count, "text": f"x{count}", "when": "2026-11-01T00:00:00+00:00"}
        values = {n: make[kind] for n, kind in required[table].items()}
        values.update(cols)
        names = ", ".join(values)
        marks = ", ".join(f":{k}" for k in values)
        conn.execute(text(f"INSERT INTO {table} ({names}) VALUES ({marks})"), values)

    ids: list[str] = []
    for rid, typ, cols in rows if rows is not None else world_rows():
        real = typ.removesuffix("#norow")
        record = {"id": rid, "type": real, "scope": SCOPE, "title": rid, "psets_json": "{}"}
        insert("cur_core_record", record)
        table = TABLES.get(real)
        held = cols.get("held_class")  # not a column of the type table
        cols = {k: v for k, v in cols.items() if k != "held_class"}
        if table is not None and typ == real:
            insert(table, {"id": rid, "scope": SCOPE, **cols})
            if real == "route.Traveler":  # the traveler's own class row (NULL is internal)
                insert("cur_route_traveler_class", {"id": rid, "class": held})
        ids.append(rid)
    clearance = {
        "clearance_id": "cl1",
        "scope": SCOPE,
        "record_id": "c_priv",
        "account": "user:ann",
    }
    insert("cur_correspondence_clearance", clearance)
    fill_subjects(conn, ids)
    return ids


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> tuple[DbTarget, list[str]]:
    target = new_db()
    create_schema(target)
    with open_uow(target) as uow:
        ids = build_world(uow.conn())
    return target, ids


def ids_of(conn: Connection, sql: str | None, viewer: Viewer, **extra: Any) -> set[str]:
    """The ids ``sql`` answers (an empty set for ``None``, nothing hidden)."""
    if sql is None:
        return set()
    params = {**cf.params_for(sql, viewer), **extra}
    return {str(row[0]) for row in conn.execute(text(sql), params)}


def old_ids(conn: Connection, viewer: Viewer, **kw: Any) -> set[str]:
    return ids_of(conn, old_hidden_sql(viewer, **kw), viewer)


# --- tests ---


def test_the_world_has_every_source_and_both_hops() -> None:
    assert {s.table for s in confidential_sources()} == {
        "cur_correspondence_correspondence",
        "cur_documents_document",
        "cur_forms_submission",
        "cur_legacy_load_run",
        "cur_models_model",
        "cur_route_traveler_class",  # the traveler's class, its subject's (P2-REGISTER S3)
        "cur_techreg_item",  # the register item is its own source (P2-REGISTER S1), world rows ti_*
    }
    assert _HOPS == 2
    declared = {(x.record_type, x.table, x.id_column, x.column) for x in cf.subject_links()}
    assert declared == set(SUBJECT_LINKS)
    assert {row[0] for row in SUBJECT_LINKS if is_module_record_type(row[0])} == {
        row[0] for row in SUBJECT_LINKS
    }
    assert {typ for _, typ, _ in world_rows() if typ in TABLES} >= {row[0] for row in SUBJECT_LINKS}


@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_the_whole_set_is_the_old_set(world: tuple[DbTarget, list[str]], who: str) -> None:
    target, ids = world
    viewer = VIEWERS[who]
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        old = ids_of(conn, old_hidden_sql(viewer), viewer)
        new = ids_of(conn, cf.hidden_sql(viewer), viewer)
        assert new == old
        assert old <= set(ids)
        # the world is rich enough that the answer is neither empty nor everything
        assert 0 < len(old) < len(ids) or who == "ctl_ann"


@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_only_scopes_and_viewpoints_with_a_hidden_own_document_differ_from_the_old_set(
    new_db: Callable[[], DbTarget], who: str
) -> None:
    """The one place the new statement answers more than the old (P2-VP2 S4, the second subject):
    a scope, or a viewpoint pinned to one, whose own document the viewer may not read is hidden
    under a model the viewer may read. Everything else, the models rows included, is the old
    answer: new == old plus exactly those records, for a viewer without clearance of the document,
    and new == old for one with it."""
    own = {
        "ms_doc_res": ("models.Scope", {"model_id": "mo_int", "document_id": "d_res"}, "d_res"),
        "ms_doc_priv": ("models.Scope", {"model_id": "mo_int", "document_id": "d_priv"}, "d_priv"),
        "ms_doc_int": ("models.Scope", {"model_id": "mo_int", "document_id": "d_int"}, "d_int"),
        "ms_doc_none": ("models.Scope", {"model_id": "mo_int"}, None),
        "mv_doc_res": (
            "models.Viewpoint",
            {"model_id": "mo_int", "scope_document_id": "d_res"},
            "d_res",
        ),
        "mv_doc_priv": (
            "models.Viewpoint",
            {"model_id": "mo_int", "scope_document_id": "d_priv"},
            "d_priv",
        ),
        "mv_doc_int": (
            "models.Viewpoint",
            {"model_id": "mo_int", "scope_document_id": "d_int"},
            "d_int",
        ),
        "mv_doc_none": ("models.Viewpoint", {"model_id": "mo_int"}, None),
    }
    target = new_db()
    create_schema(target)
    extra: list[Row] = [(rid, typ, cols) for rid, (typ, cols, _) in own.items()]
    with open_uow(target) as uow:
        ids = build_world(uow.conn(), [*world_rows(), *extra])
    viewer = VIEWERS[who]
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        old = ids_of(conn, old_hidden_sql(viewer), viewer)
        new = ids_of(conn, cf.hidden_sql(viewer), viewer)
        plus = {rid for rid, (_, _, doc) in own.items() if doc is not None and doc in old}
        assert new == old | plus
        assert not plus & old  # the old statement misses exactly these
        assert cf.hidden_among(conn, ids, viewer) == new
    if who == "lowest":  # the case is not vacuous: a reader without clearance gets all four
        assert plus == {"ms_doc_res", "ms_doc_priv", "mv_doc_res", "mv_doc_priv"}
    if who == "ctl":  # clearance of restricted, not of a privileged document
        assert plus == {"ms_doc_priv", "mv_doc_priv"}


@pytest.mark.parametrize("who", ["lowest", "ann", "ctl"])
def test_a_null_id_row_in_a_source_or_child_table_hides_nothing_more_or_less(
    world: tuple[DbTarget, list[str]], who: str
) -> None:
    """SQLite lets a TEXT primary key hold NULL; one such row that the viewer may read must not turn
    ``rid NOT IN (set)`` into NULL and show the hidden records of that source (P2-TOOLS-CF1). The
    submission row is also the viewer's own (author), so the own-draft set holds a NULL too
    (P2-TOOLS-TF1)."""
    target, _ = world
    viewer = VIEWERS[who]
    with open_uow(target) as uow:
        conn = uow.conn()
        if conn.dialect.name != "sqlite":
            pytest.skip("only SQLite lets a primary key be NULL")
        before = ids_of(conn, cf.hidden_sql(viewer), viewer)
        assert before == ids_of(conn, old_hidden_sql(viewer), viewer) and before
        for table, cols in (
            ("cur_correspondence_correspondence", {"confidentiality": "internal"}),
            ("cur_documents_document", {"confidentiality": "internal"}),
            (
                "cur_forms_submission",
                {"answer_class": "internal", "author": viewer.account or "x0"},
            ),
            ("cur_legacy_load_run", {"confidentiality": "internal"}),
            ("cur_correspondence_correspondence_thread", {"governing_item_id": "c_int"}),
            ("cur_correspondence_response_clock", {"item_id": "c_int"}),
            ("cur_documents_revision", {"document_id": "d_int"}),
        ):
            required = _required(conn, table)
            values: dict[str, Any] = {n: ("x0" if k == "text" else 0) for n, k in required.items()}
            values.update({"id": None, "scope": SCOPE, **cols})
            names = ", ".join(values)
            marks = ", ".join(f":{k}" for k in values)
            conn.execute(text(f"INSERT INTO {table} ({names}) VALUES ({marks})"), values)
        assert ids_of(conn, cf.hidden_sql(viewer), viewer) == before
        assert ids_of(conn, old_hidden_sql(viewer), viewer) == before


def test_the_viewers_are_told_apart(world: tuple[DbTarget, list[str]]) -> None:
    """Viewers differ, so the comparison can tell a wrong rule from a right one."""
    target, _ = world
    with open_uow(target, readonly=True) as uow:
        sets = {n: ids_of(uow.conn(), cf.hidden_sql(v), v) for n, v in VIEWERS.items()}
    assert len({frozenset(s) for s in sets.values()}) >= 5
    assert "d_bo" in sets["ann"] and "d_bo" not in sets["bo"]
    assert "d_ann" in sets["bo"] and "d_ann" not in sets["ann"]
    assert "c_priv" not in sets["ann"] and "c_priv" in sets["bo"]
    assert "pu_on_dbo" in sets["ann"] and "pu_on_dbo" not in sets["bo"]
    assert "d_ann_res" not in sets["ann"] and "d_ann_res" in sets["bo"]
    assert "con_wo" in sets["lowest"] and "con_wo" not in sets["ctl"]
    assert "gt_res" in sets["lowest"] and "gt_res" not in sets["ctl"]
    assert "ii_res" in sets["lowest"] and "sc_pm" in sets["lowest"] and "job_res" in sets["lowest"]


@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_one_record_at_a_time_is_the_old_answer(
    world: tuple[DbTarget, list[str]], who: str
) -> None:
    """The ``only`` form: every record at once through a correlated condition (``not_hidden_each``
    and ``hidden_among`` use it), and a sample of single records through a bound id."""
    target, ids = world
    viewer = VIEWERS[who]
    each = "SELECT l.id FROM cur_core_record l WHERE l.id IN ({})"
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        whole = old_ids(conn, viewer)
        for build in (old_hidden_sql, cf.hidden_sql):
            sql = build(viewer, only="hr.id = l.id")
            assert sql is not None
            assert ids_of(conn, each.format(sql), viewer) == whole
        for rid in ids:
            only = "hr.id = :_cf_id"
            old = ids_of(conn, old_hidden_sql(viewer, only=only), viewer, _cf_id=rid)
            new = ids_of(conn, cf.hidden_sql(viewer, only=only), viewer, _cf_id=rid)
            assert new == old, rid
            assert cf.is_hidden(conn, rid, viewer) == (rid in whole)


@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_the_row_filters_keep_the_same_records(world: tuple[DbTarget, list[str]], who: str) -> None:
    """``not_hidden`` and ``not_hidden_each`` over every record, and ``hidden_row_ids``."""
    target, ids = world
    viewer = VIEWERS[who]
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        old = old_ids(conn, viewer)
        visible = set(ids) - old
        clause, params = cf.not_hidden("r.id", viewer)
        kept = {
            str(x[0])
            for x in conn.execute(
                text(f"SELECT r.id FROM cur_core_record r WHERE {clause}"), params
            )
        }
        assert kept == visible
        clause, params = cf.not_hidden_each("r.id", viewer)
        kept = {
            str(x[0])
            for x in conn.execute(
                text(f"SELECT r.id FROM cur_core_record r WHERE {clause}"), params
            )
        }
        assert kept == visible
        assert set(cf.hidden_among(conn, ids, viewer)) == old


@pytest.mark.parametrize("alias", ["k", "rr", "hr", "q00", "q01", "q10", "q115", "s", "d", "c"])
@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_an_outer_alias_named_like_an_inner_one_hides_the_same_set(
    world: tuple[DbTarget, list[str]], who: str, alias: str
) -> None:
    """The chain's own aliases never capture a caller's: ``not_hidden_each`` over rows aliased
    ``k``, ``rr``, ``q00`` ... keeps the records it keeps over ``r``."""
    target, ids = world
    viewer = VIEWERS[who]
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        visible = set(ids) - old_ids(conn, viewer)
        clause, params = cf.not_hidden_each(f"{alias}.id", viewer)
        rows = conn.execute(
            text(f"SELECT {alias}.id FROM cur_core_record {alias} WHERE {clause}"), params
        )
        assert {str(x[0]) for x in rows} == visible


def test_a_system_viewer_hides_nothing_and_so_does_the_old_one(
    world: tuple[DbTarget, list[str]],
) -> None:
    with cf.system_view():
        assert cf.hidden_sql() is None
        assert old_hidden_sql() is None
