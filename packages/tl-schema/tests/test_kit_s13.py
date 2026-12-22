"""P2-KIT-S13: a declaration that opens a record another one closes does not compile."""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, get_args

import pytest
from tl_schema.kit.compile import compile_kit, hiding_refusal
from tl_schema.kit.ir import Source, Value
from tl_schema.kit.load import Class, KitSpecError, ModuleSource, Slot, load_module
from tl_schema.kit.render import render
from tl_schema.modules import module_roots

REPO = Path(__file__).resolve().parents[3]
Change = Callable[[dict[str, Any]], None]


@pytest.fixture(scope="module")
def scaffold() -> ModuleSource:
    (root,) = [r for r in module_roots(REPO / "schema" / "core") if r.name == "scaffold"]
    return load_module(root, REPO / "schema" / "fixtures" / "workflows")


def changed(source: ModuleSource, change: Change) -> ModuleSource:
    spec = copy.deepcopy(source.spec)
    change(spec)
    return replace(source, spec=spec)


def problems(source: ModuleSource, change: Change) -> list[str]:
    with pytest.raises(KitSpecError) as caught:
        compile_kit(changed(source, change))
    return caught.value.problems


def register(spec: dict[str, Any], **keys: Any) -> None:
    """The inspections get a register of their own."""
    spec["records"]["ScaffoldInspection"].update(
        {
            "slug": "scaffold-inspections",
            "view_word": "scaffold.view",
            "columns": {"key": {"label": "Number"}},
            "lists": {"all": {"label": "Inspections", "columns": ["key"]}},
            **keys,
        }
    )


CLOSED = (
    "kit.yaml: records.Scaffold.children.inspections: 'ScaffoldInspection' is a register closed "
    "to people or agents who read 'Scaffold'"
)


def test_a_child_register_with_another_view_word_is_refused(scaffold: ModuleSource) -> None:
    def other(spec: dict[str, Any]) -> None:
        register(spec, view_word="scaffold.tag.green")

    assert problems(scaffold, other) == [CLOSED]
    compile_kit(changed(scaffold, register))  # the parent's word


def test_a_child_register_closed_to_agents_is_refused(scaffold: ModuleSource) -> None:
    def agents(parent: bool, child: bool) -> Change:
        def change(spec: dict[str, Any]) -> None:
            register(spec, agent_read=child)
            spec["records"]["Scaffold"]["agent_read"] = parent

        return change

    assert problems(scaffold, agents(True, False)) == [CLOSED]
    for parent, child in ((True, True), (False, False), (False, True)):
        compile_kit(changed(scaffold, agents(parent, child)))


def test_a_record_shown_as_a_table_is_refused(scaffold: ModuleSource) -> None:
    def by_table(spec: dict[str, Any]) -> None:
        child = spec["records"]["Scaffold"]["children"]["inspections"]
        del child["record"]
        child["table"] = "cur_scaffold_scaffold_inspection"
        child["columns"] = {"inspected_on": "Date"}
        child["order"] = ["inspected_on"]

    assert problems(scaffold, by_table) == [
        "kit.yaml: records.Scaffold.children.inspections.table: 'ScaffoldInspection' is a "
        "record: use record"
    ]


def updated(value: Any, **more: Any) -> Change:
    """``Scaffold.Modified`` also writes the column that hides the scaffold."""

    def change(spec: dict[str, Any]) -> None:
        event = spec["events"]["Scaffold.Modified"]
        event["set"]["for_record_id"] = value
        event.update(more)

    return change


