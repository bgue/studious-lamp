"""Generated from schema/modules/completions/kit.yaml by `just gen`. Do not edit by hand."""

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


class CreateSystem(KitCommand):
    """Create a system, or a subsystem of one with its turnover traveler."""

    kind: Literal["system", "subsystem"]
    key: Line = Field(min_length=1, max_length=64)
    title: Line = Field(min_length=1, max_length=200)
    parent_id: RecordId | None = None


class AssignMembers(KitCommand):
    """Put tags into a subsystem. One tag that cannot join refuses them all."""

    system: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    tags: Block = Field(min_length=1, max_length=4000)


class RemoveMembers(KitCommand):
    """Take tags out of a subsystem. Their travelers are not touched."""

    system: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    tags: Block = Field(min_length=1, max_length=4000)
    reason: Line = Field(min_length=1, max_length=300)


class GenerateItrs(KitCommand):
    """Make the ITR travelers of the member tags that have none."""

    system: RecordId
    expected_version: int | None = Field(default=None, ge=1)


class RedoItrs(KitCommand):
    """Void the ITR travelers of member tags, finished ones too."""

    system: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    tags: Block = Field(min_length=1, max_length=4000)
    reason: Line = Field(min_length=1, max_length=300)


class WithdrawCertificate(KitCommand):
    """Withdraw the last signature of a subsystem. It stays in the history; a new one is needed."""

    system: RecordId
    expected_version: int | None = Field(default=None, ge=1)
    reason: Line = Field(min_length=1, max_length=300)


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
        EventIR(
            event_type="System.CertificateWithdrawn",
            ops=(
                RowOp(
                    op="update",
                    table="cur_completions_system",
                    key=(("id", Value(source="stream")),),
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
        CommandIR(
            name="AssignMembers",
            kind="custom",
            record="System",
            word="completions.system.edit",
            label="Assign tags",
            doc=AssignMembers.__doc__ or "",
            inputs=(
                InputIR(
                    name="tags",
                    label="Tag numbers",
                    kind="text",
                    required=True,
                    max_length=4000,
                    help="one per line or comma separated",
                ),
            ),
            target="system",
            delegation="eligible",
            propose_tool="propose_members",
        ),
        CommandIR(
            name="RemoveMembers",
            kind="custom",
            record="System",
            word="completions.system.edit",
            label="Remove tags",
            doc=RemoveMembers.__doc__ or "",
            inputs=(
                InputIR(
                    name="tags",
                    label="Tag numbers",
                    kind="text",
                    required=True,
                    max_length=4000,
                    help="one per line or comma separated",
                ),
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=300),
            ),
            target="system",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="GenerateItrs",
            kind="custom",
            record="System",
            word="completions.system.edit",
            label="Generate ITRs",
            doc=GenerateItrs.__doc__ or "",
            inputs=(),
            target="system",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="RedoItrs",
            kind="custom",
            record="System",
            word="completions.system.edit",
            label="Redo ITRs",
            doc=RedoItrs.__doc__ or "",
            inputs=(
                InputIR(
                    name="tags",
                    label="Tag numbers",
                    kind="text",
                    required=True,
                    max_length=4000,
                    help="one per line or comma separated",
                ),
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=300),
            ),
            target="system",
            delegation="excluded:reserved",
        ),
        CommandIR(
            name="WithdrawCertificate",
            kind="custom",
            record="System",
            word="completions.cert.sign",
            label="Withdraw certificate",
            doc=WithdrawCertificate.__doc__ or "",
            inputs=(
                InputIR(name="reason", label="Reason", kind="line", required=True, max_length=300),
            ),
            target="system",
            event="System.CertificateWithdrawn",
            delegation="excluded:reserved",
        ),
    ),
)

MODELS = (CreateSystem, AssignMembers, RemoveMembers, GenerateItrs, RedoItrs, WithdrawCertificate)
