"""The renderer: a hand-written module using every field of every IR class comes back unchanged."""

from __future__ import annotations

import inspect
import subprocess
import sys
from dataclasses import MISSING, fields, is_dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from pydantic import ValidationError
from tl_schema.kit import ir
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
from tl_schema.kit.render import REPO, render

STREAM = Value(source="stream")

THING = RecordIR(
    name="Thing",
    record_type="demo.Thing",
    table="cur_demo_thing",
    view="v_demo_thing",
    noun="thing",
    plural="things",
    hidden=Hidden(kind="own_class", column="class"),
    slug="things",
    view_word="demo.view",
    agent_read=True,
    states=("Open", "Shut"),
    closed=("Shut",),
    while_open=("AddLink",),
    columns=(
        ColumnIR(name="key", label="Number", source="envelope", column="key"),
        ColumnIR(name="of", label="Of", source="ref_title", column="of_id"),
        ColumnIR(name="n", label="N", source="typed", column="n", kind="int"),
    ),
    filters=(
        FilterIR(
            name="n",
            label="N",
            kind="choice",
            terms=(Term(source="typed", column="n", op="eq"),),
            choices=("1", "2"),
        ),
        FilterIR(
            name="late",
            label="Late",
            kind="flag",
            terms=(
                Term(source="typed", column="due", op="lt", today=True),
                Term(source="envelope", column="status", op="in", values=("Open", None, 1.5, True)),
            ),
        ),
    ),
    lists=(
        ListIR(
            name="all",
            label="Things",
            columns=("key", "of", "n"),
            drop=("of",),
            where=(Term(source="typed", column="n", op="not_null"),),
            order=(("n", "desc"), ("key", "asc")),
        ),
    ),
    detail=("key", "n"),
    sections=(("Main", ("key",)), ("Size", ("n",))),
    children=(
        ChildIR(
            name="parts",
            label="Parts",
            table="cur_demo_part",
            parent_column="thing_id",
            columns=(ColumnIR(name="key", label="Number", source="envelope", column="key"),),
            order=("key",),
            record="Part",
        ),
    ),
    export="cli",
    export_word="demo.export",
)
PART = RecordIR(
    name="Part",
    record_type="demo.Part",
    table="cur_demo_part",
    view="v_demo_part",
    noun="part",
    plural="parts",
    hidden=Hidden(kind="with_record", column="thing_id", root="Thing"),
)
NOTE = RecordIR(
    name="Note",
    record_type="demo.Note",
    table="cur_demo_note",
    view="v_demo_note",
    noun="note",
    plural="notes",
    hidden=Hidden(kind="open", reason="nothing in it"),
)

EVENTS = (
    EventIR(
        event_type="Thing.Made",
        ops=(
            RowOp(
                op="insert",
                table="cur_demo_thing",
                key=(),
                set=(("id", STREAM), ("n", Value(source="const", const=0))),
            ),
            RowOp(
                op="update",
                table="cur_demo_thing",
                key=(("id", STREAM),),
                set=(
                    (
                        "n",
                        Value(
                            source="change",
                            name="n",
                            default=1,
                            convert="int",
                        ),
                    ),
                    ("due", Value(source="payload", name="due", required=True)),
                ),
                add=(("n", 2),),
                keep_if_null=("due",),
                if_present=("n",),
            ),
            RowOp(op="delete_rows", table="cur_demo_line", key=(("thing_id", STREAM),)),
            RowOp(
                op="insert_rows",
                table="cur_demo_line",
                key=(),
                set=(("thing_id", STREAM), ("pos", Value(source="position"))),
                rows="lines",
            ),
        ),
        feed_policy="none",
    ),
    EventIR(event_type="Thing.Odd", ops=(), custom=True, tables=("cur_demo_line",)),
)

COMMANDS = (
    CommandIR(
        name="MakeThing",
        kind="create",
        record="Thing",
        word="demo.make",
        label="Make",
        doc="Make a thing.",
        inputs=(
            InputIR(
                name="title",
                label="Title",
                kind="line",
                required=True,
                max_length=20,
                pattern=r"^\w+$",
                help="What it is",
            ),
            InputIR(name="body", label="Body", kind="text", max_length=2000),
            InputIR(
                name="of_id",
                label="Of",
                kind="record",
                record_types=("demo.Thing", "demo.Part"),
                record_states=("Open",),
            ),
            InputIR(name="count", label="Count", kind="int", required=True),
            InputIR(name="ratio", label="Ratio", kind="decimal"),
            InputIR(name="flag", label="Flag", kind="bool"),
            InputIR(name="due", label="Due", kind="date", required=True),
            InputIR(name="when", label="When", kind="datetime"),
            InputIR(name="shade", label="Shade", kind="choice", choices=("a", 'b"c')),
            InputIR(name="extra", label="Extra", kind="json"),
        ),
        event="Thing.Made",
        payload=("due",),
        computed=("n",),
        title="title",
        links=(LinkIR(relation="belongs_to", to="of_id"),),
        hooks=("check", "prepare", "after"),
        delegation="eligible",
        propose_tool="propose_thing",
        confirm="Make it?",
    ),
    CommandIR(
        name="ShutThing",
        kind="act",
        record="Thing",
        word="demo.shut",
        label="Shut",
        doc='Shut it.\n\nA backslash \\ and """quotes""" and a quote at the end "',
        inputs=(),
        target="thing",
        states=("Open",),
        transitions=(("Open", "shut"),),
        event="Thing.Odd",
    ),
    CommandIR(
        name="OddThing",
        kind="custom",
        record="Thing",
        word="demo.odd",
        label="Odd",
        doc="Odd.",
        inputs=(),
    ),
)

