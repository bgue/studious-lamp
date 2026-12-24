"""A register drawn from its declaration (P2-KIT-S7). Scaffold is judged against its hand-written
text (``scaffold_text``); a hand-written register ("gadget") has every column and input kind."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from string import ascii_lowercase
from typing import Any

import pytest
from pydantic import ValidationError
from tl_core.kit.answers import AnswerError
from tl_core.kit.fields import KitCommand, RecordId
from tl_core.kit.reads import MSG_LIST, KitDetail
from tl_core.kit.registry import Register, find_register
from tl_core.modules import ModuleSpec, module_commands, use_modules
from tl_schema.kit.ir import (
    ChildIR,
    ColumnIR,
    CommandIR,
    FilterIR,
    Hidden,
    InputIR,
    KitModule,
    ListIR,
    RecordIR,
    Term,
)
from tl_testkit.tui.fakes import FakeClient
from tl_testkit.tui.fakes_scaffold import seed_scaffolds
from tl_tui import kit_ui, scaffold_text
from tl_tui.action_ui import ACTION_UI
from tl_tui.create_ui import CREATE_UI
from tl_tui.display import Labels
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.layout import Prop, TableRow, lint, plain_lines

PROJECT = "P123"
TODAY = "2026-11-15"
RECORD = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
LABELS = Labels(people={"user:uma": "Uma Field"})


def scaffolds() -> Register:
    found = find_register("scaffolds")
    assert found is not None
    return found


def seeded() -> tuple[FakeClient, list[Any]]:
    client = FakeClient()
    seed_scaffolds(client, PROJECT)
    return client, client.list_scaffolds(PROJECT).rows


def kit_detail(client: FakeClient, key: str) -> KitDetail:
    old = client.get_scaffold(PROJECT, key)
    row = {
        **asdict(old.row),
        "version": old.version,
        "for_key": old.for_key,
        "inspection_count": old.inspection_count,
        "modify_reason": old.modify_reason,
        "dismantle_reason": old.dismantle_reason,
    }
    return KitDetail(row=row, children={"inspections": [asdict(i) for i in old.inspections]})


def props(page: Any) -> list[tuple[str, str]]:
    return [(i.label, i.value) for s in page.sections for i in s.items if isinstance(i, Prop)]


# --- scaffold against its hand-written text --------------------------------------------------


def test_scaffold_columns_drop_order_and_cells_are_the_hand_written_ones() -> None:
    register = scaffolds()
    _, rows = seeded()
    assert kit_ui.columns(register) == scaffold_text.SCAFFOLD_COLUMNS
    assert kit_ui.drop_order(register) == scaffold_text.SCAFFOLD_DROP
    for row in rows:
        assert kit_ui.cells(register, asdict(row), LABELS) == scaffold_text.scaffold_cells(row)


def test_the_due_list_has_its_own_column_plan_and_an_unknown_list_is_refused() -> None:
    register = scaffolds()
    assert kit_ui.columns(register, "due") == (
        "Number",
        "Subject",
        "State",
        "Tag",
        "Next due",
        "Location",
    )
    assert kit_ui.drop_order(register, "due") == ("Location", "Subject")
    with pytest.raises(ValueError, match=MSG_LIST):
        kit_ui.columns(register, "nope")


@pytest.mark.parametrize("today", [TODAY, "2025-01-01", "2026-10-09", "2026-10-10"])
def test_scaffold_summary_is_the_hand_written_one(today: str) -> None:
    register = scaffolds()
    _, rows = seeded()
    for held in (rows, rows[:1], rows[2:], []):
        as_dicts = [asdict(row) for row in held]
        total = len(held) + (2 if held else 0)  # the number is the total, not the rows held
        assert kit_ui.summary(register, as_dicts, total, today=today) == (
            scaffold_text.scaffold_summary(held, total, today=today)
        )


def test_the_filters_that_are_set_are_named_as_the_scaffold_screen_names_them() -> None:
    register = scaffolds()
    said = kit_ui.summary(
        register,
        [],
        0,
        today=TODAY,
        filters={"overdue": "true", "tag": "red", "state": "In Use"},
    )
    assert said == "0 scaffolds, state In Use, tag red, overdue only"
    assert kit_ui.summary(register, [], 0, today=TODAY, filters={"overdue": "false"}) == (
        "0 scaffolds"
    )


def test_the_scaffold_page_has_the_hand_written_values_and_inspection_rows() -> None:
    register = scaffolds()
    client, rows = seeded()
    for row in rows:
        old = scaffold_text.detail_page(client.get_scaffold(PROJECT, row.key), labels=LABELS)
        new = kit_ui.page(register, kit_detail(client, row.key), LABELS, technical=False)
        assert (new.identity, new.state) == (old.identity, old.state)
        # the hand-written page keeps the heading of a section with no value; this one drops it
        held = [s.heading for s in old.sections if s.items or s.heading == "Inspections"]
        assert [s.heading for s in new.sections] == held
        old_values = [value for _, value in props(old) if value != "—"]
        assert [value for _, value in props(new)] == old_values  # same values, same order
        old_rows = [i for i in old.sections[-1].items if isinstance(i, TableRow)]
        new_rows = [i for i in new.sections[-1].items if isinstance(i, TableRow)]
        assert new.sections[-1].note == old.sections[-1].note
        for before, after in zip(old_rows, new_rows, strict=True):
            assert after.columns == ("Number", *before.columns)
            old_cells = [str(c).lower() for c in before.cells]  # "Pass" there, "pass" here
            assert [str(c).lower() for c in after.cells[1:]] == old_cells
        assert lint(new) == []
        assert all(len(line) <= 80 for line in plain_lines(new, width=80))


def test_a_full_scaffold_has_the_hand_written_sections_in_their_order() -> None:
    register = scaffolds()
    client, rows = seeded()
    old = client.get_scaffold(PROJECT, next(r.key for r in rows if r.state == "Modify"))
    full = replace(
        old,
        row=replace(old.row, load_class="Light", request_key="P123-SR-0001"),
        for_key="IWP-1",
        modify_reason="Wider",
        dismantle_reason="Done",
    )
    hand = scaffold_text.detail_page(full, labels=LABELS)
    base = kit_detail(client, full.row.key)
    detail = KitDetail(
        row={
            **base.row,
            **asdict(full.row),
            "for_key": "IWP-1",
            "modify_reason": "Wider",
            "dismantle_reason": "Done",
        },
        children=base.children,
    )
    new = kit_ui.page(register, detail, LABELS, technical=False)
    headings = ["Status", "Where", "Use", "Reasons", "Inspections"]
    assert [s.heading for s in new.sections] == [s.heading for s in hand.sections] == headings
    renamed = {"Requested from": "Request", "Serves": "For"}
    assert props(new) == [(renamed.get(label, label), value) for label, value in props(hand)]


def test_a_record_with_no_sections_has_one_group() -> None:
    row = {"key": "G-1", "note": "ok", "size": 2}
    page = kit_ui.page(gadget(), KitDetail(row=row, children={}), LABELS, technical=False)
    assert [s.heading for s in page.sections] == ["Details", "Parts"]


def test_a_panel_has_a_summary_and_cuts_the_children_and_an_id_never_shows() -> None:
    register = scaffolds()
    row = {"id": RECORD, "version": 4, "key": "P1-SCF-0001", "subject": "S", "state": "In Use"}
    row["tag"] = "green"
    inspections = [
        {"id": RECORD, "key": f"I{n}", "inspected_on": "2026-01-01", "inspector": "user:uma"}
        for n in range(5)
    ]
    detail = KitDetail(row=row, children={"inspections": inspections})
    full = kit_ui.page(register, detail, LABELS, technical=False)
    panel = kit_ui.page(register, detail, LABELS, technical=False, panel=True)
    assert full.summary == ""
    assert panel.summary == "Tag green"
    assert "… 2 more (Enter for all)" in plain_lines(panel)
    assert "Uma Field" in "\n".join(plain_lines(full))
    for technical in (False, True):
        text = "\n".join(plain_lines(kit_ui.page(register, detail, LABELS, technical=technical)))
        assert RECORD not in text
        assert ("user:uma" in text) is technical
        assert ("Version" in text) is technical


# --- a hand-written register: every column kind and input kind --------------------------------


def _column(name: str, kind: Any = "text", source: Any = "typed", column: str = "") -> ColumnIR:
    return ColumnIR(
        name=name,
        label=name.replace("_", " ").capitalize(),
        source=source,
        column=column or name,
        kind=kind,
    )


COLUMNS = (
    _column("key", source="envelope"),
    _column("subject", source="envelope", column="title"),
    _column("state", "state", "envelope", "status"),
    _column("note"),
    _column("size", "int"),
    _column("weight", "decimal"),
    _column("fragile", "bool"),
    _column("due_on", "date"),
    _column("seen_at", "datetime"),
    _column("grade", "enum"),
    _column("owner", "actor"),
    _column("parent", source="ref_key", column="parent_id"),
)

INPUTS = (
    InputIR(name="line", label="Line", kind="line", required=True),
    InputIR(name="text", label="Text", kind="text"),
    InputIR(name="size", label="Size", kind="int"),
    InputIR(name="weight", label="Weight", kind="decimal"),
    InputIR(name="fragile", label="Fragile", kind="bool"),
    InputIR(name="sure", label="Sure", kind="bool", required=True),
    InputIR(name="due_on", label="Due on", kind="date"),
    InputIR(name="seen_at", label="Seen at", kind="datetime"),
    InputIR(name="grade", label="Grade", kind="choice", choices=("a", "b")),
    InputIR(name="parent", label="Parent", kind="record", record_types=("gadget.Gadget",)),
)


class MakeGadget(KitCommand):
    line: str
    text: str | None = None
    size: int | None = None
    weight: str | None = None
    fragile: bool | None = None
    sure: bool = False
    due_on: str | None = None
    seen_at: str | None = None
    grade: str | None = None
    parent: str | None = None


class PolishGadget(KitCommand):
    gadget: RecordId  # a custom act: no expected_version


def _command(name: str, label: str, **more: Any) -> CommandIR:
    values: dict[str, Any] = {
        "kind": "act",
        "record": "Gadget",
        "word": "gadget.act",
        "doc": "",
        "inputs": (),
        "target": "gadget",
        **more,
    }
    return CommandIR(name=name, label=label, **values)


def gadget_kit(*commands: CommandIR, filters: tuple[FilterIR, ...] = ()) -> KitModule:
    record = RecordIR(
        name="Gadget",
        record_type="gadget.Gadget",
        table="cur_gadget_gadget",
        view="v_gadget_gadget",
        noun="gadget",
        plural="gadgets",
        hidden=Hidden(kind="open", reason="test"),
        slug="gadgets",
        view_word="gadget.view",
        columns=COLUMNS,
        filters=filters,
        lists=(ListIR(name="all", label="Gadgets", columns=tuple(c.name for c in COLUMNS)),),
        detail=tuple(c.name for c in COLUMNS),
        children=(ChildIR("parts", "Parts", "cur_gadget_part", "gadget_id", (COLUMNS[3],), ()),),
    )
    return KitModule(
        name="gadget", projector="gadget", records=(record,), events=(), commands=commands
    )


def gadget(*commands: CommandIR, filters: tuple[FilterIR, ...] = ()) -> Register:
    kit = gadget_kit(*commands, filters=filters)
    return Register(kit=kit, record=kit.records[0])


@dataclass
class _Row:
    model: type[KitCommand]


@pytest.fixture
def models(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(kit_ui, "module_commands", lambda: (_Row(MakeGadget), _Row(PolishGadget)))


FULL = {
    "key": "G-1",
    "subject": "Valve",
    "state": "in_progress",
    "note": "ok",
    "size": 0,
    "weight": "2.50",
    "fragile": False,
    "due_on": "2026-11-03",
    "seen_at": "2026-10-09T09:05:00.000000Z",
    "grade": "not_applicable",
    "owner": "user:uma",
    "parent": "G-0",
}


def test_every_column_kind_reads_in_words() -> None:
    register = gadget()
    assert kit_ui.cells(register, FULL, LABELS) == (
        "G-1",
        "Valve",
        "in progress",
        "ok",
        "0",
        "2.50",
        "no",
        "2026-11-03",
        "2026-10-09 09:05",
        "not applicable",
        "Uma Field",
        "G-0",
    )
    assert kit_ui.cells(register, {}, LABELS) == ("—",) * len(COLUMNS)


def test_an_empty_value_is_left_out_of_the_page() -> None:
    row = {"key": "G-1", "subject": "Valve", "state": "new", "note": "  ", "size": 0}
    page = kit_ui.page(gadget(), KitDetail(row=row, children={}), LABELS, technical=False)
    assert page.identity == "G-1 · Valve"
    assert page.state == "new"
    assert props(page) == [("Size", "0")]
    assert page.sections[-1].note == "No parts yet"
    bare = kit_ui.page(
        gadget(), KitDetail(row={"key": "G-2"}, children={}), LABELS, technical=False
    )
    assert [s.heading for s in bare.sections] == ["Parts"]


def test_the_flag_count_follows_the_terms() -> None:
    def flag(name: str, *terms: Term) -> FilterIR:
        return FilterIR(name=name, label=name.capitalize(), kind="flag", terms=terms)

    def typed(column: str, op: Any, *values: Any, today: bool = False) -> Term:
        return Term(source="typed", column=column, op=op, values=values, today=today)

    register = gadget(
        filters=(
            flag("eq", typed("fragile", "eq", True)),
            flag("ne", typed("note", "ne", "ok")),
            flag("member", typed("grade", "in", "a", "b")),
            flag("small", typed("size", "lt", 3)),
            flag("most", typed("size", "lte", 10)),
            flag("heavy", typed("weight", "gt", 9)),
            flag("big", typed("size", "gte", 10)),
            flag("unnoted", typed("note", "null")),
            flag("owned", typed("owner", "not_null")),
            flag("late", typed("due_on", "lt", today=True)),
            flag("elsewhere", typed("not_a_column", "null")),
        )
    )
    rows: list[dict[str, Any]] = [
        {"note": "ok", "size": 10, "weight": "10.5", "fragile": True, "due_on": TODAY},
        {"note": None, "size": 2, "weight": "2", "grade": "b", "due_on": "2026-01-01"},
    ]
    said = kit_ui.summary(register, rows, 2, today=TODAY)
    assert said == ("2 gadgets; 1 eq; 1 member; 1 small; 2 most; 1 heavy; 1 big; 1 unnoted; 1 late")
    assert kit_ui.summary(register, rows[:1], 1, today=TODAY).startswith("1 gadget; ")


def test_every_input_kind_has_its_form_field() -> None:
    (row,) = kit_ui.create_rows(
        gadget(_command("MakeGadget", "Make a gadget", kind="create", target="", inputs=INPUTS))
    )
    assert (row.command, row.variant, row.page, row.view_word, row.label) == (
        "MakeGadget",
        "",
        "gadgets",
        "gadget.view",
        "Make a gadget",
    )
    got = [(f.name, f.label, f.kind, f.choices, f.required) for f in row.fields]
    yes_no = ("yes", "no")
    assert got == [
        ("line", "Line", "line", (), True),
        ("text", "Text", "text", (), False),
        ("size", "Size", "number", (), False),
        ("weight", "Weight", "number", (), False),
        ("fragile", "Fragile", "choice", ("—", *yes_no), False),
        ("sure", "Sure", "choice", yes_no, True),
        ("due_on", "Due on", "date", (), False),
        ("seen_at", "Seen at (YYYY-MM-DDTHH:MM+HH:MM)", "line", (), False),
        ("grade", "Grade", "choice", ("—", "a", "b"), False),
        ("parent", "Parent", "record", (), False),
    ]
    assert row.fields[-1].record_types == ("gadget.Gadget",)
    assert row.fields[4].default == "—"


def _blank() -> dict[str, str]:
    return {
        **{f.name: "" for f in INPUTS},
        "line": "x",
        "sure": "yes",
        "fragile": "—",
        "grade": "—",
    }


def test_build_leaves_a_blank_out_and_reads_the_rest(models: None) -> None:
    (row,) = kit_ui.create_rows(
        gadget(_command("MakeGadget", "Make", kind="create", target="", inputs=INPUTS))
    )
    made = row.build(_blank())
    assert isinstance(made, MakeGadget)
    assert made.model_fields_set == {"actor", "source", "scope", "line", "sure"}
    made = row.build({**_blank(), "size": "7", "fragile": "no", "parent": RECORD})
    assert isinstance(made, MakeGadget)
    assert (made.size, made.fragile, made.parent) == (7, False, RECORD)


@pytest.mark.parametrize(
    ("name", "typed", "said"),
    [
        ("due_on", "3 Nov 2026", "Due on takes a date, YYYY-MM-DD"),
        ("seen_at", "2027-02-03T09:15", "Seen at takes a date and time with its zone"),
        ("size", "many", "Size takes a whole number"),
        ("line", "  ", "Line is required"),
    ],
)
def test_a_wrong_answer_reaches_the_person_as_its_text(
    models: None, name: str, typed: str, said: str
) -> None:
    (row,) = kit_ui.create_rows(
        gadget(_command("MakeGadget", "Make", kind="create", target="", inputs=INPUTS))
    )
    with pytest.raises(AnswerError) as caught:
        row.build({**_blank(), name: typed})
    assert isinstance(caught.value, CLIENT_ERRORS)  # a screen shows it instead of crashing
    assert describe_error(caught.value).startswith(said)
    if typed.strip():
        assert typed not in describe_error(caught.value)


def test_a_custom_act_without_a_version_field_builds(models: None) -> None:
    rows = kit_ui.action_rows(gadget(_command("PolishGadget", "Polish", kind="custom")))
    made = rows["PolishGadget"].build({}, RECORD, 3)
    assert isinstance(made, PolishGadget)
    assert made.gadget == RECORD


def test_a_command_with_a_json_input_has_no_row() -> None:
    json_input = InputIR(name="lines", label="Lines", kind="json")
    register = gadget(
        _command("MakeGadget", "Make", kind="create", target="", inputs=(json_input,)),
        _command("LoadGadget", "Load", inputs=(json_input,)),
        _command("PolishGadget", "Load polish"),
    )
    assert kit_ui.create_rows(register) == ()
    rows = kit_ui.action_rows(register)
    assert list(rows) == ["PolishGadget"]
    assert rows["PolishGadget"].key == "l"  # the command with no row takes no key


# --- keys -------------------------------------------------------------------------------------


def _choice(name: str) -> FilterIR:
    term = Term(source="typed", column="note", op="eq")
    return FilterIR(name=name, label=name, kind="choice", terms=(term,))


def test_filter_keys_skip_reserved_and_taken_letters() -> None:
    register = gadget(filters=tuple(_choice(n) for n in ("note", "nn", "open", "o", "v")))
    # n, p and v are reserved; "nn" has no free letter and takes the next from a
    assert dict(kit_ui.filter_keys(register)) == {
        "note": "o",
        "nn": "a",
        "open": "e",
        "o": "b",
        "v": "c",
    }


def test_action_keys_skip_reserved_filter_and_earlier_keys() -> None:
    register = gadget(
        _command("A", "Note it"),
        _command("B", "Note it"),
        _command("C", "nxv"),
        filters=(_choice("open"),),
    )
    assert {n: r.key for n, r in kit_ui.action_rows(register).items()} == {
        "A": "t",  # n is reserved, o is the filter's
        "B": "e",
        "C": "a",  # n, x and v are reserved
    }


def test_when_the_letters_run_out_the_row_has_no_key() -> None:
    names = [f"C{i}" for i in range(len(ascii_lowercase))]
    register = gadget(*(_command(name, "Zed") for name in names))
    rows = kit_ui.action_rows(register)
    assert list(rows) == names
    keys = [row.key for row in rows.values()]
    free = set(ascii_lowercase) - set(kit_ui.RESERVED_KEYS)
    taken = [k for k in keys if k]
    assert sorted(taken) == sorted(free)
    assert keys == [*taken, *[""] * (len(names) - len(free))]


# --- the installed scaffold register and the two tables ---------------------------------------


def test_scaffold_keys_and_rows() -> None:
    register = scaffolds()
    assert dict(kit_ui.filter_keys(register)) == {"state": "s", "tag": "t", "overdue": "o"}
    rows = kit_ui.action_rows(register)
    assert list(rows) == [c.name for c in register.acts]
    keys = [r.key for r in rows.values()]
    assert len(set(keys)) == len(keys) and "" not in keys
    assert not set(keys) & {*kit_ui.RESERVED_KEYS, "s", "t", "o"}
    assert (rows["DesignScaffold"].key, rows["ErectScaffold"].key) == ("d", "a")
    assert rows["TagScaffoldGreen"].confirm == "Tag this scaffold green, safe to use?"
    assert rows["DesignScaffold"].confirm is None
    assert [c.command for c in kit_ui.create_rows(register)] == ["RegisterScaffold"]


def test_scaffold_builds_the_module_commands() -> None:
    register = scaffolds()
    table = {row.model.__name__: row.model for row in module_commands()}
    rows = kit_ui.action_rows(register)
    made = rows["ModifyScaffold"].build({"reason": "Wider"}, RECORD, 3)
    assert type(made) is table["ModifyScaffold"]
    assert made.model_dump(include={"scaffold", "expected_version", "reason"}) == {
        "scaffold": RECORD,
        "expected_version": 3,
        "reason": "Wider",
    }
    inspected = rows["InspectScaffold"].build(
        {"note": "", "result": "fail", "at": "2026-01-31T14:30+01:00"}, RECORD, 1
    )
    assert inspected.model_dump()["result"] == "fail"
    with pytest.raises(AnswerError, match="with its zone"):
        rows["InspectScaffold"].build({"result": "fail", "at": "2026-01-31"}, RECORD, 1)
    with pytest.raises(ValidationError):
        rows["ModifyScaffold"].build({"reason": "x" * 301}, RECORD, 3)
    (create,) = kit_ui.create_rows(register)
    registered = create.build({"request_id": RECORD, "title": "North", "location_text": ""})
    assert type(registered) is table["RegisterScaffold"]
    assert registered.model_dump()["location_text"] is None


def test_the_hand_written_rows_come_first_and_the_registers_after() -> None:
    assert kit_ui.find_action("CloseTechnical") is ACTION_UI["CloseTechnical"]
    assert (
        kit_ui.find_create("RaiseRequisition", "labor") is CREATE_UI[("RaiseRequisition", "labor")]
    )
    found = kit_ui.find_action("DesignScaffold")
    assert found is not None and found.key == "d"
    create = kit_ui.find_create("RegisterScaffold", "")
    assert create is not None and create.page == "scaffolds"
    assert kit_ui.find_create("RegisterScaffold", "labor") is None
    assert kit_ui.find_action("RegisterScaffold") is None
    assert kit_ui.find_action("NoSuchCommand") is None
    assert kit_ui.find_create("NoSuchCommand", "") is None


def test_find_reads_whatever_modules_are_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    kit = gadget_kit(_command("PolishGadget", "Polish"))
    spec = ModuleSpec(
        name="gadget", record_types=frozenset({"gadget.Gadget"}), kit=kit, projectors=list
    )
    with use_modules([spec]):
        assert kit_ui.find_action("PolishGadget") is not None
        assert kit_ui.find_action("DesignScaffold") is None
    # a hand-written row wins over a register's row of the same name
    monkeypatch.setattr(kit_ui, "ACTION_UI", {"PolishGadget": ACTION_UI["CloseTechnical"]})
    with use_modules([spec]):
        assert kit_ui.find_action("PolishGadget") is ACTION_UI["CloseTechnical"]


def test_a_hand_written_create_row_wins_over_a_registers(monkeypatch: pytest.MonkeyPatch) -> None:
    kit = gadget_kit(_command("MakeGadget", "Make", kind="create", target=""))
    spec = ModuleSpec(
        name="gadget", record_types=frozenset({"gadget.Gadget"}), kit=kit, projectors=list
    )
    hand = CREATE_UI[("RaiseRequisition", "labor")]  # stands for a row of the same command
    with use_modules([spec]):
        made = kit_ui.find_create("MakeGadget", "")
        assert made is not None and made.command == "MakeGadget"
        monkeypatch.setattr(kit_ui, "CREATE_UI", {("MakeGadget", ""): hand})
        assert kit_ui.find_create("MakeGadget", "") is hand


@pytest.mark.parametrize("op", ["lt", "gt"])
def test_without_a_day_a_flag_on_the_day_counts_no_row(op: Any) -> None:
    """An older server sends no day: nothing is judged against an empty one, and the other
    flags still count."""
    day = Term(source="typed", column="due_on", op=op, values=(), today=True)
    other = Term(source="typed", column="size", op="gte", values=(1,))
    register = gadget(
        filters=(
            FilterIR(name="day", label="Day", kind="flag", terms=(other, day)),
            FilterIR(name="sized", label="Sized", kind="flag", terms=(other,)),
        )
    )
    rows: list[dict[str, Any]] = [{"size": 2, "due_on": "2026-01-01"}]
    assert kit_ui.summary(register, rows, 1, today="") == "1 gadget; 1 sized"