def test_an_update_that_can_empty_the_hiding_column_is_refused(scaffold: ModuleSource) -> None:
    where = (
        "kit.yaml: records.Scaffold.hidden.with_record: column 'for_record_id' in "
        "Scaffold.Modified: "
    )
    takes = (
        "takes only a payload field, change.<field>, an item field or the stream of another "
        "record, with no default or conversion"
    )
    guard = "an update takes a required field, or keep_if_null names the column"
    optional = "payload.feed_note"
    events = dict(scaffold.events)
    modified = events["Scaffold.Modified"]
    note = Slot("feed_note", "feed_note", "string")
    events["Scaffold.Modified"] = replace(modified, slots=(*modified.slots, note))
    source = replace(scaffold, events=events)
    unused: Any = {"unused": ["feed_note"]}
    assert problems(source, updated({"const": None}, **unused)) == [where + takes]
    assert problems(source, updated("actor", **unused)) == [where + takes]
    assert problems(source, updated(optional)) == [where + guard]
    assert problems(source, updated(optional, if_present=["for_record_id"])) == [where + guard]
    assert problems(source, updated({"from": optional, "default": "x"})) == [where + takes]
    for legal in (
        updated(optional, keep_if_null=["for_record_id"]),
        updated("payload.reason", **unused),  # required
    ):
        compile_kit(changed(source, legal))


#: (with_record, own_class): whether an insert may take the source.
TAKEN = {
    "payload": (True, True),
    "change": (True, True),
    "item": (True, True),
    "stream": (True, False),
    "const": (False, True),
}


@pytest.mark.parametrize("source", get_args(Source))
def test_every_source_is_refused_until_it_is_allowed(source: Source) -> None:
    value = Value(source=source, name="x", const="restricted" if source == "const" else None)
    for kind, taken in zip(
        ("with_record", "own_class"), TAKEN.get(source, (False, False)), strict=True
    ):
        refused = hiding_refusal(kind, value, update=False, kept=False, classes=())
        assert (refused == "") is taken, (source, kind, refused)
        in_update = hiding_refusal(kind, value, update=True, kept=False, classes=())
        assert (in_update == "") is (taken and source in ("stream", "const")), (source, kind)
        kept = hiding_refusal(kind, value, update=True, kept=True, classes=())
        assert (kept == "") is taken, (source, kind, kept)


def test_a_const_class_is_one_of_the_modules_list() -> None:
    def says(const: Any, classes: tuple[str, ...]) -> str:
        value = Value(source="const", const=const)
        return hiding_refusal("own_class", value, update=False, kept=False, classes=classes)

    assert says("restricted", ("internal", "restricted")) == ""
    assert says("secret", ("internal", "restricted")) and says(None, ())
    converted = Value(source="payload", name="x", convert="text")
    assert hiding_refusal("own_class", converted, update=False, kept=False, classes=())


def test_a_record_that_would_be_its_own_subject_is_refused(scaffold: ModuleSource) -> None:
    def itself(spec: dict[str, Any]) -> None:
        event = spec["events"]["Scaffold.Registered"]
        event["set"]["for_record_id"] = "stream"
        event["unused"] = ["for_record_id"]

    assert problems(scaffold, itself) == [
        "kit.yaml: records.Scaffold.hidden.with_record: column 'for_record_id' is the row's own "
        "id in Scaffold.Registered"
    ]


def test_an_insert_that_leaves_the_hiding_column_empty_is_refused(scaffold: ModuleSource) -> None:
    def empty(spec: dict[str, Any]) -> None:
        event = spec["events"]["Scaffold.Registered"]
        event["set"]["for_record_id"] = {"const": None}
        event["unused"] = ["for_record_id"]

    assert problems(scaffold, empty) == [
        "kit.yaml: records.Scaffold.hidden.with_record: column 'for_record_id' in "
        "Scaffold.Registered: takes only a payload field, change.<field>, an item field or the "
        "stream of another record, with no default or conversion"
    ]

    def written(spec: dict[str, Any]) -> None:
        spec["events"]["Scaffold.Registered"]["set"]["for_record_id"] = "payload.for_record_id"

    compile_kit(changed(scaffold, written))


def classed(column: str) -> Change:
    def change(spec: dict[str, Any]) -> None:
        spec["records"]["Scaffold"]["hidden"] = {"own_class": column}
        event = spec["events"]["Scaffold.Modified"]
        del event["set"]
        event["unused"] = ["reason"]

    return change