KIT = KitModule(
    name="demo",
    projector="demo_thing",
    records=(THING, PART, NOTE),
    events=EVENTS,
    commands=COMMANDS,
)


def _load(text: str) -> dict[str, Any]:
    module = ModuleType("rendered_kit")
    sys.modules[module.__name__] = module  # pydantic resolves the annotations there
    exec(compile(text, "_kit.py", "exec"), module.__dict__)
    return module.__dict__


def _cleaned(kit: KitModule) -> KitModule:
    """``doc`` is the model's docstring, which keeps the class body's indent (read by cleandoc)."""
    commands = tuple(replace(c, doc=inspect.cleandoc(c.doc)) for c in kit.commands)
    return replace(kit, commands=commands)


def test_round_trip() -> None:
    module = _load(render(KIT))
    assert _cleaned(module["KIT"]) == _cleaned(KIT)
    assert [m.__name__ for m in module["MODELS"]] == ["MakeThing", "ShutThing", "OddThing"]


def test_every_field_of_every_ir_class_is_used() -> None:
    used: dict[type, set[str]] = {}

    def walk(value: Any) -> None:
        if isinstance(value, tuple):
            for item in value:
                walk(item)
        elif is_dataclass(value):
            seen = used.setdefault(type(value), set())
            for field in fields(value):
                item = getattr(value, field.name)
                if field.default is MISSING or item != field.default:
                    seen.add(field.name)
                walk(item)

    walk(KIT)
    every = {
        cls: {f.name for f in fields(cls)}
        for cls in vars(ir).values()
        if isinstance(cls, type) and is_dataclass(cls) and cls.__module__ == ir.__name__
    }
    assert used == every


def test_the_models_take_and_refuse_by_kind() -> None:
    module = _load(render(KIT))
    make = module["MakeThing"]
    base = {"actor": "a", "source": "s", "scope": "company", "title": "ab", "count": 1}
    base["due"] = "2026-01-02"
    assert make(**base).ratio is None
    for wrong in (
        {"title": "a b"},
        {"title": "x" * 21},
        {"due": "2026-1-2"},
        {"ratio": "1.5x"},
        {"shade": "z"},
        {"unknown": 1},
    ):
        with pytest.raises(ValidationError):
            make(**{**base, **wrong})
    assert make(**{**base, "ratio": "-12.5", "shade": 'b"c', "extra": {"k": 1}}).extra == {"k": 1}
    assert set(module["ShutThing"].model_fields) >= {"thing", "expected_version"}


@pytest.mark.parametrize(
    "kit",
    [KIT, replace(KIT, commands=(), records=(NOTE,), events=())],
    ids=["every field", "nothing"],
)
def test_the_output_passes_ruff_and_is_stable(kit: KitModule) -> None:
    text = render(kit)
    assert render(kit) == text
    target = REPO / "packages/tl-modules/demo/src/tl_mod_demo/_kit.py"
    for command in (["check"], ["format", "--check"]):
        done = subprocess.run(
            [sys.executable, "-m", "ruff", *command, "--stdin-filename", str(target), "-"],
            input=text,
            capture_output=True,
            text=True,
            cwd=REPO,
            check=False,
        )
        assert done.returncode == 0, done.stdout + done.stderr
    _load(text)


def test_the_repository_root_is_right() -> None:
    assert (Path(REPO) / "pyproject.toml").is_file()


@pytest.mark.parametrize(("length", "lines"), [(19, 1), (20, 2)])
def test_the_header_wraps_only_when_it_passes_100_characters(length: int, lines: int) -> None:
    text = render(replace(KIT, name="m" * length))
    header = text.split('"""')[1]
    assert len(header.splitlines()) == lines and header.endswith("Do not edit by hand.")
    assert max(len(line) for line in text.split("\n")[:3]) <= 100
