"""Generated from schema/modules/assign/kit.yaml by `just gen`. Do not edit by hand."""

from __future__ import annotations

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


class FormCrew(KitCommand):
    """Form a crew with its members and its foreman."""

    name: Line = Field(min_length=1, max_length=80)
    trade: Line | None = Field(default=None, min_length=1, max_length=40)
    members: Block = Field(min_length=1, max_length=4000)
    foreman: Line = Field(min_length=1, max_length=80)
    from_day: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class AddCrewMember(KitCommand):
    """Add a person to the crew from a day."""

    crew: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    member: Line = Field(min_length=1, max_length=80)
    from_day: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class EndCrewMember(KitCommand):
    """End a person's time in the crew; the day is the last one they are in it."""

    crew: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    member: Line = Field(min_length=1, max_length=80)
    to_day: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class SetForeman(KitCommand):
    """Make a member the foreman from a day. A foreman set for that day or later is dropped."""

    crew: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    member: Line = Field(min_length=1, max_length=80)
    from_day: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class DisbandCrew(KitCommand):
    """Disband the crew: every span ends today."""

    crew: RecordId
    expected_version: int | None = Field(default=None, ge=1)


KIT = KitModule(
    name="assign",
    projector="assign_crew",
    records=(
        RecordIR(
            name="Crew",
            record_type="assign.Crew",
            table="cur_assign_crew",
            view="v_assign_crew",
            noun="crew",
            plural="crews",
            hidden=Hidden(
                kind="open",
                reason="a crew names no subject and is at the lowest class (ADR-0070 d1)",
            ),
            slug="crews",
            view_word="assign.view",
            agent_read=True,
            states=("Active", "Disbanded"),
            closed=("Disbanded",),
            columns=(
                ColumnIR(name="key", label="Number", source="envelope", column="key"),
                ColumnIR(name="title", label="Name", source="envelope", column="title"),
                ColumnIR(name="trade", label="Trade", source="typed", column="trade"),
                ColumnIR(
                    name="state", label="State", source="envelope", column="status", kind="state"
                ),
            ),
            filters=(
                FilterIR(
                    name="state",
                    label="State",
                    kind="choice",
                    terms=(Term(source="envelope", column="status", op="eq"),),
                    choices=("Active", "Disbanded"),
                ),
            ),
            lists=(
                ListIR(
                    name="all",
                    label="Crews",
                    columns=("key", "title", "trade", "state"),
                    drop=("trade",),
                ),
            ),
            detail=("key", "title", "trade", "state"),
            children=(
                ChildIR(
                    name="members",
                    label="Members",
                    table="cur_assign_crew_member",
                    parent_column="crew_id",
                    columns=(
                        ColumnIR(name="account", label="Member", source="typed", column="account"),
                        ColumnIR(
                            name="from_day",
                            label="From",
                            source="typed",
                            column="from_day",
                            kind="date",
                        ),
                        ColumnIR(
                            name="to_day", label="To", source="typed", column="to_day", kind="date"
                        ),
                    ),
                    order=("from_day", "account"),
                ),
                ChildIR(
                    name="foremen",
                    label="Foreman",
                    table="cur_assign_crew_foreman",
                    parent_column="crew_id",
                    columns=(
                        ColumnIR(name="account", label="Foreman", source="typed", column="account"),
                        ColumnIR(
                            name="from_day",
                            label="From",
                            source="typed",
                            column="from_day",
                            kind="date",
                        ),
                        ColumnIR(
                            name="to_day", label="To", source="typed", column="to_day", kind="date"
                        ),
                    ),
                    order=("from_day",),
                ),
            ),
            export="none",
        ),
    ),
    events=(
        EventIR(
            event_type="Crew.Formed",
            ops=(
                RowOp(
                    op="insert",
                    table="cur_assign_crew",
                    key=(),
                    set=(
                        ("id", Value(source="stream")),
                        ("scope", Value(source="scope")),
                        ("trade", Value(source="payload", name="trade")),
                    ),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Crew.MemberAdded",
            ops=(),
            custom=True,
            tables=("cur_assign_crew_member",),
            feed_policy="none",
        ),
        EventIR(
            event_type="Crew.MemberEnded",
            ops=(),
            custom=True,
            tables=("cur_assign_crew_member",),
            feed_policy="none",
        ),
        EventIR(
            event_type="Crew.ForemanSet",
            ops=(),
            custom=True,
            tables=("cur_assign_crew_foreman",),
            feed_policy="none",
        ),
        EventIR(
            event_type="Crew.Disbanded",
            ops=(),
            custom=True,
            tables=("cur_assign_crew_member", "cur_assign_crew_foreman"),
            feed_policy="none",
        ),
    ),
    commands=(
        CommandIR(
            name="FormCrew",
            kind="create",
            record="Crew",
            word="assign.crew.manage",
            label="Form a crew",
            doc=FormCrew.__doc__ or "",
            inputs=(
                InputIR(name="name", label="Name", kind="line", required=True, max_length=80),
                InputIR(name="trade", label="Trade", kind="line", max_length=40),
                InputIR(
                    name="members",
                    label="Members",
                    kind="text",
                    required=True,
                    max_length=4000,
                    help="user:<name>, one per line or comma separated",
                ),
                InputIR(
                    name="foreman",
                    label="Foreman",
                    kind="line",
                    required=True,
                    max_length=80,
                    help="user:<name>, one of the members",
                ),
                InputIR(
                    name="from_day",
                    label="From",
                    kind="date",
                    help="the first day; today when empty",
                ),
            ),
            event="Crew.Formed",
            payload=("name", "trade"),
            computed=("from_day",),
            title="name",
            hooks=("prepare",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="AddCrewMember",
            kind="act",
            record="Crew",
            word="assign.crew.manage",
            label="Add a member",
            doc=AddCrewMember.__doc__ or "",
            inputs=(
                InputIR(
                    name="member",
                    label="Member",
                    kind="line",
                    required=True,
                    max_length=80,
                    help="user:<name>",
                ),
                InputIR(
                    name="from_day",
                    label="From",
                    kind="date",
                    help="the first day; today when empty",
                ),
            ),
            target="crew",
            states=("Active",),
            event="Crew.MemberAdded",
            computed=("account_id", "from_day"),
            hooks=("prepare",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="EndCrewMember",
            kind="act",
            record="Crew",
            word="assign.crew.manage",
            label="End a member",
            doc=EndCrewMember.__doc__ or "",
            inputs=(
                InputIR(
                    name="member",
                    label="Member",
                    kind="line",
                    required=True,
                    max_length=80,
                    help="user:<name>",
                ),
                InputIR(
                    name="to_day",
                    label="Last day",
                    kind="date",
                    help="the last day in the crew; today when empty",
                ),
            ),
            target="crew",
            states=("Active",),
            event="Crew.MemberEnded",
            computed=("account_id", "to_day"),
            hooks=("prepare",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="SetForeman",
            kind="act",
            record="Crew",
            word="assign.crew.manage",
            label="Set the foreman",
            doc=SetForeman.__doc__ or "",
            inputs=(
                InputIR(
                    name="member",
                    label="Member",
                    kind="line",
                    required=True,
                    max_length=80,
                    help="user:<name>",
                ),
                InputIR(
                    name="from_day",
                    label="From",
                    kind="date",
                    help="the first day; today when empty",
                ),
            ),
            target="crew",
            states=("Active",),
            event="Crew.ForemanSet",
            computed=("account_id", "from_day"),
            hooks=("prepare",),
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="DisbandCrew",
            kind="act",
            record="Crew",
            word="assign.crew.manage",
            label="Disband",
            doc=DisbandCrew.__doc__ or "",
            inputs=(),
            target="crew",
            states=("Active",),
            transitions=(("Active", "disband"),),
            event="Crew.Disbanded",
            computed=("to_day",),
            hooks=("prepare",),
            delegation="excluded:reserved",
            confirm="Disband this crew?",
        ),
    ),
)

MODELS = (FormCrew, AddCrewMember, EndCrewMember, SetForeman, DisbandCrew)
