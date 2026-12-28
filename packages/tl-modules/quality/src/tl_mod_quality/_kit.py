"""Generated from schema/modules/quality/kit.yaml by `just gen`. Do not edit by hand."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from tl_core.kit.fields import Block, KitCommand, Line, RecordId
from tl_schema.kit.ir import (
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
    ),
    events=(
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
)
