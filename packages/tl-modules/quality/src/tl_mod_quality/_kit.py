"""Generated from schema/modules/quality/kit.yaml by `just gen`. Do not edit by hand."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from tl_core.kit.fields import Block, KitCommand, Line, RecordId
from tl_schema.kit.ir import CommandIR, EventIR, Hidden, InputIR, KitModule, RecordIR, RowOp, Value


class RaiseIssue(KitCommand):
    """Raise an issue and start the traveler of its type."""

    issue_type: Literal["ncr", "car", "qsr", "deficiency", "calibration"]
    title: Line = Field(min_length=1, max_length=200)
    description: Block | None = Field(default=None, min_length=1, max_length=1000)
    about_id: Line | None = Field(default=None, min_length=1, max_length=40)
    severity: Literal["minor", "major", "critical"] | None = None
    category: Literal["A", "B", "C"] | None = None
    area: Line | None = Field(default=None, min_length=1, max_length=64)
    system: Line | None = Field(default=None, min_length=1, max_length=64)
    owner_kind: Literal["person", "party"] | None = None
    owner_ref: Line | None = Field(default=None, min_length=1, max_length=40)
    due_on: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class EditIssue(KitCommand):
    """Change fields of an open issue."""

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
                        ("raised_by", Value(source="payload", name="raised_by", required=True)),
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
                InputIR(name="about_id", label="Raised against", kind="line", max_length=40),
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
                InputIR(name="owner_ref", label="Owner", kind="line", max_length=40),
                InputIR(name="due_on", label="Due", kind="date"),
            ),
            event="Issue.Raised",
            delegation="excluded:reserved",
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
                InputIR(name="owner_ref", label="Owner", kind="line", max_length=40),
                InputIR(name="due_on", label="Due", kind="date"),
            ),
            target="issue",
            event="Issue.Edited",
            delegation="excluded:reserved",
        ),
    ),
)

MODELS = (RaiseIssue, EditIssue)
