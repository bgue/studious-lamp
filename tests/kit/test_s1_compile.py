"""The compiler on shapes scaffold lacks, and the lists it repeats from ``tl_core``."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from tl_core.links.vocabulary import default_vocabulary
from tl_core.modules import GENERIC_COMMANDS as CORE_GENERIC_COMMANDS
from tl_core.services.commands import Command
from tl_schema.kit import compile as kit_compile
from tl_schema.kit.compile import compile_kit
from tl_schema.kit.ir import Hidden, Value
from tl_schema.kit.load import Class, KitSpecError, ModuleSource, Slot, Workflow, load_module
from tl_schema.modules import module_roots
from tl_schema.resources import schema_root


def _id(name: str, **more: Any) -> Slot:
    return Slot(name, name, "string", is_id=True, **more)


ROWS = (
    _id("id", required=True),
    Slot("scope", "scope", "string", required=True),
)
BOX = Class(
    "Box",
    (
        *ROWS,
        Slot("class", "class", "string"),
        Slot("owner", "owner", "string"),
        Slot("tags", "tags_json", "json"),
        Slot("weight", "weight", "decimal"),
        Slot("last_seq", "last_seq", "integer", required=True),
    ),
    table="cur_demo_box",
    view="v_demo_box",
    record_type="demo.Box",
)
ITEM = Class(
    "Item",
    (*ROWS, _id("box_id", required=True), Slot("due", "due", "string")),
    table="cur_demo_item",
    view="v_demo_item",
    record_type="demo.Item",
)
LINE = Class(
    "Line",
    (
        _id("box_id", required=True),
        Slot("pos", "pos", "integer", required=True),
        Slot("text", "text", "string", required=True),
    ),
    table="cur_demo_line",
)
RECORD_ID = Slot("record_id", "record_id", "string", required=True)
PACKED = Class(
    "Packed",
    (
        RECORD_ID,
        Slot("lines", "lines", "json", required=True),
        Slot("tags", "tags_json", "json"),
        Slot("changes", "changes", "json"),
        Slot("odd", "odd", "string"),
    ),
)
MADE = Class("Made", (RECORD_ID, Slot("class", "class", "string", required=True)))


def _source(spec: dict[str, Any]) -> ModuleSource:
    return ModuleSource(
        name="demo",
        spec=spec,
        tables={"Box": BOX, "Item": ITEM, "Line": LINE},
        events={"Box.Packed": PACKED, "Box.Made": MADE},
        workflows={"demo.Box": (Workflow("demo.Box", ("New", "Gone"), {"drop": ("New",)}),)},
        record_types=frozenset({"demo.Box", "demo.Item"}),
        relations=frozenset({"belongs_to"}),
    )


def _spec() -> dict[str, Any]:
    return {
        "kit": 1,
        "module": "demo",
        "records": {
            "Box": {
                "noun": "box",
                "plural": "boxes",
                "hidden": {"own_class": "class"},
                "columns": {"owner": {"label": "Owner"}, "weight": {"label": "Weight"}},
                "children": {
                    "lines": {
                        "label": "Lines",
                        "table": "cur_demo_line",
                        "by": "box_id",
                        "columns": {"pos": "No", "text": "Text"},
                        "order": ["pos"],
                    }
                },
            },
            "Item": {"noun": "item", "hidden": {"with_record": "box_id", "root": "Box"}},
        },
        "events": {
            "Box.Made": {"insert": "Box", "set": {"owner": "actor"}},
            "Box.Packed": [
                {"delete_rows": "cur_demo_line", "key": {"box_id": "stream"}},
                {
                    "insert_rows": "cur_demo_line",
                    "rows": "lines",
                    "set": {"box_id": "stream", "pos": "position", "text": "item"},
                },
                {
                    "update": "Box",
                    "set": {
                        "owner": "actor",
                        "weight": {"from": "change.weight", "default": "0", "convert": "text"},
                    },
                    "keep_if_null": ["weight"],
                    "if_present": ["weight"],
                    "unused": ["odd", "tags"],
                },
            ],
        },
        "commands": {
            "MakeBox": {
                "create": "Box",
                "word": "demo.make",
                "label": "Make",
                "doc": "Make.",
                "inputs": {"class": {"label": "Class", "choices": ["a"]}},
                "event": "Box.Made",
                "hooks": ["prepare"],
            },
            "Sweep": {
                "custom": "Box",
                "word": "demo.sweep",
                "label": "Sweep",
                "doc": "Sweep.",
                "target": "box",
                "from": ["New"],
                "inputs": {"why": {"label": "Why", "max": 10, "kind": "text"}},
            },
        },
    }


def test_the_lists_repeated_from_core_are_the_same() -> None:
    assert kit_compile.GENERIC_COMMANDS == CORE_GENERIC_COMMANDS
    own = {n for n in vars(Command) if not n.startswith("_") and n != "model_config"}
    assert own <= kit_compile.MODEL_NAMES | set(kit_compile.COMMAND_FIELDS)
    assert set(Command.model_fields) <= set(kit_compile.COMMAND_FIELDS)
    source = _scaffold_source()
    assert source.relations == set(default_vocabulary().codes())


def _scaffold_source() -> ModuleSource:
    schema = schema_root()
    (root,) = [r for r in module_roots(schema / "core") if r.name == "scaffold"]
    return load_module(root, schema / "fixtures" / "workflows")


def test_child_rows_changes_actor_and_root() -> None:
    # "class" is a Python keyword, so it cannot be an input; the column itself is allowed
    spec = _spec()
    spec["commands"]["MakeBox"]["inputs"] = {}
    spec["events"]["Box.Made"]["set"]["class"] = "payload.class"
    spec["commands"]["MakeBox"]["computed"] = ["class"]
    kit = compile_kit(_source(spec))
    box, item = kit.records
    assert item.hidden == Hidden(kind="with_record", column="box_id", root="Box")
    assert [(c.name, c.kind) for c in box.columns] == [("owner", "actor"), ("weight", "decimal")]
    assert box.detail == ("owner", "weight")
    (child,) = box.children
    assert (child.table, child.record, child.order) == ("cur_demo_line", "", ("pos",))
    delete, rows, update = next(e for e in kit.events if e.event_type == "Box.Packed").ops
    assert delete.key == (("box_id", Value(source="stream")),)
    assert rows.rows == "lines"
    assert [name for name, _ in rows.set] == ["box_id", "pos", "text"]
    assert [name for name, _ in update.set] == ["owner", "weight"]
    assert dict(update.set)["weight"] == Value(
        source="change", name="weight", default="0", convert="text"
    )
    assert update.keep_if_null == update.if_present == ("weight",)
    sweep = kit.command("Sweep")
    assert (sweep.kind, sweep.target, sweep.states) == ("custom", "box", ("New",))
    assert kit.projector == "demo_box"


def test_a_json_slot_going_to_its_column_is_converted() -> None:
    spec = _spec()
    del spec["commands"]["MakeBox"]
    spec["events"]["Box.Packed"][2]["unused"] = ["odd"]
    spec["events"]["Box.Packed"][2]["set"]["tags_json"] = "payload.tags"
    spec["events"]["Box.Made"]["set"]["class"] = "payload.class"
    kit = compile_kit(_source(spec))
    update = next(e for e in kit.events if e.event_type == "Box.Packed").ops[2]
    assert dict(update.set)["tags_json"] == Value(source="payload", name="tags", convert="json")


def test_a_custom_event_names_its_tables_and_keeps_no_ops() -> None:
    spec = _spec()
    del spec["commands"]["MakeBox"]
    spec["events"]["Box.Made"] = {"custom": True, "tables": ["cur_demo_line", "cur_demo_box"]}
    kit = compile_kit(_source(spec))
    made = next(e for e in kit.events if e.event_type == "Box.Made")
    assert (made.custom, made.ops, made.tables) == (True, (), ("cur_demo_line", "cur_demo_box"))


@pytest.mark.parametrize(
    "path,value,expected",
    [
        (
            ("records", "Item", "hidden"),
            {"with_record": "due", "root": "Box"},
            "records.Item.hidden.with_record: column 'due' must be required with root",
        ),
        (
            ("events", "Box.Made"),
            {"custom": True, "tables": ["cur_demo_box", "cur_demo_nothing"]},
            "events.Box.Made.tables: no table 'cur_demo_nothing' in the module",
        ),
    ],
)
def test_wrong_custom_and_root(path: tuple[str, ...], value: Any, expected: str) -> None:
    spec = _spec()
    del spec["commands"]["MakeBox"]
    spec["events"]["Box.Made"]["set"]["class"] = "payload.class"
    node: Any = spec
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value
    with pytest.raises(KitSpecError) as caught:
        compile_kit(_source(spec))
    assert caught.value.problems == [f"kit.yaml: {expected}"]


def test_an_insert_rows_table_needs_its_required_columns() -> None:
    spec = _spec()
    del spec["commands"]["MakeBox"]
    spec["events"]["Box.Made"]["set"]["class"] = "payload.class"
    del spec["events"]["Box.Packed"][1]["set"]["text"]
    with pytest.raises(KitSpecError) as caught:
        compile_kit(_source(spec))
    assert caught.value.problems == [
        "kit.yaml: events.Box.Packed[1]: required column 'text' of cur_demo_line has no source"
    ]


def test_a_second_workflow_of_one_type_is_refused() -> None:
    source = _scaffold_source()
    flows = source.workflows["scaffold.Scaffold"]
    doubled = replace(source, workflows={**source.workflows, "scaffold.Scaffold": flows * 2})
    with pytest.raises(KitSpecError) as caught:
        compile_kit(doubled)
    assert caught.value.problems == [
        "kit.yaml: records.Scaffold: more than one workflow for 'scaffold.Scaffold'"
    ]
