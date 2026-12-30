"""Generated from schema/modules/techreg/kit.yaml by `just gen`. Do not edit by hand."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field
from tl_core.kit.fields import KitCommand, Line, RecordId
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


class CreateItem(KitCommand):
    """Create one register item (a field-added one when its type numbers its own items)."""

    item_type: Line = Field(
        min_length=1, max_length=65, pattern=r"^[a-z][a-z0-9_-]{0,31}\.[a-z][a-z0-9_-]{0,31}$"
    )
    pack: Line = Field(min_length=1, max_length=80)
    parent_id: RecordId | None = None
    key: Line | None = Field(default=None, min_length=1, max_length=64)
    local_no: Line | None = Field(default=None, min_length=1, max_length=64)
    revision: Line | None = Field(default=None, min_length=1, max_length=16)
    source_ref: Line | None = Field(default=None, min_length=1, max_length=120)
    scope_item: Line | None = Field(default=None, min_length=1, max_length=64)
    values: dict[str, Any] | None = None
    credit_qty: Line | None = Field(
        default=None, min_length=1, max_length=19, pattern=r"^[0-9]{1,12}(\.[0-9]{1,6})?$"
    )
    credit_unit: Line | None = Field(default=None, min_length=1, max_length=16)


class SetItemClass(KitCommand):
    """Set the class of one item and of every item under it."""

    item: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    item_class: Literal["internal", "restricted"]
    reason: Line = Field(min_length=1, max_length=500)


class ReviseRegisterItem(KitCommand):
    """Revise one item: its design revision label and what changed with it."""

    item: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    revision: Line = Field(min_length=1, max_length=16)
    source_ref: Line | None = Field(default=None, min_length=1, max_length=120)
    local_no: Line | None = Field(default=None, min_length=1, max_length=64)
    credit_qty: Line | None = Field(
        default=None, min_length=1, max_length=19, pattern=r"^[0-9]{1,12}(\.[0-9]{1,6})?$"
    )
    values: dict[str, Any] | None = None


class SupersedeItem(KitCommand):
    """Replace one item by a new one; the old item becomes Superseded."""

    item: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    key: Line | None = Field(default=None, min_length=1, max_length=64)
    reason: Line = Field(min_length=1, max_length=500)
    local_no: Line | None = Field(default=None, min_length=1, max_length=64)
    revision: Line | None = Field(default=None, min_length=1, max_length=16)
    parent_id: RecordId | None = None
    values: dict[str, Any] | None = None


class VoidItem(KitCommand):
    """Void one item. Items under it stay where they are."""

    item: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    reason: Line = Field(min_length=1, max_length=500)


class ApplyRegisterImport(KitCommand):
    """Apply a register file: the rows are planned again under the applier."""

    pack: Line = Field(min_length=1, max_length=80)
    mapping: dict[str, Any]
    rows: dict[str, Any]
    plan_digest: Line = Field(min_length=1, max_length=64)
    skip_invalid: bool | None = None
    run: Line = Field(min_length=1, max_length=64)


class CreateTravelers(KitCommand):
    """Create a traveler for an item and for every item under it that needs one."""

    under: RecordId


KIT = KitModule(
    name="techreg",
    projector="techreg_item",
    records=(
        RecordIR(
            name="Item",
            record_type="techreg.Item",
            table="cur_techreg_item",
            view="v_techreg_item",
            noun="item",
            plural="technical items",
            hidden=Hidden(kind="own_class", column="class"),
            slug="technical-items",
            view_word="techreg.view",
            states=("Active", "Superseded", "Void"),
            while_open=("SetPsetValues",),
            columns=(
                ColumnIR(name="key", label="Key", source="envelope", column="key"),
                ColumnIR(name="item_type", label="Type", source="typed", column="item_type"),
                ColumnIR(
                    name="state", label="State", source="envelope", column="status", kind="state"
                ),
                ColumnIR(name="revision", label="Revision", source="typed", column="revision"),
                ColumnIR(name="parent_key", label="Parent", source="ref_key", column="parent_id"),
                ColumnIR(
                    name="credit_qty", label="Credit quantity", source="typed", column="credit_qty"
                ),
                ColumnIR(
                    name="credit_unit", label="Credit unit", source="typed", column="credit_unit"
                ),
                ColumnIR(
                    name="item_class", label="Class", source="typed", column="class", kind="enum"
                ),
                ColumnIR(name="local_no", label="Local number", source="typed", column="local_no"),
                ColumnIR(name="pack", label="Pack", source="typed", column="pack"),
                ColumnIR(name="source_ref", label="Source", source="typed", column="source_ref"),
                ColumnIR(
                    name="reconfig_due",
                    label="Reconfiguration due",
                    source="typed",
                    column="reconfig_due",
                    kind="bool",
                ),
                ColumnIR(
                    name="superseded_by_key",
                    label="Superseded by",
                    source="ref_key",
                    column="superseded_by",
                ),
            ),
            filters=(
                FilterIR(
                    name="item_type",
                    label="Type",
                    kind="choice",
                    terms=(Term(source="typed", column="item_type", op="eq"),),
                ),
                FilterIR(
                    name="state",
                    label="State",
                    kind="choice",
                    terms=(Term(source="envelope", column="status", op="eq"),),
                    choices=("Active", "Superseded", "Void"),
                ),
                FilterIR(
                    name="revision",
                    label="Revision",
                    kind="choice",
                    terms=(Term(source="typed", column="revision", op="eq"),),
                ),
                FilterIR(
                    name="parent_key",
                    label="Parent",
                    kind="ref",
                    terms=(Term(source="typed", column="parent_id", op="eq"),),
                ),
            ),
            lists=(
                ListIR(
                    name="all",
                    label="Technical register",
                    columns=(
                        "key",
                        "item_type",
                        "state",
                        "revision",
                        "parent_key",
                        "credit_qty",
                        "credit_unit",
                    ),
                    drop=("credit_unit", "credit_qty", "parent_key"),
                ),
                ListIR(
                    name="reconfiguration",
                    label="Reconfiguration due",
                    columns=("key", "item_type", "state", "revision", "parent_key"),
                    drop=("parent_key", "revision"),
                    where=(Term(source="typed", column="reconfig_due", op="eq", values=(True,)),),
                ),
            ),
            detail=(
                "item_type",
                "revision",
                "parent_key",
                "local_no",
                "item_class",
                "reconfig_due",
                "superseded_by_key",
                "credit_qty",
                "credit_unit",
                "pack",
                "source_ref",
            ),
            sections=(
                (
                    "Item",
                    (
                        "item_type",
                        "revision",
                        "parent_key",
                        "local_no",
                        "item_class",
                        "reconfig_due",
                        "superseded_by_key",
                    ),
                ),
                ("Credit", ("credit_qty", "credit_unit")),
                ("Source", ("pack", "source_ref")),
            ),
            children=(
                ChildIR(
                    name="items",
                    label="Items",
                    table="cur_techreg_item",
                    parent_column="parent_id",
                    columns=(
                        ColumnIR(name="key", label="Key", source="envelope", column="key"),
                        ColumnIR(
                            name="item_type", label="Type", source="typed", column="item_type"
                        ),
                        ColumnIR(
                            name="revision", label="Revision", source="typed", column="revision"
                        ),
                        ColumnIR(
                            name="state",
                            label="State",
                            source="envelope",
                            column="status",
                            kind="state",
                        ),
                    ),
                    order=("key",),
                    record="Item",
                ),
                ChildIR(
                    name="samples",
                    label="Samples",
                    table="cur_techreg_sample",
                    parent_column="item_id",
                    columns=(
                        ColumnIR(
                            name="exam", label="Exam", source="typed", column="exam", kind="enum"
                        ),
                        ColumnIR(name="lot", label="Lot", source="typed", column="lot"),
                        ColumnIR(
                            name="reason",
                            label="Reason",
                            source="typed",
                            column="reason",
                            kind="enum",
                        ),
                    ),
                    order=("exam",),
                ),
            ),
            export="cli",
            export_word="techreg.export",
        ),
    ),
    events=(
        EventIR(
            event_type="Item.Created",
            ops=(
                RowOp(
                    op="insert",
                    table="cur_techreg_item",
                    key=(),
                    set=(
                        ("id", Value(source="stream")),
                        ("scope", Value(source="scope")),
                        ("item_type", Value(source="payload", name="item_type", required=True)),
                        ("pack", Value(source="payload", name="pack", required=True)),
                        ("item_key", Value(source="payload", name="key", required=True)),
                        ("local_no", Value(source="payload", name="local_no")),
                        ("parent_id", Value(source="payload", name="parent_id")),
                        ("tag_id", Value(source="payload", name="tag_id")),
                        ("revision", Value(source="payload", name="revision")),
                        ("source_ref", Value(source="payload", name="source_ref")),
                        ("credit_qty", Value(source="payload", name="credit_qty")),
                        ("credit_unit", Value(source="payload", name="credit_unit")),
                        ("class", Value(source="payload", name="class")),
                        ("key_status", Value(source="payload", name="key_status", default="ok")),
                        ("pattern_code", Value(source="payload", name="pattern_code")),
                        ("origin", Value(source="payload", name="origin", required=True)),
                        ("reconfig_due", Value(source="const", const=False)),
                    ),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Item.Revised",
            ops=(
                RowOp(
                    op="update",
                    table="cur_techreg_item",
                    key=(("id", Value(source="stream")),),
                    set=(
                        ("revision", Value(source="payload", name="revision", required=True)),
                        ("source_ref", Value(source="payload", name="source_ref")),
                        ("local_no", Value(source="change", name="local_no")),
                        ("tag_id", Value(source="change", name="tag_id")),
                        ("credit_qty", Value(source="change", name="credit_qty")),
                        ("credit_unit", Value(source="change", name="credit_unit")),
                        ("key_status", Value(source="change", name="key_status")),
                        ("pattern_code", Value(source="change", name="pattern_code")),
                    ),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Item.Superseded",
            ops=(
                RowOp(
                    op="update",
                    table="cur_techreg_item",
                    key=(("id", Value(source="stream")),),
                    set=(
                        (
                            "superseded_by",
                            Value(source="payload", name="by_item_id", required=True),
                        ),
                    ),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Item.Voided",
            ops=(
                RowOp(op="update", table="cur_techreg_item", key=(("id", Value(source="stream")),)),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Item.ReconfigFlagged",
            ops=(
                RowOp(
                    op="update",
                    table="cur_techreg_item",
                    key=(("id", Value(source="stream")),),
                    set=(("reconfig_due", Value(source="const", const=True)),),
                ),
            ),
            feed_policy="none",
        ),
        EventIR(
            event_type="Item.ClassSet",
            ops=(),
            custom=True,
            tables=("cur_techreg_item",),
            feed_policy="none",
        ),
        EventIR(
            event_type="Item.SampleSelected",
            ops=(),
            custom=True,
            tables=("cur_techreg_sample",),
            feed_policy="none",
        ),
    ),
    commands=(
        CommandIR(
            name="CreateItem",
            kind="custom",
            record="Item",
            word="techreg.item.create",
            label="Create an item",
            doc=CreateItem.__doc__ or "",
            inputs=(
                InputIR(
                    name="item_type",
                    label="Item type",
                    kind="line",
                    required=True,
                    max_length=65,
                    pattern="^[a-z][a-z0-9_-]{0,31}\\.[a-z][a-z0-9_-]{0,31}$",
                ),
                InputIR(name="pack", label="Pack", kind="line", required=True, max_length=80),
                InputIR(
                    name="parent_id",
                    label="Parent",
                    kind="record",
                    record_types=("techreg.Item",),
                    record_states=("Active",),
                ),
                InputIR(name="key", label="Key", kind="line", max_length=64),
                InputIR(name="local_no", label="Local number", kind="line", max_length=64),
                InputIR(name="revision", label="Revision", kind="line", max_length=16),
                InputIR(name="source_ref", label="Source", kind="line", max_length=120),
                InputIR(name="scope_item", label="Scope item", kind="line", max_length=64),
                InputIR(name="values", label="Property values", kind="json"),
                InputIR(
                    name="credit_qty",
                    label="Credit quantity",
                    kind="line",
                    max_length=19,
                    pattern="^[0-9]{1,12}(\\.[0-9]{1,6})?$",
                ),
                InputIR(name="credit_unit", label="Credit unit", kind="line", max_length=16),
            ),
            event="Item.Created",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="SetItemClass",
            kind="custom",
            record="Item",
            word="techreg.item.classify",
            label="Set the class",
            doc=SetItemClass.__doc__ or "",
            inputs=(
                InputIR(
                    name="item_class",
                    label="Class",
                    kind="choice",
                    required=True,
                    choices=("internal", "restricted"),
                ),
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=500),
            ),
            target="item",
            states=("Active", "Superseded", "Void"),
            event="Item.ClassSet",
            delegation="excluded:reserved",
            confirm="Set the class of this item and of every item under it?",
        ),
        CommandIR(
            name="ReviseRegisterItem",
            kind="custom",
            record="Item",
            word="techreg.item.revise",
            label="Revise",
            doc=ReviseRegisterItem.__doc__ or "",
            inputs=(
                InputIR(
                    name="revision", label="Revision", kind="line", required=True, max_length=16
                ),
                InputIR(name="source_ref", label="Source", kind="line", max_length=120),
                InputIR(name="local_no", label="Local number", kind="line", max_length=64),
                InputIR(
                    name="credit_qty",
                    label="Credit quantity",
                    kind="line",
                    max_length=19,
                    pattern="^[0-9]{1,12}(\\.[0-9]{1,6})?$",
                ),
                InputIR(name="values", label="Property values", kind="json"),
            ),
            target="item",
            states=("Active",),
            event="Item.Revised",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="SupersedeItem",
            kind="custom",
            record="Item",
            word="techreg.item.revise",
            label="Replace",
            doc=SupersedeItem.__doc__ or "",
            inputs=(
                InputIR(name="key", label="Key", kind="line", max_length=64),
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=500),
                InputIR(name="local_no", label="Local number", kind="line", max_length=64),
                InputIR(name="revision", label="Revision", kind="line", max_length=16),
                InputIR(
                    name="parent_id",
                    label="Parent",
                    kind="record",
                    record_types=("techreg.Item",),
                    record_states=("Active",),
                    help="Needed when the old parent is no longer Active.",
                ),
                InputIR(name="values", label="Property values", kind="json"),
            ),
            target="item",
            states=("Active",),
            event="Item.Superseded",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="VoidItem",
            kind="act",
            record="Item",
            word="techreg.item.void",
            label="Void",
            doc=VoidItem.__doc__ or "",
            inputs=(
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=500),
            ),
            target="item",
            states=("Active",),
            transitions=(("Active", "void"),),
            event="Item.Voided",
            payload=("reason",),
            hooks=("check", "after"),
            delegation="excluded:reserved",
            confirm="Void this item? This cannot be undone.",
        ),
        CommandIR(
            name="ApplyRegisterImport",
            kind="custom",
            record="Item",
            word="techreg.import",
            label="Apply a register import",
            doc=ApplyRegisterImport.__doc__ or "",
            inputs=(
                InputIR(name="pack", label="Pack", kind="line", required=True, max_length=80),
                InputIR(name="mapping", label="Column map", kind="json", required=True),
                InputIR(name="rows", label="File rows", kind="json", required=True),
                InputIR(
                    name="plan_digest",
                    label="Plan digest",
                    kind="line",
                    required=True,
                    max_length=64,
                ),
                InputIR(name="skip_invalid", label="Skip invalid rows", kind="bool"),
                InputIR(name="run", label="Import run", kind="line", required=True, max_length=64),
            ),
            event="Item.Created",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="CreateTravelers",
            kind="custom",
            record="Item",
            word="techreg.item.create",
            label="Create travelers",
            doc=CreateTravelers.__doc__ or "",
            inputs=(
                InputIR(
                    name="under",
                    label="Item",
                    kind="record",
                    required=True,
                    record_types=("techreg.Item",),
                    record_states=("Active",),
                ),
            ),
            delegation="excluded:reserved",
            confirm="Create travelers for this item and every item under it?",
        ),
    ),
)

MODELS = (
    CreateItem,
    SetItemClass,
    ReviseRegisterItem,
    SupersedeItem,
    VoidItem,
    ApplyRegisterImport,
    CreateTravelers,
)
