"""The kit compiler: scaffold byte for byte, the drift check, one line per problem (C1 to C8)."""

from __future__ import annotations

import copy
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tl_schema import generate as schema_generate
from tl_schema.kit import generate
from tl_schema.kit.compile import compile_kit
from tl_schema.kit.ir import FilterIR, Term
from tl_schema.kit.load import KitSpecError, ModuleSource, load_module, parse_spec
from tl_schema.kit.render import render
from tl_schema.modules import module_roots

REPO = Path(__file__).resolve().parents[3]
OUTPUT = Path("packages/tl-modules/scaffold/src/tl_mod_scaffold/_kit.py")


def _source(repo: Path) -> ModuleSource:
    (root,) = [r for r in module_roots(repo / "schema" / "core") if r.name == "scaffold"]
    return load_module(root, repo / "schema" / "fixtures" / "workflows")


@pytest.fixture(scope="module")
def scaffold() -> ModuleSource:
    return _source(REPO)


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """A repository holding the schema of core and scaffold, the workflows and the package."""
    for part in ("schema/core", "schema/modules/scaffold", "schema/fixtures/workflows"):
        shutil.copytree(REPO / part, tmp_path / part)
    (tmp_path / OUTPUT).parent.mkdir(parents=True)
    return tmp_path


def test_scaffold_is_byte_equal_and_stable() -> None:
    first = generate.outputs(REPO)
    committed = (REPO / OUTPUT).read_bytes()
    assert first[REPO / OUTPUT].encode() == committed
    assert generate.outputs(REPO) == first


def test_check_reports_missing_differs_and_stale(tree: Path) -> None:
    name = OUTPUT.as_posix()
    assert generate.problems(tree) == [f"missing: {name}"]
    generate.write(tree, generate.outputs(tree))
    assert generate.problems(tree) == []
    assert (tree / OUTPUT).read_bytes() == (REPO / OUTPUT).read_bytes()
    (tree / OUTPUT).write_text((tree / OUTPUT).read_text() + "\n# hand edit\n")
    assert generate.problems(tree) == [f"differs: {name}"]
    (tree / "schema/modules/scaffold/kit.yaml").unlink()
    assert generate.problems(tree) == [f"stale: {name}"]
    generate.write(tree, generate.outputs(tree))
    assert not (tree / OUTPUT).exists()


def test_a_module_without_a_package_is_a_problem(tree: Path) -> None:
    shutil.rmtree(tree / "packages")
    with pytest.raises(KitSpecError) as caught:
        generate.outputs(tree)
    assert caught.value.problems == [
        "schema/modules/scaffold/kit.yaml: module: no package directory "
        "packages/tl-modules/scaffold/src/tl_mod_scaffold"
    ]


