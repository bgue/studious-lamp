"""Generated from schema/modules/completions/kit.yaml by `just gen`. Do not edit by hand."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from tl_core.kit.fields import KitCommand, Line, RecordId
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


class CreateSystem(KitCommand):
    """Create a system, or a subsystem of one with its turnover traveler."""

    kind: Literal["system", "subsystem"]
    key: Line = Field(min_length=1, max_length=64)
    title: Line = Field(min_length=1, max_length=200)
    parent_id: RecordId | None = None


KIT = KitModule(
    name="completions",
    projector="completions_system",
    records=(
        RecordIR(
            name="System",
            record_type="completions.System",
            table="cur_completions_system",
            view="v_completions_system",
            noun="system",
            plural="systems",
            hidden=Hidden(
                kind="open",
                reason="a system names no subject and is at the lowest class (ADR-0090 d9)",
            ),
            slug="systems",
            view_word="completions.view",
            agent_read=True,
            columns=(
                ColumnIR(name="key", label="Key", source="envelope", column="key"),
                ColumnIR(name="title", label="Title", source="envelope", column="title"),
                ColumnIR(name="kind", label="Kind", source="typed", column="kind", kind="enum"),
                ColumnIR(name="parent", label="Parent", source="ref_key", column="parent_id"),
            ),
            filters=(
                FilterIR(
                    name="kind",
                    label="Kind",
                    kind="choice",
                    terms=(Term(source="typed", column="kind", op="eq"),),
                    choices=("system", "subsystem"),
                ),
                FilterIR(
                    name="parent",
                    label="Parent",
                    kind="ref",
                    terms=(Term(source="typed", column="parent_id", op="eq"),),
                ),
            ),
            lists=(
                ListIR(
                    name="all",
                    label="Systems",
                    columns=("key", "title", "kind", "parent"),
                    drop=("title", "parent"),
                ),
            ),
            detail=("kind", "parent"),
        ),
    ),
    events=(
        EventIR(
            event_type="System.Created",
            ops=(
                RowOp(
                    op="insert",
                    table="cur_completions_system",
                    key=(),
                    set=(
                        ("id", Value(source="stream")),
                        ("scope", Value(source="scope")),
                        ("kind", Value(source="payload", name="kind", required=True)),
                        ("parent_id", Value(source="payload", name="parent_id")),
                    ),
                ),
            ),
        ),
    ),
    commands=(
        CommandIR(
            name="CreateSystem",
            kind="custom",
            record="System",
            word="completions.system.edit",
            label="Create a system",
            doc=CreateSystem.__doc__ or "",
            inputs=(
                InputIR(
                    name="kind",
                    label="Kind",
                    kind="choice",
                    required=True,
                    choices=("system", "subsystem"),
                ),
                InputIR(name="key", label="Key", kind="line", required=True, max_length=64),
                InputIR(name="title", label="Title", kind="line", required=True, max_length=200),
                InputIR(
                    name="parent_id",
                    label="Parent",
                    kind="record",
                    record_types=("completions.System",),
                ),
            ),
            event="System.Created",
            delegation="eligible",
            propose_tool="propose_system",
        ),
    ),
)

MODELS = (CreateSystem,)
