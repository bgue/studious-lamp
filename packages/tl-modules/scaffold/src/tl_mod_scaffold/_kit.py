"""Generated from schema/modules/scaffold/kit.yaml by `just gen`. Do not edit by hand."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from tl_core.kit.fields import AwareTime, KitCommand, Line, RecordId
from tl_schema.kit.ir import (
    ChildIR,
    ColumnIR,
    CommandIR,
    EventIR,
    FilterIR,
    Hidden,
    InputIR,
    KitModule,
    LinkIR,
    ListIR,
    RecordIR,
    RowOp,
    Term,
    Value,
)


class RegisterScaffold(KitCommand):
    """Register a scaffold (state Requested, key ``P123-SCF-0001``) from an approved scaffold
    request: one scaffold per request; the request's elevation, gridline, load class and the record
    it serves are copied."""

    request_id: RecordId
    title: Line = Field(min_length=1, max_length=200)
    location_text: Line | None = Field(default=None, min_length=1, max_length=120)


class DesignScaffold(KitCommand):
    """Requested to Designed."""

    scaffold: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    note: Line | None = Field(default=None, min_length=1, max_length=300)


class ErectScaffold(KitCommand):
    """Designed to Erecting; the first inspection falls due one interval after today."""

    scaffold: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    note: Line | None = Field(default=None, min_length=1, max_length=300)


class InspectScaffold(KitCommand):
    """Record an inspection that is not a pass (conditional: tag yellow; fail: tag red). A fail on
    an Inspected or In Use scaffold also moves it to Modify. ``at``: when it was inspected (not in
    the future, not before the day the scaffold was registered), else now."""

    scaffold: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    note: Line | None = Field(default=None, min_length=1, max_length=300)
    result: Literal["conditional", "fail"]
    at: AwareTime | None = None


class TagScaffoldGreen(KitCommand):
    """Record a passed inspection and tag the scaffold green; from Erecting or Modify it also moves
    to Inspected. Needs the controller word. ``at`` as for an inspection."""

    scaffold: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    note: Line | None = Field(default=None, min_length=1, max_length=300)
    at: AwareTime | None = None


class ReleaseScaffold(KitCommand):
    """Inspected to In Use; refused unless the tag is green."""

    scaffold: RecordId
    expected_version: int | None = Field(default=None, ge=1)


class ModifyScaffold(KitCommand):
    """Inspected or In Use to Modify; the tag stays until the next inspection."""

    scaffold: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    reason: Line = Field(min_length=1, max_length=300)


class DismantleScaffold(KitCommand):
    """Start taking the scaffold down (to Dismantle) once the dismantle check passes."""

    scaffold: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    reason: Line = Field(min_length=1, max_length=300)


class RemoveScaffold(KitCommand):
    """Dismantle to Removed, or Requested or Designed to Removed (the request is withdrawn)."""

    scaffold: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    reason: Line | None = Field(default=None, min_length=1, max_length=300)


KIT = KitModule(
    name="scaffold",
    projector="scaffold_scaffold",
    records=(
        RecordIR(
            name="Scaffold",
            record_type="scaffold.Scaffold",
            table="cur_scaffold_scaffold",
            view="v_scaffold_scaffold",
            noun="scaffold",
            plural="scaffolds",
            hidden=Hidden(kind="with_record", column="for_record_id"),
            slug="scaffolds",
            view_word="scaffold.view",
            states=(
                "Requested",
                "Designed",
                "Erecting",
                "Inspected",
                "In Use",
                "Modify",
                "Dismantle",
                "Removed",
            ),
            closed=("Removed",),
            while_open=(
                "AcceptLink",
                "AddLink",
                "AttachFile",
                "DeclineLink",
                "FlagLink",
                "RepinLink",
                "RetractLink",
                "SetPsetValues",
                "VerifyLink",
            ),
            columns=(
                ColumnIR(name="key", label="Number", source="envelope", column="key"),
                ColumnIR(name="subject", label="Subject", source="envelope", column="title"),
                ColumnIR(
                    name="state", label="State", source="envelope", column="status", kind="state"
                ),
                ColumnIR(name="tag", label="Tag", source="typed", column="tag", kind="enum"),
                ColumnIR(
                    name="tagged_on",
                    label="Tagged on",
                    source="typed",
                    column="tagged_on",
                    kind="date",
                ),
                ColumnIR(
                    name="last_inspected_on",
                    label="Last inspected",
                    source="typed",
                    column="last_inspected_on",
                    kind="date",
                ),
                ColumnIR(
                    name="next_due_on",
                    label="Next due",
                    source="typed",
                    column="next_due_on",
                    kind="date",
                ),
                ColumnIR(name="location", label="Location", source="typed", column="location_text"),
                ColumnIR(name="elevation", label="Elevation", source="typed", column="elevation"),
                ColumnIR(name="gridline", label="Gridline", source="typed", column="gridline"),
                ColumnIR(
                    name="load_class", label="Load class", source="typed", column="load_class"
                ),
                ColumnIR(
                    name="request_key", label="Request", source="ref_key", column="request_id"
                ),
                ColumnIR(name="for_key", label="For", source="ref_key", column="for_record_id"),
                ColumnIR(
                    name="inspection_count",
                    label="Inspections",
                    source="typed",
                    column="inspection_count",
                    kind="int",
                ),
                ColumnIR(
                    name="modify_reason",
                    label="Modify reason",
                    source="typed",
                    column="modify_reason",
                ),
                ColumnIR(
                    name="dismantle_reason",
                    label="Dismantle reason",
                    source="typed",
                    column="dismantle_reason",
                ),
            ),
            filters=(
                FilterIR(
                    name="state",
                    label="State",
                    kind="choice",
                    terms=(Term(source="envelope", column="status", op="eq"),),
                    choices=(
                        "Requested",
                        "Designed",
                        "Erecting",
                        "Inspected",
                        "In Use",
                        "Modify",
                        "Dismantle",
                        "Removed",
                    ),
                ),
                FilterIR(
                    name="tag",
                    label="Tag",
                    kind="choice",
                    terms=(Term(source="typed", column="tag", op="eq"),),
                    choices=("green", "yellow", "red"),
                ),
                FilterIR(
                    name="overdue",
                    label="Overdue",
                    kind="flag",
                    terms=(
                        Term(
                            source="envelope",
                            column="status",
                            op="in",
                            values=("In Use", "Inspected", "Modify"),
                        ),
                        Term(source="typed", column="next_due_on", op="lt", today=True),
                    ),
                ),
            ),
            lists=(
                ListIR(
                    name="all",
                    label="Scaffolds",
                    columns=(
                        "key",
                        "subject",
                        "state",
                        "tag",
                        "last_inspected_on",
                        "next_due_on",
                        "location",
                    ),
                    drop=("location", "last_inspected_on", "subject"),
                ),
                ListIR(
                    name="due",
                    label="Inspections due",
                    columns=("key", "subject", "state", "tag", "next_due_on", "location"),
                    drop=("location", "subject"),
                    where=(
                        Term(
                            source="envelope",
                            column="status",
                            op="in",
                            values=("In Use", "Inspected", "Modify"),
                        ),
                        Term(source="typed", column="next_due_on", op="lte", today=True),
                    ),
                    order=(("next_due_on", "asc"), ("key", "asc")),
                ),
            ),
            detail=(
                "tag",
                "tagged_on",
                "last_inspected_on",
                "next_due_on",
                "location",
                "elevation",
                "gridline",
                "load_class",
                "request_key",
                "for_key",
                "modify_reason",
                "dismantle_reason",
            ),
            sections=(
                ("Status", ("tag", "tagged_on", "last_inspected_on", "next_due_on")),
                ("Where", ("location", "elevation", "gridline")),
                ("Use", ("load_class", "request_key", "for_key")),
                ("Reasons", ("modify_reason", "dismantle_reason")),
            ),
            children=(
                ChildIR(
                    name="inspections",
                    label="Inspections",
                    table="cur_scaffold_scaffold_inspection",
                    parent_column="scaffold_id",
                    columns=(
                        ColumnIR(name="key", label="Number", source="envelope", column="key"),
                        ColumnIR(
                            name="inspected_on",
                            label="Date",
                            source="typed",
                            column="inspected_on",
                            kind="date",
                        ),
                        ColumnIR(
                            name="inspector",
                            label="Inspector",
                            source="typed",
                            column="inspector",
                            kind="actor",
                        ),
                        ColumnIR(
                            name="result",
                            label="Result",
                            source="typed",
                            column="result",
                            kind="enum",
                        ),
                        ColumnIR(
                            name="tag", label="Tag", source="typed", column="tag", kind="enum"
                        ),
                        ColumnIR(name="note", label="Note", source="typed", column="note"),
                    ),
                    order=("inspected_on", "key"),
                    record="ScaffoldInspection",
                ),
            ),
        ),
        RecordIR(
            name="ScaffoldInspection",
            record_type="scaffold.ScaffoldInspection",
            table="cur_scaffold_scaffold_inspection",
            view="v_scaffold_scaffold_inspection",
            noun="inspection",
            plural="inspections",
            hidden=Hidden(kind="with_record", column="scaffold_id"),
        ),
    ),
    events=(
        EventIR(
            event_type="Scaffold.Registered",
            ops=(
                RowOp(
                    op="insert",
                    table="cur_scaffold_scaffold",
                    key=(),
                    set=(
                        ("id", Value(source="stream")),
                        ("scope", Value(source="scope")),
                        ("request_id", Value(source="payload", name="request_id", required=True)),
                        ("for_record_id", Value(source="payload", name="for_record_id")),
                        ("location_text", Value(source="payload", name="location_text")),
                        ("elevation", Value(source="payload", name="elevation")),
                        ("gridline", Value(source="payload", name="gridline")),
                        ("load_class", Value(source="payload", name="load_class")),
                        ("inspection_count", Value(source="const", const=0)),
                    ),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Scaffold.Designed",
            ops=(
                RowOp(
                    op="update",
                    table="cur_scaffold_scaffold",
                    key=(("id", Value(source="stream")),),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Scaffold.Erecting",
            ops=(
                RowOp(
                    op="update",
                    table="cur_scaffold_scaffold",
                    key=(("id", Value(source="stream")),),
                    set=(
                        ("next_due_on", Value(source="payload", name="next_due_on", required=True)),
                    ),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Scaffold.Inspected",
            ops=(
                RowOp(
                    op="update",
                    table="cur_scaffold_scaffold",
                    key=(("id", Value(source="stream")),),
                    set=(
                        ("tag", Value(source="payload", name="tag", required=True)),
                        ("next_due_on", Value(source="payload", name="next_due_on", required=True)),
                        ("tagged_on", Value(source="payload", name="inspected_on", required=True)),
                        (
                            "last_inspected_on",
                            Value(source="payload", name="inspected_on", required=True),
                        ),
                    ),
                    add=(("inspection_count", 1),),
                ),
                RowOp(
                    op="insert",
                    table="cur_scaffold_scaffold_inspection",
                    key=(),
                    set=(
                        ("id", Value(source="payload", name="inspection_id", required=True)),
                        ("scope", Value(source="scope")),
                        ("scaffold_id", Value(source="stream")),
                        ("inspector", Value(source="actor")),
                        (
                            "inspected_on",
                            Value(source="payload", name="inspected_on", required=True),
                        ),
                        ("result", Value(source="payload", name="result", required=True)),
                        ("tag", Value(source="payload", name="tag", required=True)),
                        ("note", Value(source="payload", name="note")),
                    ),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Scaffold.Released",
            ops=(
                RowOp(
                    op="update",
                    table="cur_scaffold_scaffold",
                    key=(("id", Value(source="stream")),),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Scaffold.Modified",
            ops=(
                RowOp(
                    op="update",
                    table="cur_scaffold_scaffold",
                    key=(("id", Value(source="stream")),),
                    set=(("modify_reason", Value(source="payload", name="reason", required=True)),),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Scaffold.DismantleStarted",
            ops=(
                RowOp(
                    op="update",
                    table="cur_scaffold_scaffold",
                    key=(("id", Value(source="stream")),),
                    set=(
                        ("dismantle_reason", Value(source="payload", name="reason", required=True)),
                    ),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Scaffold.Removed",
            ops=(
                RowOp(
                    op="update",
                    table="cur_scaffold_scaffold",
                    key=(("id", Value(source="stream")),),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Scaffold.InspectionDue",
            ops=(
                RowOp(
                    op="update",
                    table="cur_scaffold_scaffold",
                    key=(("id", Value(source="stream")),),
                    set=(
                        ("flagged_due_on", Value(source="payload", name="due_on", required=True)),
                    ),
                ),
            ),
            feed_policy="none",
        ),
    ),
    commands=(
        CommandIR(
            name="RegisterScaffold",
            kind="create",
            record="Scaffold",
            word="scaffold.register",
            label="Register a scaffold",
            doc=RegisterScaffold.__doc__ or "",
            inputs=(
                InputIR(
                    name="request_id",
                    label="Scaffold request",
                    kind="record",
                    required=True,
                    record_types=("requisitions.ScaffoldRequest",),
                    record_states=("Approved", "Scheduled", "In progress", "Done", "Closed"),
                ),
                InputIR(name="title", label="Subject", kind="line", required=True, max_length=200),
                InputIR(name="location_text", label="Location", kind="line", max_length=120),
            ),
            event="Scaffold.Registered",
            payload=("request_id", "location_text"),
            computed=("for_record_id", "elevation", "gridline", "load_class"),
            title="title",
            links=(LinkIR(relation="belongs_to", to="request_id"),),
            hooks=("check", "prepare"),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="DesignScaffold",
            kind="act",
            record="Scaffold",
            word="scaffold.design",
            label="Design the scaffold",
            doc=DesignScaffold.__doc__ or "",
            inputs=(InputIR(name="note", label="Note", kind="line", max_length=300),),
            target="scaffold",
            states=("Requested",),
            transitions=(("Requested", "design"),),
            event="Scaffold.Designed",
            payload=("note",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="ErectScaffold",
            kind="act",
            record="Scaffold",
            word="scaffold.erect",
            label="Start erecting",
            doc=ErectScaffold.__doc__ or "",
            inputs=(InputIR(name="note", label="Note", kind="line", max_length=300),),
            target="scaffold",
            states=("Designed",),
            transitions=(("Designed", "erect"),),
            event="Scaffold.Erecting",
            payload=("note",),
            computed=("next_due_on",),
            hooks=("prepare",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="InspectScaffold",
            kind="act",
            record="Scaffold",
            word="scaffold.inspect",
            label="Record an inspection",
            doc=InspectScaffold.__doc__ or "",
            inputs=(
                InputIR(name="note", label="Note", kind="line", max_length=300),
                InputIR(
                    name="result",
                    label="Result",
                    kind="choice",
                    required=True,
                    choices=("conditional", "fail"),
                ),
                InputIR(name="at", label="Inspected at", kind="datetime"),
            ),
            target="scaffold",
            states=("Erecting", "Inspected", "In Use", "Modify"),
            event="Scaffold.Inspected",
            payload=("result", "note"),
            computed=("inspection_id", "tag", "inspected_on", "next_due_on", "at"),
            hooks=("prepare",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="TagScaffoldGreen",
            kind="act",
            record="Scaffold",
            word="scaffold.tag.green",
            label="Tag the scaffold green",
            doc=TagScaffoldGreen.__doc__ or "",
            inputs=(
                InputIR(name="note", label="Note", kind="line", max_length=300),
                InputIR(name="at", label="Inspected at", kind="datetime"),
            ),
            target="scaffold",
            states=("Erecting", "Modify", "Inspected", "In Use"),
            transitions=(("Erecting", "pass"), ("Modify", "pass")),
            event="Scaffold.Inspected",
            payload=("note",),
            computed=("inspection_id", "result", "tag", "inspected_on", "next_due_on", "at"),
            hooks=("prepare",),
            delegation="excluded:reserved",
            confirm="Tag this scaffold green, safe to use?",
        ),
        CommandIR(
            name="ReleaseScaffold",
            kind="act",
            record="Scaffold",
            word="scaffold.release",
            label="Release the scaffold for use",
            doc=ReleaseScaffold.__doc__ or "",
            inputs=(),
            target="scaffold",
            states=("Inspected",),
            transitions=(("Inspected", "release"),),
            event="Scaffold.Released",
            hooks=("check",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="ModifyScaffold",
            kind="act",
            record="Scaffold",
            word="scaffold.modify",
            label="Modify the scaffold",
            doc=ModifyScaffold.__doc__ or "",
            inputs=(
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=300),
            ),
            target="scaffold",
            states=("Inspected", "In Use"),
            transitions=(("Inspected", "modify"), ("In Use", "modify")),
            event="Scaffold.Modified",
            payload=("reason",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="DismantleScaffold",
            kind="act",
            record="Scaffold",
            word="scaffold.dismantle",
            label="Start dismantling",
            doc=DismantleScaffold.__doc__ or "",
            inputs=(
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=300),
            ),
            target="scaffold",
            states=("Inspected", "In Use", "Modify"),
            transitions=(
                ("Inspected", "dismantle"),
                ("In Use", "dismantle"),
                ("Modify", "dismantle"),
            ),
            event="Scaffold.DismantleStarted",
            payload=("reason",),
            hooks=("check",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="RemoveScaffold",
            kind="act",
            record="Scaffold",
            word="scaffold.remove",
            label="Remove the scaffold, or withdraw the request",
            doc=RemoveScaffold.__doc__ or "",
            inputs=(InputIR(name="reason", label="Reason", kind="line", max_length=300),),
            target="scaffold",
            states=("Requested", "Designed", "Dismantle"),
            transitions=(("Requested", "remove"), ("Designed", "remove"), ("Dismantle", "remove")),
            event="Scaffold.Removed",
            payload=("reason",),
            delegation="excluded:reserved",
        ),
    ),
)

MODELS = (
    RegisterScaffold,
    DesignScaffold,
    ErectScaffold,
    InspectScaffold,
    TagScaffoldGreen,
    ReleaseScaffold,
    ModifyScaffold,
    DismantleScaffold,
    RemoveScaffold,
)