def test_a_class_nothing_writes_is_refused(scaffold: ModuleSource) -> None:
    assert problems(scaffold, classed("modify_reason")) == [
        "kit.yaml: records.Scaffold.hidden.own_class: nothing writes column 'modify_reason', so "
        "no record has a class"
    ]
    compile_kit(changed(scaffold, classed("load_class")))  # one operation writes it

    def custom(spec: dict[str, Any]) -> None:
        classed("modify_reason")(spec)
        spec["events"]["Scaffold.Modified"] = {
            "custom": True,
            "tables": ["cur_scaffold_scaffold"],
        }

    compile_kit(changed(scaffold, custom))  # a custom event that names the table may


def inspection_classed(spec: dict[str, Any]) -> None:
    spec["records"]["ScaffoldInspection"]["hidden"] = {"own_class": "note"}


HELD = (
    "'ScaffoldInspection' has a class of its own and is written here from another record's "
    "stream, whose history every reader of that record sees"
)


def test_a_classed_record_inserted_on_another_stream_is_refused(scaffold: ModuleSource) -> None:
    said = problems(scaffold, inspection_classed)
    assert said == [f"kit.yaml: events.Scaffold.Inspected: {HELD}"]


def test_a_classed_record_updated_on_another_stream_is_refused(scaffold: ModuleSource) -> None:
    def update(key: str) -> Change:
        def change(spec: dict[str, Any]) -> None:
            inspection_classed(spec)
            own, _ = spec["events"]["Scaffold.Inspected"]
            spec["events"]["Scaffold.Inspected"] = [
                own,
                {
                    "update": "ScaffoldInspection",
                    "key": key,
                    "set": {"note": "payload.note"},
                    "keep_if_null": ["note"],
                    "unused": ["inspection_id"],
                },
            ]

        return change

    assert problems(scaffold, update("payload.inspection_id")) == [
        f"kit.yaml: events.Scaffold.Inspected: {HELD}"
    ]
    compile_kit(changed(scaffold, update("stream")))  # its own stream


def register_shape(created: Any, class_set: Any) -> ModuleSource:
    """P2-REGISTER's port: ``own_class`` class, a custom create, no children."""
    ident = Slot("id", "id", "string", required=True, is_id=True)
    item = Class(
        "Item",
        (
            ident,
            Slot("scope", "scope", "string", required=True),
            Slot("class", "class", "string"),
            Slot("last_seq", "last_seq", "integer", required=True),
        ),
        "cur_techreg_item",
        "v_techreg_item",
        "techreg.Item",
    )
    payload = Class("Payload", (Slot("record_id", "record_id", "string", required=True),))
    spec = {
        "kit": 1,
        "module": "techreg",
        "records": {"Item": {"noun": "item", "hidden": {"own_class": "class"}}},
        "events": {"Item.Created": created, "Item.ClassSet": class_set},
        "commands": {
            "CreateItem": {
                "custom": "Item",
                "word": "techreg.create",
                "label": "Create an item",
                "doc": "Create.",
                "event": "Item.Created",
            }
        },
    }
    return ModuleSource(
        "techreg",
        spec,
        {"Item": item},
        {"Item.Created": payload, "Item.ClassSet": payload},
        {},
        frozenset({"techreg.Item"}),
        frozenset(),
    )


@pytest.mark.parametrize(
    "created", [{"custom": True}, {"insert": "Item"}], ids=["custom", "insert"]
)
def test_the_register_shape_still_compiles(created: Any) -> None:
    named = {"custom": True, "tables": ["cur_techreg_item"]}
    assert compile_kit(register_shape(created, named)).record("Item").hidden.column == "class"


def test_the_register_shape_needs_the_table_named() -> None:
    with pytest.raises(KitSpecError) as caught:
        compile_kit(register_shape({"insert": "Item"}, {"custom": True}))
    assert caught.value.problems == [
        "kit.yaml: records.Item.hidden.own_class: nothing writes column 'class', so no record "
        "has a class"
    ]


def test_a_text_input_is_a_block(scaffold: ModuleSource) -> None:
    def text(spec: dict[str, Any]) -> None:
        spec["commands"]["DesignScaffold"]["inputs"]["note"]["kind"] = "text"

    written = render(compile_kit(changed(scaffold, text)))
    assert "note: Block | None = Field(" in written and "Block" in written.split("class ")[0]
