"""Generated from schema/modules/quality/kit.yaml by `just gen`. Do not edit by hand."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from tl_core.kit.fields import Block, KitCommand, Line, RecordId
from tl_schema.kit.ir import (
    ChildIR,
    ColumnIR,
    CommandIR,
    EventIR,
    FilterIR,
    Hidden,
    InputIR,
    KitModule,
    ListIR,
    RecordIR,
    RowOp,
    Term,
    Value,
)


class RaiseIssue(KitCommand):
    """Raise an issue and start the traveler of its type. An open CAR or NCR raised against an
    issue holds that issue's `close` step; a kind of issue whose route has no `close` step is not
    held."""

    issue_type: Literal["ncr", "car", "qsr", "deficiency", "calibration"]
    title: Line = Field(min_length=1, max_length=200)
    description: Block | None = Field(default=None, min_length=1, max_length=1000)
    about_id: RecordId | None = None
    severity: Literal["minor", "major", "critical"] | None = None
    category: Literal["A", "B", "C"] | None = None
    area: Line | None = Field(default=None, min_length=1, max_length=64)
    system: Line | None = Field(default=None, min_length=1, max_length=64)
    owner_kind: Literal["person", "party"] | None = None
    owner_ref: Line | None = Field(default=None, min_length=1, max_length=40)
    due_on: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class EditIssue(KitCommand):
    """Change fields of an open issue. A change that needs a step the issue was raised without is
    refused until a controller adds the step (Reopen step)."""

    issue: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    title: Line | None = Field(default=None, min_length=1, max_length=200)
    description: Block | None = Field(default=None, min_length=1, max_length=1000)
    severity: Literal["minor", "major", "critical"] | None = None
    category: Literal["A", "B", "C"] | None = None
    area: Line | None = Field(default=None, min_length=1, max_length=64)
    system: Line | None = Field(default=None, min_length=1, max_length=64)
    owner_kind: Literal["person", "party"] | None = None
    owner_ref: Line | None = Field(default=None, min_length=1, max_length=40)
    due_on: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class VoidIssue(KitCommand):
    """Void an open issue and its traveler. Its corrective actions stay Open."""

    issue: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    reason: Line = Field(min_length=1, max_length=300)


class RecordIssueStep(KitCommand):
    """Record that a step of the issue is done. The newest form of the step about this
    issue, and the photos attached to the issue, since the last signature, are its evidence."""

    issue: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    step: Line | None = Field(default=None, min_length=1, max_length=64)
    quantity: Line | None = Field(
        default=None, min_length=1, max_length=16, pattern=r"^[0-9]{1,12}(\.[0-9]{1,3})?$"
    )
    traveler_version: int | None = None


class SignIssueStep(KitCommand):
    """Sign a recorded step, as someone who did not do it, after reading what was recorded."""

    issue: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    step: Line | None = Field(default=None, min_length=1, max_length=64)
    traveler_version: int | None = None


class RefuseIssueStep(KitCommand):
    """Refuse to sign a recorded step: it is to be done again."""

    issue: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    step: Line | None = Field(default=None, min_length=1, max_length=64)
    traveler_version: int | None = None
    reason: Line = Field(min_length=1, max_length=300)


class ReopenIssueStep(KitCommand):
    """Open another attempt of a finished step, or add a step the issue was raised without."""

    issue: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    step: Line | None = Field(default=None, min_length=1, max_length=64)


class WaiveIssueStep(KitCommand):
    """Waive a step of the issue: it needs no work."""

    issue: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    step: Line | None = Field(default=None, min_length=1, max_length=64)
    traveler_version: int | None = None
    reason: Line = Field(min_length=1, max_length=300)


class RegisterInstrument(KitCommand):
    """Register a measuring instrument. It is never calibrated until one is recorded."""

    title: Line = Field(min_length=1, max_length=200)
    serial: Line = Field(min_length=1, max_length=64)
    instrument_kind: Line = Field(min_length=1, max_length=64)
    interval_days: int
    range_text: Line | None = Field(default=None, min_length=1, max_length=120)
    owner: Line | None = Field(default=None, min_length=1, max_length=120)


class EditInstrument(KitCommand):
    """Change fields of an instrument. A field left empty keeps its value; a new
    interval applies from the next calibration."""

    instrument: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    serial: Line | None = Field(default=None, min_length=1, max_length=64)
    instrument_kind: Line | None = Field(default=None, min_length=1, max_length=64)
    range_text: Line | None = Field(default=None, min_length=1, max_length=120)
    owner: Line | None = Field(default=None, min_length=1, max_length=120)
    interval_days: int | None = None


class RecordCalibration(KitCommand):
    """Record a calibration with its certificate: an attached PDF or image that no
    calibration in force uses. Read its name, then pass its id."""

    instrument: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    calibrated_on: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    lab: Line = Field(min_length=1, max_length=120)
    due_on: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    certificate_no: Line | None = Field(default=None, min_length=1, max_length=64)
    corrects_last: bool | None = None
    note: Line | None = Field(default=None, min_length=1, max_length=300)
    certificate: Line | None = Field(default=None, min_length=1, max_length=40)


class FailCalibration(KitCommand):
    """Record a failed calibration. An attached certificate that no calibration in
    force uses is kept with it when its id is passed."""

    instrument: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    failed_on: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    reason: Line = Field(min_length=1, max_length=300)
    certificate: Line | None = Field(default=None, min_length=1, max_length=40)
    severity: Literal["minor", "major", "critical"] | None = None


class RetireInstrument(KitCommand):
    """Retire an instrument. It takes no further change."""

    instrument: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    reason: Line = Field(min_length=1, max_length=300)


KIT = KitModule(
    name="quality",
    projector="quality_issue",
    records=(
        RecordIR(
            name="Issue",
            record_type="quality.Issue",
            table="cur_quality_issue",
            view="v_quality_issue",
            noun="issue",
            plural="issues",
            hidden=Hidden(kind="with_record", column="subject_id"),
            slug="issues",
            view_word="quality.view",
            columns=(
                ColumnIR(name="key", label="Number", source="envelope", column="key"),
                ColumnIR(name="title", label="Title", source="envelope", column="title"),
                ColumnIR(
                    name="issue_type",
                    label="Type",
                    source="typed",
                    column="issue_type",
                    kind="enum",
                ),
                ColumnIR(
                    name="issue_status",
                    label="Status",
                    source="typed",
                    column="issue_status",
                    kind="enum",
                ),
                ColumnIR(name="stage", label="Stage", source="typed", column="stage"),
                ColumnIR(
                    name="severity",
                    label="Severity",
                    source="typed",
                    column="severity",
                    kind="enum",
                ),
                ColumnIR(
                    name="category",
                    label="Category",
                    source="typed",
                    column="category",
                    kind="enum",
                ),
                ColumnIR(name="area", label="Area", source="typed", column="area"),
                ColumnIR(name="system", label="System", source="typed", column="system"),
                ColumnIR(name="due_on", label="Due", source="typed", column="due_on", kind="date"),
                ColumnIR(
                    name="owner_kind",
                    label="Owner kind",
                    source="typed",
                    column="owner_kind",
                    kind="enum",
                ),
                ColumnIR(
                    name="raised_by",
                    label="Raised by",
                    source="typed",
                    column="raised_by",
                    kind="actor",
                ),
                ColumnIR(
                    name="description", label="Description", source="envelope", column="description"
                ),
                ColumnIR(
                    name="closed_on",
                    label="Closed",
                    source="typed",
                    column="closed_on",
                    kind="date",
                ),
                ColumnIR(name="about_key", label="About", source="ref_key", column="about_id"),
                ColumnIR(name="steps_key", label="Steps", source="ref_key", column="traveler_id"),
            ),
            filters=(
                FilterIR(
                    name="issue_type",
                    label="Type",
                    kind="choice",
                    terms=(Term(source="typed", column="issue_type", op="eq"),),
                    choices=("ncr", "car", "qsr", "punch", "deficiency", "calibration"),
                ),
                FilterIR(
                    name="issue_status",
                    label="Status",
                    kind="choice",
                    terms=(Term(source="typed", column="issue_status", op="eq"),),
                    choices=("Open", "Closed", "Void"),
                ),
                FilterIR(
                    name="severity",
                    label="Severity",
                    kind="choice",
                    terms=(Term(source="typed", column="severity", op="eq"),),
                    choices=("minor", "major", "critical"),
                ),
                FilterIR(
                    name="category",
                    label="Category",
                    kind="choice",
                    terms=(Term(source="typed", column="category", op="eq"),),
                    choices=("A", "B", "C"),
                ),
                FilterIR(
                    name="about_key",
                    label="About",
                    kind="ref",
                    terms=(Term(source="typed", column="about_id", op="eq"),),
                ),
                FilterIR(
                    name="overdue",
                    label="Overdue",
                    kind="flag",
                    terms=(
                        Term(source="typed", column="issue_status", op="eq", values=("Open",)),
                        Term(source="typed", column="due_on", op="lt", today=True),
                    ),
                ),
            ),
            lists=(
                ListIR(
                    name="all",
                    label="Issues",
                    columns=(
                        "key",
                        "title",
                        "issue_status",
                        "issue_type",
                        "stage",
                        "severity",
                        "due_on",
                        "about_key",
                    ),
                    drop=("about_key", "severity", "stage", "issue_type"),
                ),
                ListIR(
                    name="open",
                    label="Open issues",
                    columns=(
                        "key",
                        "title",
                        "issue_status",
                        "issue_type",
                        "stage",
                        "severity",
                        "due_on",
                        "about_key",
                    ),
                    drop=("about_key", "severity", "stage", "issue_type"),
                    where=(Term(source="typed", column="issue_status", op="eq", values=("Open",)),),
                    order=(("due_on", "asc"), ("key", "asc")),
                ),
            ),
            detail=(
                "key",
                "title",
                "issue_type",
                "issue_status",
                "stage",
                "severity",
                "category",
                "area",
                "system",
                "due_on",
                "owner_kind",
                "raised_by",
                "description",
                "closed_on",
                "about_key",
                "steps_key",
            ),
        ),
        RecordIR(
            name="Instrument",
            record_type="quality.Instrument",
            table="cur_quality_instrument",
            view="v_quality_instrument",
            noun="instrument",
            plural="instruments",
            hidden=Hidden(
                kind="open",
                reason="company plant; all project readers read its name, owner, lab, note, reason",
            ),
            slug="instruments",
            view_word="quality.view",
            states=("Active", "Failed", "Retired"),
            closed=("Retired",),
            while_open=(
                "AcceptLink",
                "AddLink",
                "AttachFile",
                "DeclineLink",
                "FlagLink",
                "RepinLink",
                "RetractLink",
                "VerifyLink",
            ),
            columns=(
                ColumnIR(name="key", label="Number", source="envelope", column="key"),
                ColumnIR(name="title", label="Name", source="envelope", column="title"),
                ColumnIR(
                    name="instrument_kind", label="Kind", source="typed", column="instrument_kind"
                ),
                ColumnIR(name="serial", label="Serial", source="typed", column="serial"),
                ColumnIR(
                    name="state", label="State", source="envelope", column="status", kind="state"
                ),
                ColumnIR(
                    name="calibrated_on",
                    label="Calibrated",
                    source="typed",
                    column="calibrated_on",
                    kind="date",
                ),
                ColumnIR(name="due_on", label="Due", source="typed", column="due_on", kind="date"),
                ColumnIR(
                    name="failed_on",
                    label="Failed",
                    source="typed",
                    column="failed_on",
                    kind="date",
                ),
                ColumnIR(name="range_text", label="Range", source="typed", column="range_text"),
                ColumnIR(name="owner", label="Owner", source="typed", column="owner"),
                ColumnIR(
                    name="interval_days",
                    label="Interval (days)",
                    source="typed",
                    column="interval_days",
                    kind="int",
                ),
                ColumnIR(
                    name="retired_on",
                    label="Retired",
                    source="typed",
                    column="retired_on",
                    kind="date",
                ),
            ),
            filters=(
                FilterIR(
                    name="state",
                    label="State",
                    kind="choice",
                    terms=(Term(source="envelope", column="status", op="eq"),),
                    choices=("Active", "Failed", "Retired"),
                ),
                FilterIR(
                    name="instrument_kind",
                    label="Kind",
                    kind="choice",
                    terms=(Term(source="typed", column="instrument_kind", op="eq"),),
                ),
                FilterIR(
                    name="overdue",
                    label="Overdue",
                    kind="flag",
                    terms=(
                        Term(source="envelope", column="status", op="eq", values=("Active",)),
                        Term(source="typed", column="due_on", op="lt", today=True),
                    ),
                ),
                FilterIR(
                    name="never",
                    label="Never calibrated",
                    kind="flag",
                    terms=(
                        Term(source="envelope", column="status", op="eq", values=("Active",)),
                        Term(source="typed", column="due_on", op="null"),
                    ),
                ),
            ),
            lists=(
                ListIR(
                    name="all",
                    label="Instruments",
                    columns=("key", "title", "instrument_kind", "serial", "state", "due_on"),
                    drop=("instrument_kind", "serial"),
                ),
                ListIR(
                    name="due",
                    label="Due or overdue",
                    columns=("key", "title", "instrument_kind", "serial", "state", "due_on"),
                    drop=("instrument_kind", "serial"),
                    where=(
                        Term(source="envelope", column="status", op="eq", values=("Active",)),
                        Term(source="typed", column="due_on", op="lte", today=True),
                    ),
                    order=(("due_on", "asc"), ("key", "asc")),
                ),
            ),
            detail=(
                "key",
                "title",
                "instrument_kind",
                "serial",
                "state",
                "calibrated_on",
                "due_on",
                "failed_on",
                "range_text",
                "owner",
                "interval_days",
                "retired_on",
            ),
            children=(
                ChildIR(
                    name="history",
                    label="History",
                    table="cur_quality_calibration",
                    parent_column="instrument_id",
                    columns=(
                        ColumnIR(
                            name="entry", label="Entry", source="typed", column="entry", kind="enum"
                        ),
                        ColumnIR(
                            name="on_date",
                            label="Date",
                            source="typed",
                            column="on_date",
                            kind="date",
                        ),
                        ColumnIR(
                            name="due_on", label="Due", source="typed", column="due_on", kind="date"
                        ),
                        ColumnIR(name="lab", label="Lab", source="typed", column="lab"),
                        ColumnIR(
                            name="certificate_no",
                            label="Certificate number",
                            source="typed",
                            column="certificate_no",
                        ),
                        ColumnIR(
                            name="certificate_name",
                            label="Certificate",
                            source="typed",
                            column="certificate_name",
                        ),
                        ColumnIR(
                            name="replaced",
                            label="Replaced",
                            source="typed",
                            column="replaced",
                            kind="bool",
                        ),
                        ColumnIR(name="note", label="Note", source="typed", column="note"),
                    ),
                    order=("seq",),
                ),
            ),
        ),
    ),
    events=(
        EventIR(
            event_type="Instrument.Registered",
            ops=(
                RowOp(
                    op="insert",
                    table="cur_quality_instrument",
                    key=(),
                    set=(
                        ("id", Value(source="stream")),
                        ("scope", Value(source="scope")),
                        ("serial", Value(source="payload", name="serial", required=True)),
                        (
                            "instrument_kind",
                            Value(source="payload", name="instrument_kind", required=True),
                        ),
                        ("range_text", Value(source="payload", name="range_text")),
                        ("owner", Value(source="payload", name="owner")),
                        (
                            "interval_days",
                            Value(source="payload", name="interval_days", required=True),
                        ),
                    ),
                ),
            ),
        ),
        EventIR(
            event_type="Instrument.Edited",
            ops=(
                RowOp(
                    op="update",
                    table="cur_quality_instrument",
                    key=(("id", Value(source="stream")),),
                    set=(
                        ("serial", Value(source="payload", name="serial")),
                        ("instrument_kind", Value(source="payload", name="instrument_kind")),
                        ("range_text", Value(source="payload", name="range_text")),
                        ("owner", Value(source="payload", name="owner")),
                        ("interval_days", Value(source="payload", name="interval_days")),
                    ),
                    keep_if_null=(
                        "serial",
                        "instrument_kind",
                        "range_text",
                        "owner",
                        "interval_days",
                    ),
                ),
            ),
        ),
        EventIR(
            event_type="Instrument.Calibrated",
            ops=(),
            custom=True,
            tables=("cur_quality_instrument", "cur_quality_calibration"),
        ),
        EventIR(
            event_type="Instrument.CalibrationFailed",
            ops=(),
            custom=True,
            tables=("cur_quality_instrument", "cur_quality_calibration"),
        ),
        EventIR(
            event_type="Instrument.Retired",
            ops=(
                RowOp(
                    op="update",
                    table="cur_quality_instrument",
                    key=(("id", Value(source="stream")),),
                    set=(
                        ("retired_on", Value(source="payload", name="retired_on", required=True)),
                    ),
                ),
            ),
        ),
        EventIR(
            event_type="Issue.Raised",
            ops=(
                RowOp(
                    op="insert",
                    table="cur_quality_issue",
                    key=(),
                    set=(
                        ("id", Value(source="stream")),
                        ("scope", Value(source="scope")),
                        ("issue_type", Value(source="payload", name="issue_type", required=True)),
                        ("subject_id", Value(source="payload", name="subject_id")),
                        ("about_id", Value(source="payload", name="about_id")),
                        ("severity", Value(source="payload", name="severity")),
                        ("category", Value(source="payload", name="category")),
                        ("area", Value(source="payload", name="area")),
                        ("system", Value(source="payload", name="system")),
                        ("owner_kind", Value(source="payload", name="owner_kind")),
                        ("owner_ref", Value(source="payload", name="owner_ref")),
                        ("due_on", Value(source="payload", name="due_on")),
                        ("raised_by", Value(source="actor")),
                        ("issue_status", Value(source="const", const="Open")),
                    ),
                ),
            ),
        ),
        EventIR(
            event_type="Issue.Edited",
            ops=(
                RowOp(
                    op="update",
                    table="cur_quality_issue",
                    key=(("id", Value(source="stream")),),
                    set=(
                        ("severity", Value(source="change", name="severity")),
                        ("category", Value(source="change", name="category")),
                        ("area", Value(source="change", name="area")),
                        ("system", Value(source="change", name="system")),
                        ("owner_kind", Value(source="change", name="owner_kind")),
                        ("owner_ref", Value(source="change", name="owner_ref")),
                        ("due_on", Value(source="change", name="due_on")),
                    ),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Issue.Voided",
            ops=(
                RowOp(
                    op="update",
                    table="cur_quality_issue",
                    key=(("id", Value(source="stream")),),
                    set=(("issue_status", Value(source="const", const="Void")),),
                ),
            ),
        ),
    ),
    commands=(
        CommandIR(
            name="RaiseIssue",
            kind="custom",
            record="Issue",
            word="quality.issue.raise",
            label="Raise an issue",
            doc=RaiseIssue.__doc__ or "",
            inputs=(
                InputIR(
                    name="issue_type",
                    label="Type",
                    kind="choice",
                    required=True,
                    choices=("ncr", "car", "qsr", "deficiency", "calibration"),
                ),
                InputIR(name="title", label="Title", kind="line", required=True, max_length=200),
                InputIR(name="description", label="Description", kind="text", max_length=1000),
                InputIR(
                    name="about_id",
                    label="Raised against",
                    kind="record",
                    record_types=(
                        "awp.CWP",
                        "awp.IWP",
                        "awp.ScopeItem",
                        "quality.Inspection",
                        "quality.Issue",
                        "engineering.Tag",
                        "documents.Document",
                        "materials.StockLot",
                        "materials.Receipt",
                        "route.Traveler",
                        "quality.Instrument",
                    ),
                ),
                InputIR(
                    name="severity",
                    label="Severity",
                    kind="choice",
                    choices=("minor", "major", "critical"),
                ),
                InputIR(name="category", label="Category", kind="choice", choices=("A", "B", "C")),
                InputIR(name="area", label="Area", kind="line", max_length=64),
                InputIR(name="system", label="System", kind="line", max_length=64),
                InputIR(
                    name="owner_kind",
                    label="Owner kind",
                    kind="choice",
                    choices=("person", "party"),
                ),
                InputIR(
                    name="owner_ref",
                    label="Owner (account or party id)",
                    kind="line",
                    max_length=40,
                ),
                InputIR(name="due_on", label="Due", kind="date"),
            ),
            event="Issue.Raised",
            delegation="eligible",
            propose_tool="propose_issue",
        ),
        CommandIR(
            name="EditIssue",
            kind="custom",
            record="Issue",
            word="quality.issue.edit",
            label="Edit",
            doc=EditIssue.__doc__ or "",
            inputs=(
                InputIR(name="title", label="Title", kind="line", max_length=200),
                InputIR(name="description", label="Description", kind="text", max_length=1000),
                InputIR(
                    name="severity",
                    label="Severity",
                    kind="choice",
                    choices=("minor", "major", "critical"),
                ),
                InputIR(name="category", label="Category", kind="choice", choices=("A", "B", "C")),
                InputIR(name="area", label="Area", kind="line", max_length=64),
                InputIR(name="system", label="System", kind="line", max_length=64),
                InputIR(
                    name="owner_kind",
                    label="Owner kind",
                    kind="choice",
                    choices=("person", "party"),
                ),
                InputIR(
                    name="owner_ref",
                    label="Owner (account or party id)",
                    kind="line",
                    max_length=40,
                ),
                InputIR(name="due_on", label="Due", kind="date"),
            ),
            target="issue",
            event="Issue.Edited",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="VoidIssue",
            kind="custom",
            record="Issue",
            word="quality.issue.void",
            label="Void",
            doc=VoidIssue.__doc__ or "",
            inputs=(
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=300),
            ),
            target="issue",
            event="Issue.Voided",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="RecordIssueStep",
            kind="custom",
            record="Issue",
            word="quality.issue.edit",
            label="Record step",
            doc=RecordIssueStep.__doc__ or "",
            inputs=(
                InputIR(
                    name="step",
                    label="Step",
                    kind="line",
                    max_length=64,
                    help="the step key, as the offer lists it; it is never guessed",
                ),
                InputIR(
                    name="quantity",
                    label="Quantity",
                    kind="line",
                    max_length=16,
                    pattern="^[0-9]{1,12}(\\.[0-9]{1,3})?$",
                ),
                InputIR(
                    name="traveler_version",
                    label="Traveler version",
                    kind="int",
                    help="the version that what you read was at",
                ),
            ),
            target="issue",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="SignIssueStep",
            kind="custom",
            record="Issue",
            word="quality.issue.edit",
            label="Sign step",
            doc=SignIssueStep.__doc__ or "",
            inputs=(
                InputIR(
                    name="step",
                    label="Step",
                    kind="line",
                    max_length=64,
                    help="the step key, as the offer lists it; it is never guessed",
                ),
                InputIR(
                    name="traveler_version",
                    label="Traveler version",
                    kind="int",
                    help="the version that what you read was at",
                ),
            ),
            target="issue",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="RefuseIssueStep",
            kind="custom",
            record="Issue",
            word="quality.issue.edit",
            label="Refuse step",
            doc=RefuseIssueStep.__doc__ or "",
            inputs=(
                InputIR(
                    name="step",
                    label="Step",
                    kind="line",
                    max_length=64,
                    help="the step key, as the offer lists it; it is never guessed",
                ),
                InputIR(
                    name="traveler_version",
                    label="Traveler version",
                    kind="int",
                    help="the version that what you read was at",
                ),
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=300),
            ),
            target="issue",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="ReopenIssueStep",
            kind="custom",
            record="Issue",
            word="quality.issue.edit",
            label="Reopen step",
            doc=ReopenIssueStep.__doc__ or "",
            inputs=(
                InputIR(
                    name="step",
                    label="Step",
                    kind="line",
                    max_length=64,
                    help="the step key, as the offer lists it; it is never guessed",
                ),
            ),
            target="issue",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="WaiveIssueStep",
            kind="custom",
            record="Issue",
            word="quality.issue.edit",
            label="Waive step",
            doc=WaiveIssueStep.__doc__ or "",
            inputs=(
                InputIR(
                    name="step",
                    label="Step",
                    kind="line",
                    max_length=64,
                    help="the step key, as the offer lists it; it is never guessed",
                ),
                InputIR(
                    name="traveler_version",
                    label="Traveler version",
                    kind="int",
                    help="the version that what you read was at",
                ),
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=300),
            ),
            target="issue",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="RegisterInstrument",
            kind="create",
            record="Instrument",
            word="quality.instrument.edit",
            label="Register an instrument",
            doc=RegisterInstrument.__doc__ or "",
            inputs=(
                InputIR(name="title", label="Name", kind="line", required=True, max_length=200),
                InputIR(name="serial", label="Serial", kind="line", required=True, max_length=64),
                InputIR(
                    name="instrument_kind", label="Kind", kind="line", required=True, max_length=64
                ),
                InputIR(name="interval_days", label="Interval (days)", kind="int", required=True),
                InputIR(name="range_text", label="Range", kind="line", max_length=120),
                InputIR(name="owner", label="Owner", kind="line", max_length=120),
            ),
            event="Instrument.Registered",
            payload=("serial", "instrument_kind", "range_text", "owner", "interval_days"),
            title="title",
            hooks=("check",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="EditInstrument",
            kind="act",
            record="Instrument",
            word="quality.instrument.edit",
            label="Edit",
            doc=EditInstrument.__doc__ or "",
            inputs=(
                InputIR(name="serial", label="Serial", kind="line", max_length=64),
                InputIR(name="instrument_kind", label="Kind", kind="line", max_length=64),
                InputIR(name="range_text", label="Range", kind="line", max_length=120),
                InputIR(name="owner", label="Owner", kind="line", max_length=120),
                InputIR(name="interval_days", label="Interval (days)", kind="int"),
            ),
            target="instrument",
            states=("Active", "Failed"),
            event="Instrument.Edited",
            payload=("serial", "instrument_kind", "range_text", "owner", "interval_days"),
            hooks=("check",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="RecordCalibration",
            kind="act",
            record="Instrument",
            word="quality.instrument.calibrate",
            label="Record calibration",
            doc=RecordCalibration.__doc__ or "",
            inputs=(
                InputIR(name="calibrated_on", label="Calibrated on", kind="date", required=True),
                InputIR(
                    name="lab",
                    label="Lab",
                    kind="line",
                    required=True,
                    max_length=120,
                    help="every reader of the project sees this",
                ),
                InputIR(
                    name="due_on",
                    label="Due",
                    kind="date",
                    help="empty: the date plus the interval; it may only be sooner",
                ),
                InputIR(
                    name="certificate_no", label="Certificate number", kind="line", max_length=64
                ),
                InputIR(name="corrects_last", label="Corrects the last calibration", kind="bool"),
                InputIR(
                    name="note",
                    label="Note",
                    kind="line",
                    max_length=300,
                    help="every reader of the project sees this",
                ),
                InputIR(
                    name="certificate",
                    label="Certificate file",
                    kind="line",
                    max_length=40,
                    help="the file id, as the offer or the refusal gives it",
                ),
            ),
            target="instrument",
            states=("Active", "Failed"),
            transitions=(("Failed", "recalibrate"),),
            event="Instrument.Calibrated",
            payload=("calibrated_on", "lab", "certificate_no", "corrects_last", "note"),
            computed=("due_on", "interval_days", "certificate_file_id", "certificate_name", "at"),
            hooks=("prepare",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="FailCalibration",
            kind="act",
            record="Instrument",
            word="quality.instrument.fail",
            label="Fail calibration",
            doc=FailCalibration.__doc__ or "",
            inputs=(
                InputIR(name="failed_on", label="Failed on", kind="date", required=True),
                InputIR(
                    name="reason",
                    label="Reason",
                    kind="line",
                    required=True,
                    max_length=300,
                    help="every reader of the project sees this",
                ),
                InputIR(
                    name="certificate",
                    label="Certificate file",
                    kind="line",
                    max_length=40,
                    help="the file id, as the offer lists it",
                ),
                InputIR(
                    name="severity",
                    label="Severity of the issue",
                    kind="choice",
                    choices=("minor", "major", "critical"),
                ),
            ),
            target="instrument",
            states=("Active",),
            transitions=(("Active", "fail"),),
            event="Instrument.CalibrationFailed",
            payload=("failed_on", "reason"),
            computed=("certificate_file_id", "certificate_name", "at", "severity", "issue_id"),
            hooks=("prepare",),
            delegation="excluded:reserved",
            confirm="Record a failed calibration? It is Failed until calibrated again.",
        ),
        CommandIR(
            name="RetireInstrument",
            kind="act",
            record="Instrument",
            word="quality.instrument.fail",
            label="Retire",
            doc=RetireInstrument.__doc__ or "",
            inputs=(
                InputIR(
                    name="reason",
                    label="Reason",
                    kind="line",
                    required=True,
                    max_length=300,
                    help="every reader of the project sees this",
                ),
            ),
            target="instrument",
            states=("Active", "Failed"),
            transitions=(("Active", "retire"), ("Failed", "retire")),
            event="Instrument.Retired",
            payload=("reason",),
            computed=("retired_on",),
            hooks=("prepare",),
            delegation="excluded:reserved",
        ),
    ),
)

MODELS = (
    RaiseIssue,
    EditIssue,
    VoidIssue,
    RecordIssueStep,
    SignIssueStep,
    RefuseIssueStep,
    ReopenIssueStep,
    WaiveIssueStep,
    RegisterInstrument,
    EditInstrument,
    RecordCalibration,
    FailCalibration,
    RetireInstrument,
)
