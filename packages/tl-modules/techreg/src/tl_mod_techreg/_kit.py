"""Generated from schema/modules/techreg/kit.yaml by `just gen`. Do not edit by hand."""

from __future__ import annotations

from typing import Any

from pydantic import Field
from tl_core.kit.fields import KitCommand, Line, RecordId
from tl_schema.kit.ir import CommandIR, EventIR, Hidden, InputIR, KitModule, RecordIR, RowOp, Value


class CreateItem(KitCommand):
    """Create one register item (a field-added one when its type numbers its own items)."""

    item_type: Line = Field(
        min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_-]{0,31}\.[a-z][a-z0-9_-]{0,31}$"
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
            plural="items",
            hidden=Hidden(kind="own_class", column="class"),
            states=("Active", "Superseded", "Void"),
            while_open=("SetPsetValues",),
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
                    max_length=64,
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
    ),
)

MODELS = (CreateItem,)