def test_two_errors_give_two_lines_and_no_file(
    tree: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    spec = tree / "schema/modules/scaffold/kit.yaml"
    text = spec.read_text().replace("move: erect\n", "move: erct\n")
    word = "word: scaffold.design\n"
    spec.write_text(text.replace(word, word + "    colour: 1\n"))
    _point_main_at(tree, monkeypatch)
    for argv in ([], ["--check"]):
        assert schema_generate.main(argv) == 1
        err = capsys.readouterr().err.splitlines()
        assert err == [
            "schema/modules/scaffold/kit.yaml: commands.DesignScaffold.colour: unknown key",
            "schema/modules/scaffold/kit.yaml: commands.ErectScaffold.move: no transition 'erct'",
        ]
    assert not (tree / OUTPUT).exists()
    assert not (tree / "out").exists()


def _point_main_at(tree: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``main`` with no flags works on ``tree``; the schema generators are left out."""
    monkeypatch.setattr(schema_generate, "SCHEMA_DIR", tree / "schema" / "core")
    monkeypatch.setattr(schema_generate, "GENERATED_DIR", tree / "out")
    monkeypatch.setattr(schema_generate, "outputs", lambda _dir: {"a.txt": "a\n"})


def test_main_writes_and_checks_the_kit_files_only_without_directory_flags(
    tree: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _point_main_at(tree, monkeypatch)
    assert schema_generate.main(["--out", str(tree / "elsewhere")]) == 0
    assert schema_generate.main(["--schema-dir", str(tree / "schema" / "core")]) == 0
    assert not (tree / OUTPUT).exists()
    assert schema_generate.main(["--check"]) == 1
    assert f"missing: {OUTPUT.as_posix()}" in capsys.readouterr().err
    assert schema_generate.main([]) == 0
    assert (tree / OUTPUT).read_bytes() == (REPO / OUTPUT).read_bytes()
    assert schema_generate.main(["--check"]) == 0


def test_importing_the_package_needs_neither_linkml_nor_ruff() -> None:
    code = (
        "import sys, tl_schema.kit, tl_schema.kit.ir;"
        "print(any(m.startswith(('linkml', 'ruff')) for m in sys.modules))"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "False"


def test_a_duplicate_key_is_refused_with_its_path() -> None:
    value, problems = parse_spec("commands:\n  A: {word: x}\n  A: {word: y}\nkit: 1\nkit: 1\n")
    assert problems == [
        "kit.yaml: commands.A: duplicate key",
        "kit.yaml: kit: duplicate key",
    ]
    assert value["kit"] == 1
    with pytest.raises(KitSpecError, match="kit.yaml: line 3: not readable YAML"):
        parse_spec("a: 1\nb: [\n")


# --- one wrong spec per rule and per grammar table -----------------------------------------------

Edit = Callable[[dict[str, Any]], None]


def put(path: str, value: Any) -> Edit:
    """Set ``a/b/c`` (``/`` because event types hold dots)."""

    def edit(spec: dict[str, Any]) -> None:
        *parents, last = path.split("/")
        node: Any = spec
        for part in parents:
            node = node[int(part)] if isinstance(node, list) else node[part]
        node[last] = value

    return edit


def drop(path: str) -> Edit:
    def edit(spec: dict[str, Any]) -> None:
        *parents, last = path.split("/")
        node: Any = spec
        for part in parents:
            node = node[int(part)] if isinstance(node, list) else node[part]
        del node[last]

    return edit


R = "records/Scaffold"
E = "events"
C = "commands"
COPY = "events/Scaffold.Inspected/1"

CASES: list[tuple[str, Edit, str]] = [
    # the export mode and its word (P2-KIT-K1)
    (
        "export-mode",
        put("records/Scaffold/export", "api"),
        "records.Scaffold.export: is all, cli or none",
    ),
    (
        "export-word-no-slug",
        lambda spec: (
            drop("records/Scaffold/slug")(spec),
            put("records/Scaffold/export_word", "scaffold.design")(spec),
        ),
        "records.Scaffold.export_word: needs a slug",
    ),
    (
        "export-word-none",
        lambda spec: (
            put("records/Scaffold/export", "none")(spec),
            put("records/Scaffold/export_word", "scaffold.design")(spec),
        ),
        "records.Scaffold.export_word: there is no export to guard",
    ),
    (
        "view-word-company",
        put("records/Scaffold/view_word", "company"),
        "records.Scaffold.view_word: names a platform word; use a word of the module, or user",
    ),
    (
        "export-word-company",
        put("records/Scaffold/export_word", "company"),
        "records.Scaffold.export_word: names a platform word; use a word of the module, or user",
    ),
    (
        "export-word-admin",
        put("records/Scaffold/export_word", "admin"),
        "records.Scaffold.export_word: names a platform word; use a word of the module, or user",
    ),
    # the grammar tables: unknown keys and missing required keys
    ("top-unknown", put("extra", 1), "extra: unknown key"),
    ("top-missing", drop("kit"), "kit: missing required key"),
    ("top-version", put("kit", 2), "kit: must be 1"),
    ("top-module", put("module", "other"), "module: must be 'scaffold', the directory it is in"),
    ("record-unknown", put(f"{R}/colour", 1), "records.Scaffold.colour: unknown key"),
    ("record-missing", drop(f"{R}/noun"), "records.Scaffold.noun: missing required key"),
    (
        "hidden-unknown",
        put(f"{R}/hidden/by", "x"),
        "records.Scaffold.hidden.by: unknown key",
    ),
    (
        "hidden-two",
        put(f"{R}/hidden", {"own_class": "tag", "open": "why"}),
        "records.Scaffold.hidden: must be one of own_class, with_record (with or without root), "
        "open",
    ),
    (
        "column-unknown",
        put(f"{R}/columns/tag/width", 3),
        "records.Scaffold.columns.tag.width: unknown key",
    ),
    (
        "column-missing",
        drop(f"{R}/columns/gridline/label"),
        "records.Scaffold.columns.gridline.label: missing required key",
    ),
    (
        "list-missing",
        drop(f"{R}/lists/due/columns"),
        "records.Scaffold.lists.due.columns: missing required key",
    ),
    (
        "child-unknown",
        put(f"{R}/children/inspections/sort", 1),
        "records.Scaffold.children.inspections.sort: unknown key",
    ),
    (
        "event-unknown",
        put(f"{E}/Scaffold.Designed/upsert", 1),
        "events.Scaffold.Designed.upsert: unknown key",
    ),
    (
        "command-unknown",
        put(f"{C}/ModifyScaffold/colour", 1),
        "commands.ModifyScaffold.colour: unknown key",
    ),
    (
        "command-missing",
        drop(f"{C}/ModifyScaffold/word"),
        "commands.ModifyScaffold.word: missing required key",
    ),
    (
        "input-missing",
        drop(f"{C}/ModifyScaffold/inputs/reason/label"),
        "commands.ModifyScaffold.inputs.reason.label: missing required key",
    ),
    # a key that is there has a value
    (
        "null-with-record",
        put(f"{R}/hidden/with_record", None),
        "records.Scaffold.hidden.with_record: has no value",
    ),
    (
        "null-own-class",
        put(f"{R}/hidden", {"own_class": None}),
        "records.Scaffold.hidden.own_class: has no value",
    ),
    (
        "null-open",
        put(f"{R}/hidden", {"open": None}),
        "records.Scaffold.hidden.open: has no value",
    ),
    (
        "null-root",
        put("records/ScaffoldInspection/hidden/root", None),
        "records.ScaffoldInspection.hidden.root: has no value",
    ),
    (
        "section-twice",
        put(f"{R}/detail", {"Status": ["tag"], "Where": ["tag"]}),
        "records.Scaffold.detail: shows a column in two sections",
    ),
    (
        "section-empty",
        put(f"{R}/detail/Where", []),
        "records.Scaffold.detail.Where: is a section with no title or no column",
    ),
    (
        "section-column",
        put(f"{R}/detail/Where", ["nowhere"]),
        "records.Scaffold.detail.Where: no column 'nowhere'",
    ),
    ("section-null", put(f"{R}/detail/Use", None), "records.Scaffold.detail.Use: has no value"),
    ("null-view-word", put(f"{R}/view_word", None), "records.Scaffold.view_word: has no value"),
    ("null-noun", put(f"{R}/noun", None), "records.Scaffold.noun: has no value"),
    (
        "null-label",
        put(f"{R}/columns/tag/label", None),
        "records.Scaffold.columns.tag.label: has no value",
    ),
    ("null-column", put(f"{R}/columns/tag", None), "records.Scaffold.columns.tag: has no value"),
    (
        "null-word",
        put(f"{C}/ModifyScaffold/word", None),
        "commands.ModifyScaffold.word: has no value",
    ),
    (
        "null-input",
        put(f"{C}/ModifyScaffold/inputs/reason", None),
        "commands.ModifyScaffold.inputs.reason: has no value",
    ),
    (
        "null-set",
        put(f"{E}/Scaffold.Released/set", {"tag": None}),
        "events.Scaffold.Released.set.tag: has no value",
    ),
    # names the generated model already uses
    *[
        (
            f"name-{name}",
            put(f"{C}/RemoveScaffold/inputs/{name}", {"label": "X", "max": 5}),
            f"commands.RemoveScaffold.inputs.{name}: '{name}' is taken by the generated model",
        )
        for name in ("model_config", "model_thing", "str", "json", "schema")
    ],
    (
        "name-target",
        put(f"{C}/RemoveScaffold/target", "dict"),
        "commands.RemoveScaffold.target: 'dict' is taken by the generated model",
    ),
    (
        "name-keyword",
        put(f"{C}/RemoveScaffold/target", "class"),
        "commands.RemoveScaffold.target: 'class' is not a name (lower-case letters, digits, _)",
    ),
    (
        "c2-set-and-add",
        put(f"{E}/Scaffold.Inspected/0/add", {"tagged_on": 1}),
        "events.Scaffold.Inspected[0].add.tagged_on: 'tagged_on' is also set by this update",
    ),
    (
        "c2-copied-and-add",
        put(f"{E}/Scaffold.Inspected/0/add", {"next_due_on": 1}),
        "events.Scaffold.Inspected[0].add.next_due_on: 'next_due_on' is also set by this update",
    ),
    (
        "c4-empty-from",
        put(f"{C}/InspectScaffold/from", []),
        "commands.InspectScaffold.from: names no state",
    ),
    (
        "c4-empty-from-map",
        put(f"{C}/TagScaffoldGreen/from", []),
        "commands.TagScaffoldGreen.from: names no state",
    ),
    (
        "c6-optional-input",
        put(f"{C}/ModifyScaffold/inputs/reason/required", False),
        "commands.ModifyScaffold.inputs.reason: is optional but the event field it fills is "
        "required",
    ),
    # C1: the implicit fields
    (
        "c1-set",
        put(f"{E}/Scaffold.Modified/set/gridline", "payload.record_id"),
        "events.Scaffold.Modified.set.gridline: 'record_id' is the engine's",
    ),
    (
        "c1-unused",
        put(f"{E}/Scaffold.Designed/unused", ["note", "at"]),
        "events.Scaffold.Designed.unused: 'at' is the engine's",
    ),
    (
        "c1-computed",
        put(f"{C}/ErectScaffold/computed", ["next_due_on", "feed_policy"]),
        "commands.ErectScaffold.computed: 'feed_policy' is the engine's",
    ),
    # C2: same name, explicit entries
    (
        "c2-owned",
        put(f"{E}/Scaffold.Released/set", {"last_seq": "seq"}),
        "events.Scaffold.Released.set.last_seq: 'last_seq' is set by the kit",
    ),
    # C3: columns
    (
        "c3-no-column",
        put(f"{R}/columns/colour", {"label": "Colour"}),
        "records.Scaffold.columns.colour: no column 'colour' in cur_scaffold_scaffold",
    ),
    (
        "c3-id",
        put(f"{R}/columns/request_id", {"label": "Request"}),
        "records.Scaffold.columns.request_id: 'request_id' is an id: show it through ref_key or "
        "ref_title",
    ),
    (
        "c3-id-by-column",
        put(f"{R}/columns/location/column", "for_record_id"),
        "records.Scaffold.columns.location: 'for_record_id' is an id: show it through ref_key or "
        "ref_title",
    ),
    # C4: states
    (
        "c4-transition",
        put(f"{C}/ErectScaffold/move", "erct"),
        "commands.ErectScaffold.move: no transition 'erct'",
    ),
    (
        "c4-from",
        put(f"{C}/InspectScaffold/from", ["Erecting", "Gone"]),
        "commands.InspectScaffold.from: no state 'Gone'",
    ),
    (
        "c4-map",
        put(f"{C}/TagScaffoldGreen/move/Modify", "release"),
        "commands.TagScaffoldGreen.move.Modify: transition 'release' does not take state 'Modify'",
    ),
    (
        "c4-no-states",
        drop(f"{C}/InspectScaffold/from"),
        "commands.InspectScaffold.from: missing required key (no move names the states)",
    ),
    (
        "c4-act-without-workflow",
        put(
            f"{C}/SignInspection",
            {
                "act": "ScaffoldInspection",
                "word": "scaffold.inspect",
                "label": "Sign",
                "doc": "Sign the inspection.",
                "event": "Scaffold.Released",
            },
        ),
        "commands.SignInspection.act: record 'ScaffoldInspection': the record has no states, so no "
        "act is ever allowed",
    ),
    # C5: inputs
    (
        "c5-length",
        drop(f"{C}/ModifyScaffold/inputs/reason/max"),
        "commands.ModifyScaffold.inputs.reason.max: missing required key (no column pattern gives "
        "a length)",
    ),
    (
        "c5-record-state",
        put(f"{C}/RegisterScaffold/inputs/request_id/in", ["Approved", "Lost"]),
        "commands.RegisterScaffold.inputs.request_id.in: no state 'Lost' of "
        "'requisitions.ScaffoldRequest'",
    ),
    (
        "c5-kind",
        put(f"{C}/ModifyScaffold/inputs/reason/kind", "money"),
        "commands.ModifyScaffold.inputs.reason.kind: no kind 'money'",
    ),
    # C6: every field is accounted for
    (
        "c6-unused",
        drop(f"{E}/Scaffold.Designed/unused"),
        "events.Scaffold.Designed: payload field 'note' is not kept and not under unused",
    ),
    (
        "c6-required-event-field",
        put(f"{C}/ErectScaffold/computed", []),
        "commands.ErectScaffold: required event field 'next_due_on' is no input and not computed",
    ),
    (
        "c6-required-column",
        drop(f"{COPY}/set/inspector"),
        "events.Scaffold.Inspected[1]: required column 'inspector' of "
        "cur_scaffold_scaffold_inspection has no source",
    ),
    (
        "c6-input",
        put(f"{C}/ModifyScaffold/inputs/extra", {"label": "Extra", "max": 5}),
        "commands.ModifyScaffold.inputs.extra: is not copied, the title, a link's end or read by "
        "a hook",
    ),
    # C7: references
    (
        "c7-column",
        put(f"{E}/Scaffold.Modified/set/colour", "payload.reason"),
        "events.Scaffold.Modified.set.colour: no column 'colour' in cur_scaffold_scaffold",
    ),
    (
        "c7-payload",
        put(f"{E}/Scaffold.Modified/set/gridline", "payload.why"),
        "events.Scaffold.Modified.set.gridline: no payload field 'why'",
    ),
    (
        "c7-record",
        put(f"{C}/ModifyScaffold/act", "Ladder"),
        "commands.ModifyScaffold.act: no record 'Ladder'",
    ),
    (
        "c7-event",
        put(f"{C}/ModifyScaffold/event", "Scaffold.Painted"),
        "commands.ModifyScaffold.event: no event 'Scaffold.Painted' in the module",
    ),
    (
        "c7-relation",
        put(f"{C}/RegisterScaffold/links", [{"likes": "request_id"}]),
        "commands.RegisterScaffold.links[0]: no relation 'likes'",
    ),
    (
        "c7-input",
        put(f"{C}/RegisterScaffold/links", [{"belongs_to": "iwp_id"}]),
        "commands.RegisterScaffold.links[0]: no input 'iwp_id'",
    ),
    (
        "c7-slug",
        put(
            "records/ScaffoldInspection",
            {
                "noun": "inspection",
                "hidden": {"with_record": "scaffold_id"},
                "slug": "scaffolds",
                "view_word": "scaffold.view",
                "lists": {"all": {"label": "All", "columns": []}},
            },
        ),
        "records.ScaffoldInspection.slug: slug 'scaffolds' is used twice",
    ),
    (
        "c7-root",
        put("records/ScaffoldInspection/hidden/root", "Scaffold"),
        "records.ScaffoldInspection.hidden.root: record 'Scaffold' is not hidden by own_class",
    ),
    (
        "c7-tables",
        put(f"{E}/Scaffold.Designed/tables", ["cur_scaffold_scaffold"]),
        "events.Scaffold.Designed.tables: stands only beside custom: true",
    ),
    (
        "c7-generic",
        put(f"{R}/while_open", ["Delete"]),
        "records.Scaffold.while_open: no generic command 'Delete'",
    ),
    (
        "c7-list-column",
        put(f"{R}/lists/due/order", ["colour"]),
        "records.Scaffold.lists.due.order: no column 'colour'",
    ),
    (
        "c7-term-state",
        put(f"{R}/lists/due/where", [{"state": ["Up"]}]),
        "records.Scaffold.lists.due.where[0]: no state 'Up'",
    ),
]


@pytest.mark.parametrize("edit,expected", [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_a_wrong_spec_gives_its_line(scaffold: ModuleSource, edit: Edit, expected: str) -> None:
    spec = copy.deepcopy(scaffold.spec)
    edit(spec)
    with pytest.raises(KitSpecError) as caught:
        compile_kit(replace(scaffold, spec=spec))
    assert caught.value.problems == [f"kit.yaml: {expected}"]


def test_a_feed_policy_slot_needs_a_fixed_value(scaffold: ModuleSource) -> None:
    designed = scaffold.events["Scaffold.Designed"]
    slots = tuple(replace(s, equals_string=None) for s in designed.slots)
    events = {**scaffold.events, "Scaffold.Designed": replace(designed, slots=slots)}
    with pytest.raises(KitSpecError) as caught:
        compile_kit(replace(scaffold, events=events))
    assert caught.value.problems == [
        "kit.yaml: events.Scaffold.Designed: slot feed_policy needs an equals_string"
    ]


@pytest.mark.parametrize(
    "value",
    [None, 7, "text", [1], {"records": 3, "events": [], "commands": "x"}],
)
def test_a_wrong_shape_is_a_spec_error_and_not_a_crash(scaffold: ModuleSource, value: Any) -> None:
    with pytest.raises(KitSpecError):
        compile_kit(replace(scaffold, spec=value))


def test_every_value_replaced_by_junk_is_a_spec_error_or_accepted(
    scaffold: ModuleSource,
) -> None:
    """No edit of the grammar's shape may end in a traceback."""

    def paths(node: Any, at: tuple[Any, ...] = ()) -> Any:
        if isinstance(node, dict):
            items: Any = node.items()
        elif isinstance(node, list):
            items = enumerate(node)
        else:
            return
        for key, value in items:
            yield (*at, key)
            yield from paths(value, (*at, key))

    for path in paths(scaffold.spec):
        for junk in (None, 5, "zz", [], {}, [None], {None: None}):
            spec = copy.deepcopy(scaffold.spec)
            node: Any = spec
            for part in path[:-1]:
                node = node[part]
            node[path[-1]] = junk
            try:
                compile_kit(replace(scaffold, spec=spec))
            except KitSpecError:
                pass


def test_order_follows_the_file_and_sets_are_sorted(scaffold: ModuleSource) -> None:
    spec = copy.deepcopy(scaffold.spec)
    spec["records"]["Scaffold"]["while_open"] = ["VoidRecord", "AddLink"]
    spec["commands"] = dict(reversed(list(spec["commands"].items())))
    kit = compile_kit(replace(scaffold, spec=spec))
    assert kit.record("Scaffold").while_open == ("AddLink", "VoidRecord")
    assert [c.name for c in kit.commands] == list(spec["commands"])


def test_an_explicit_set_replaces_the_same_name_copy(scaffold: ModuleSource) -> None:
    spec = copy.deepcopy(scaffold.spec)
    spec["events"]["Scaffold.Erecting"]["set"] = {"next_due_on": {"const": "2026-01-01"}}
    spec["events"]["Scaffold.Erecting"]["unused"] = ["note", "next_due_on"]
    kit = compile_kit(replace(scaffold, spec=spec))
    (op,) = next(e for e in kit.events if e.event_type == "Scaffold.Erecting").ops
    assert [(n, v.source) for n, v in op.set] == [("next_due_on", "const")]


def test_the_export_keys_are_kept_and_their_defaults_render_nothing(
    scaffold: ModuleSource,
) -> None:
    """P2-KIT-K1: a register that says nothing, or writes the default, is unchanged."""
    plain = compile_kit(scaffold).record("Scaffold")
    assert (plain.export, plain.export_word) == ("all", "")
    spec = copy.deepcopy(scaffold.spec)
    spec["records"]["Scaffold"]["export"] = "all"
    written = compile_kit(replace(scaffold, spec=spec))
    assert written == compile_kit(scaffold)
    assert "export" not in render(written)
    spec["records"]["Scaffold"].update(export="cli", export_word="scaffold.design")
    kit = compile_kit(replace(scaffold, spec=spec))
    record = kit.record("Scaffold")
    assert (record.export, record.export_word) == ("cli", "scaffold.design")
    text = render(kit)
    assert 'export="cli"' in text and 'export_word="scaffold.design"' in text


@pytest.mark.parametrize(("key", "word"), [("view_word", "admin"), ("export_word", "user")])
def test_the_words_a_record_may_name(scaffold: ModuleSource, key: str, word: str) -> None:
    """P2-KIT-K1: of the platform words only ``company`` is refused as a view word."""
    spec = copy.deepcopy(scaffold.spec)
    spec["records"]["Scaffold"][key] = word
    record = compile_kit(replace(scaffold, spec=spec)).record("Scaffold")
    assert getattr(record, key) == word


def test_a_choice_on_a_reference_key_is_a_ref_filter(scaffold: ModuleSource) -> None:
    """P2-KIT-K1 G1: its term is on the typed column that holds the id; a ``ref_title`` stays
    refused."""
    spec = copy.deepcopy(scaffold.spec)
    record = spec["records"]["Scaffold"]
    record["filters"]["for_key"] = "choice"
    kit = compile_kit(replace(scaffold, spec=spec))
    found = next(f for f in kit.record("Scaffold").filters if f.name == "for_key")
    assert found == FilterIR("for_key", "For", "ref", (Term("typed", "for_record_id", "eq"),))
    assert 'kind="ref"' in render(kit)
    record["columns"]["for_key"] = {"label": "For", "ref_title": "for_record_id"}
    with pytest.raises(KitSpecError) as refused:
        compile_kit(replace(scaffold, spec=spec))
    assert "'for_key' is a reference and cannot be compared" in str(refused.value)
