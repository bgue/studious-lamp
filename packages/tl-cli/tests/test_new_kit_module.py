"""P2-KIT-S11: ``tl new module NAME --kit`` and the conformance suite, on a generated module.

Exit criterion E4: the generated module, with the printed lines added and ``just gen`` run, passes
every rule with a test file of five lines and answers on every surface. Then one broken module per
rule: the suite fails and names the rule.
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace
from itertools import count
from pathlib import Path
from typing import Any

import pytest
from pydantic import create_model
from scaffold_support import REPO, files_under, ruff_clean, tl_new
from test_new_kit_module_support import (
    Tree,
    add_printed_lines,
    forget,
    generate,
    importable,
    install,
    make_tree,
)
from tl_adapters.db import DbTarget
from tl_api.routes import registers as register_routes
from tl_core.kit.engine import command_rows, handler_for
from tl_core.kit.errors import KitErrors, KitStateError
from tl_core.kit.hooks import CommandHooks, KitHooks
from tl_core.kit.module import module_spec
from tl_core.modules import SubjectLink
from tl_core.services.commands import CommandResult
from tl_core.services.errors import RecordNotFoundError, ServiceError
from tl_schema.kit.ir import CommandIR, EventIR, InputIR, KitModule
from tl_testkit.kit import conformance, review
from tl_testkit.kit.conformance import RULES, KitCase, check, review_lines
from tl_testkit.kit.world import OTHER_SCOPE, SCOPE

NAME = "widget"
NewDb = Callable[[], DbTarget]


@dataclass
class Generated:
    tree: Tree
    needed: list[str]  # what ``review_lines`` asked for before the printed lines were added
    case: KitCase
    module: Any  # tl_mod_widget.module


@pytest.fixture(scope="module")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Generated]:
    tree = make_tree(tmp_path_factory.mktemp("kit"), NAME)
    with pytest.MonkeyPatch.context() as before:
        generate(tree)
        importable(tree.package.parent, before)
        before.setattr(review, "review_root", lambda: tree.root)
        needed = review_lines(importlib.import_module(f"tl_mod_{NAME}._kit").KIT)
    forget(tree)
    add_printed_lines(tree)
    with pytest.MonkeyPatch.context() as patch:
        install(tree, patch)
        case = importlib.import_module(f"tl_mod_{NAME}.testing").CASE
        yield Generated(tree, needed, case, importlib.import_module(f"tl_mod_{NAME}.module"))
    forget(tree)


# --- what the scaffolder writes ------------------------------------------------------------------


def test_every_file_is_the_modules_own_or_data(generated: Generated) -> None:
    written = [
        f
        for f in files_under(generated.tree.root)
        if NAME in f and "__pycache__" not in f and not f.startswith("generated/")
    ]
    own = (f"packages/tl-modules/{NAME}/", f"schema/modules/{NAME}/", f"docs/modules/{NAME}/")
    outside = [f for f in written if not f.startswith(own)]
    assert outside == [f"schema/fixtures/workflows/{NAME}-{NAME}.yaml"]


def test_the_test_file_is_five_lines_and_holds_the_suite(generated: Generated) -> None:
    path = generated.tree.root / f"packages/tl-modules/{NAME}/tests/test_conformance.py"
    text = path.read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 5
    scope: dict[str, Any] = {}
    exec(compile(text, str(path), "exec"), scope)
    assert hasattr(scope["TestConformance"], "test_rule")


def test_the_printed_lines_are_the_ones_the_suite_asks_for(generated: Generated) -> None:
    assert generated.tree.printed == generated.needed
    assert len(generated.needed) == 8  # four words, three exclusions, one numbering pattern


def test_the_template_passes_ruff_and_pyright(generated: Generated) -> None:
    package = generated.tree.root / f"packages/tl-modules/{NAME}"
    ruff_clean(package)
    config = generated.tree.root / "pyrightconfig.json"
    config.write_text(
        json.dumps(
            {
                "include": [f"packages/tl-modules/{NAME}"],
                "extraPaths": [f"packages/tl-modules/{NAME}/src"],
                "typeCheckingMode": "standard",
                "pythonVersion": "3.12",
            }
        ),
        encoding="utf-8",
    )
    done = subprocess.run(
        ["pyright", "-p", str(config), "--pythonpath", sys.executable],
        cwd=generated.tree.root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize("name", ["ab", "heavy_lift_log_entry"])
def test_a_short_and_a_long_name_compile_to_lint_clean_files(tmp_path: Path, name: str) -> None:
    tree = make_tree(tmp_path, name)
    generate(tree)
    package = tree.root / f"packages/tl-modules/{name}"
    ruff_clean(package)
    for path in (tree.package / "_kit.py", tree.package / "testing.py"):
        assert max(len(line) for line in path.read_text().splitlines()) <= conformance.MAX_LINE


@pytest.fixture(scope="module")
def schema_copy(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A copy, not links: a linked directory reads as outside the repository, which refuses every
    name."""
    root = tmp_path_factory.mktemp("names")
    for part in ("core", "modules"):
        shutil.copytree(REPO / "schema" / part, root / "schema" / part)
    return root


@pytest.mark.parametrize(
    ("name", "says"),
    [
        ("module", "is taken by the kit"),
        ("events", "is a `tl` command or group"),
        ("kit", "is taken by the kit"),
        ("record", "is a `tl` command or group"),
        ("actor", "is taken by the kit"),
        ("model_x", "is taken by the kit"),
        ("class", "is a Python keyword"),
        ("cwp", "gives the command CloseCwp, which exists"),
        ("weekly_plan", "the schema already has a class WeeklyPlan"),
        ("heavy_lift_log_entries", "use 2 to 20 lower-case letters"),
    ],
)
def test_a_name_the_kit_or_the_schema_takes_is_refused(
    schema_copy: Path, name: str, says: str
) -> None:
    result = tl_new(schema_copy, "module", name, "--kit", "--dry-run")
    assert result.exit_code == 1 and says in result.output, result.output


def test_a_name_nothing_takes_is_accepted_in_the_same_tree(schema_copy: Path) -> None:
    result = tl_new(schema_copy, "module", NAME, "--kit", "--dry-run")
    assert result.exit_code == 0, result.output


# --- the suite and the surfaces ------------------------------------------------------------------


@pytest.mark.parametrize("rule", list(RULES))
def test_the_generated_module_passes(generated: Generated, rule: str, new_db: NewDb) -> None:
    check(generated.case, rule, new_db())


def test_the_generated_module_answers_on_every_surface(
    generated: Generated, tmp_path: Path
) -> None:
    here = Path(__file__).parent
    env = {**os.environ, "PYTHONPATH": str(here)}
    done = subprocess.run(
        [
            sys.executable,
            str(here / "test_new_kit_module_surfaces.py"),
            str(generated.tree.root),
            NAME,
            str(tmp_path),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


# --- one broken module per rule ------------------------------------------------------------------


def _kit(generated: Generated) -> KitModule:
    return importlib.import_module(f"tl_mod_{NAME}._kit").KIT


def _broken(
    generated: Generated,
    patch: pytest.MonkeyPatch,
    kit: KitModule,
    hooks: KitHooks | None = None,
    errors: KitErrors | None = None,
    models: tuple[type, ...] = (),
    **overrides: Any,
) -> KitCase:
    """The generated case on a module whose declaration or hooks are ``kit`` and ``hooks``."""
    models = models or importlib.import_module(f"tl_mod_{NAME}._kit").MODELS
    rows = command_rows(kit, models, hooks, errors)
    patch.setattr(generated.module, "BROKEN", rows, raising=False)
    spec = module_spec(kit, rows, commands=f"tl_mod_{NAME}.module:BROKEN", hooks=hooks, **overrides)
    return replace(generated.case, spec=lambda: spec)


def _with_command(kit: KitModule, name: str, **changes: Any) -> KitModule:
    commands = tuple(replace(c, **changes) if c.name == name else c for c in kit.commands)
    return replace(kit, commands=commands)


def _fails(case: KitCase, rule: str, new_db: NewDb, *says: str) -> None:
    with pytest.raises(AssertionError) as caught:
        check(case, rule, new_db())
    message = str(caught.value)
    assert message.startswith(f"rule {rule}: "), message
    for part in says:
        assert part in message, message


def _custom(
    generated: Generated,
    patch: pytest.MonkeyPatch,
    handler: Callable[[CommandIR], Callable[..., CommandResult]],
) -> KitCase:
    """``StartWidget`` as a hand-written handler, given the declared command."""
    kit = _kit(generated)
    declared = kit.command("StartWidget")
    broken = _with_command(kit, "StartWidget", kind="custom")
    return _broken(generated, patch, broken, KitHooks(handlers={"StartWidget": handler(declared)}))


def _refusing(generated: Generated, patch: pytest.MonkeyPatch, kind: str, message: str) -> KitCase:
    def check_hook(ctx: Any) -> None:
        raise getattr(ctx.errors, kind)(message)

    kit = _with_command(_kit(generated), "StartWidget", hooks=("check",))
    hooks = KitHooks(commands={"StartWidget": CommandHooks(check=check_hook)})
    return _broken(generated, patch, kit, hooks)


def test_review_lines_a_word_no_list_has(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    kit = _with_command(_kit(generated), "StartWidget", word="widget.launch")
    case = _broken(generated, monkeypatch, kit)
    line = "schema/settings/access-words.yaml:   widget.launch: user"
    _fails(case, "review_lines", new_db, line)
    with pytest.raises(AssertionError, match="rule commands_work: the review lists"):
        check(case, "commands_work", new_db())


def test_events_declared_an_event_class_with_no_entry(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    kit = _kit(generated)
    kit = replace(kit, events=tuple(e for e in kit.events if e.event_type != "Widget.Closed"))
    case = _broken(generated, monkeypatch, kit)
    _fails(case, "events_declared", new_db, "Widget.Closed", "under events")


def test_generated_lines_a_label_too_long_for_ruff(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb, tmp_path: Path
) -> None:
    text = (generated.tree.package / "_kit.py").read_text(encoding="utf-8")
    long = tmp_path / "_kit.py"
    long.write_text(text + f'LABEL = "{"a label " * 12}"\n', encoding="utf-8")
    monkeypatch.setattr(conformance, "_kit_file", lambda kit: long)
    _fails(generated.case, "generated_lines", new_db, "E501", "kit.yaml")


def test_commands_work_a_hook_that_always_refuses(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    case = _refusing(generated, monkeypatch, "rule", "not today")
    _fails(case, "commands_work", new_db, "StartWidget", "not today")


def test_other_states_a_command_that_runs_anywhere(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    def handler(declared: CommandIR) -> Callable[..., CommandResult]:
        run = _engine(generated, declared)

        def start(uow: Any, cmd: Any) -> CommandResult:
            try:
                return run(uow, cmd)
            except KitStateError:  # says nothing and reports success
                return CommandResult(stream_id=cmd.widget, key="", version=1, events=[])

        return start

    case = _custom(generated, monkeypatch, handler)
    _fails(case, "other_states", new_db, "StartWidget ran on a widget that is Active")


def _engine(generated: Generated, declared: CommandIR) -> Callable[..., CommandResult]:
    return handler_for(_kit(generated), declared, KitHooks(), KitErrors())


def test_stale_version_a_command_that_ignores_the_version(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    def handler(declared: CommandIR) -> Callable[..., CommandResult]:
        run = _engine(generated, declared)
        return lambda uow, cmd: run(uow, cmd.model_copy(update={"expected_version": None}))

    case = _custom(generated, monkeypatch, handler)
    _fails(case, "stale_version", new_db, "StartWidget")


def test_not_found_a_refusal_that_tells_hidden_from_missing(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    def handler(declared: CommandIR) -> Callable[..., CommandResult]:
        run = _engine(generated, declared)

        def start(uow: Any, cmd: Any) -> CommandResult:
            try:
                return run(uow, cmd)
            except RecordNotFoundError:
                found = uow.conn().exec_driver_sql(
                    f"SELECT 1 FROM cur_core_record WHERE id = '{cmd.widget}' "
                    "AND type = 'widget.Widget'"
                )
                raise RecordNotFoundError("not for you" if found.first() else "gone") from None

        return start

    case = _custom(generated, monkeypatch, handler)
    _fails(case, "not_found", new_db, "StartWidget", "other project")


def test_not_found_a_record_nothing_hides(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    case = _broken(generated, monkeypatch, _kit(generated), confidential=())
    _fails(case, "not_found", new_db, "a Widget could not be hidden")


def _after(
    generated: Generated,
    patch: pytest.MonkeyPatch,
    handler: Callable[..., CommandResult] | None = None,
) -> KitCase:
    """``StartWidget`` also takes ``after``, an IWP, which nothing hides."""
    kit = _kit(generated)
    models = importlib.import_module(f"tl_mod_{NAME}._kit").MODELS
    start = next(m for m in models if m.__name__ == "StartWidget")
    wider = create_model("StartWidget", __base__=start, after=(str | None, None))
    item = InputIR(name="after", label="After", kind="record", record_types=("awp.IWP",))
    changed = _with_command(kit, "StartWidget", inputs=(item,), kind="custom" if handler else "act")
    hooks = KitHooks(handlers={"StartWidget": handler}) if handler else None
    case = _broken(
        generated,
        patch,
        changed,
        hooks,
        models=tuple(wider if m is start else m for m in models),
    )
    answers = {**case.answers, "StartWidget": {"after": lambda w: w.record("awp.IWP")}}
    return replace(case, answers=answers, exempt={"StartWidget.after": "an IWP has no class"})


def test_not_found_record_inputs_of_an_act_command(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    case = _after(generated, monkeypatch)
    check(case, "not_found", new_db())
    bare = replace(case, answers=generated.case.answers)
    for rule in ("not_found", "hidden_left_out"):
        _fails(bare, rule, new_db, "answers gives StartWidget no after")
        _fails(replace(case, exempt={}), rule, new_db, "name StartWidget.after in KitCase.exempt")
    blank = replace(case, exempt={"StartWidget.after": "  "})
    _fails(blank, "not_found", new_db, "name StartWidget.after in KitCase.exempt")
    here = {**case.answers, "StartWidget": {"after": lambda w: w.record("awp.IWP", SCOPE)}}
    _fails(replace(case, answers=here), "not_found", new_db, "in world.scope")


def test_not_found_an_input_that_tells_another_project_from_missing(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    kit = _kit(generated)
    declared = replace(
        kit.command("StartWidget"),
        inputs=(InputIR(name="after", label="After", kind="record", record_types=("awp.IWP",)),),
    )
    run = handler_for(kit, declared, KitHooks(), KitErrors())

    def start(uow: Any, cmd: Any) -> CommandResult:
        try:
            return run(uow, cmd)
        except RecordNotFoundError:
            found = uow.conn().exec_driver_sql(
                f"SELECT 1 FROM cur_core_record WHERE id = '{cmd.after}' "
                f"AND scope = '{OTHER_SCOPE}'"
            )
            raise RecordNotFoundError("elsewhere" if found.first() else "gone") from None

    case = _after(generated, monkeypatch, start)
    _fails(case, "not_found", new_db, "other project's After", "elsewhere")


def test_commands_work_an_exemption_that_names_nothing(generated: Generated, new_db: NewDb) -> None:
    case = replace(generated.case, exempt={"StartWidget.after": "gone"})
    _fails(case, "commands_work", new_db, "exempt names no record input")


def test_review_lines_a_feed_policy_that_would_be_ignored(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    def with_policy(policy: str) -> KitModule:
        kit = _kit(generated)
        events = tuple(
            replace(e, feed_policy=policy) if e.event_type == "Widget.Started" else e
            for e in kit.events
        )
        return replace(kit, events=events)

    for policy in ("full", "minimal"):
        case = _broken(generated, monkeypatch, with_policy(policy))
        line = 'packages/tl-core/src/tl_core/feed/cards.py:         "Widget.Started",'
        _fails(case, "review_lines", new_db, line)
    assert review_lines(with_policy("none")) == []


def test_word_missing_a_command_a_reader_may_run(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    kit = _with_command(_kit(generated), "StartWidget", word="widget.view")
    case = _broken(generated, monkeypatch, kit)
    _fails(case, "word_missing", new_db, "StartWidget", "only reads")


def test_offers_an_offered_command_refused_for_state(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    case = _refusing(generated, monkeypatch, "state", "not in this state")
    _fails(case, "offers", new_db, "StartWidget is offered", "not in this state")


class OwnStateError(ServiceError):
    """A module's own class for a state refusal, as scaffold has one."""


def test_offers_a_state_refusal_in_the_modules_own_class(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    def check_hook(ctx: Any) -> None:
        if ctx.cmd.__class__.__name__ == "StartWidget":
            raise ctx.errors.state("not while it rains")

    kit = _with_command(_kit(generated), "StartWidget", hooks=("check",))
    hooks = KitHooks(commands={"StartWidget": CommandHooks(check=check_hook)})
    case = _broken(generated, monkeypatch, kit, hooks, KitErrors(state=OwnStateError))
    _fails(case, "offers", new_db, "StartWidget is offered", "not while it rains")


def test_rebuild_rows_the_events_do_not_give(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    counter = count()

    def apply(conn: Any, event: Any) -> None:
        conn.exec_driver_sql(f"UPDATE cur_widget_widget SET note = 'run {next(counter)}'")

    kit = _kit(generated)
    custom = EventIR(
        event_type="Widget.Started", ops=(), custom=True, tables=("cur_widget_widget",)
    )
    events = tuple(custom if e.event_type == "Widget.Started" else e for e in kit.events)
    case = _broken(
        generated,
        monkeypatch,
        replace(kit, events=events),
        KitHooks(events={"Widget.Started": apply}),
    )
    _fails(case, "rebuild", new_db, "cur_widget_widget")


def test_events_reached_an_event_no_command_appends(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    kit = _kit(generated)
    kit = replace(kit, events=(*kit.events, EventIR(event_type="Widget.Ghost", ops=())))
    case = _broken(generated, monkeypatch, kit)
    _fails(case, "events_reached", new_db, "Widget.Ghost", "unreached")
    named: Mapping[str, str] = {"Widget.Ghost": "a job"}
    check(replace(case, unreached=named), "events_reached", new_db())
    stale = replace(generated.case, unreached={"Widget.Created": "a job"})
    _fails(stale, "events_reached", new_db, "Widget.Created")


def test_stored_subject_a_declared_column_nothing_fills(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    link = SubjectLink("widget.Widget", "cur_widget_widget", "id", "note")
    case = _broken(generated, monkeypatch, _kit(generated), subjects=(link,))
    check(case, "stored_subject", new_db())  # the note is filled, and stored as it is
    bare = {**case.answers, "CreateWidget": {"title": "First"}}

    def make(world: Any) -> str:
        return world.call("CreateWidget", title="First").stream_id

    empty = replace(case, make=make, answers=bare)
    _fails(empty, "stored_subject", new_db, "nothing fills cur_widget_widget.note")


def test_register_reads_a_filter_without_the_stored_value(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    kit = _kit(generated)
    (record,) = kit.records
    filters = tuple(replace(f, choices=("Old",)) for f in record.filters)
    case = _broken(
        generated, monkeypatch, replace(kit, records=(replace(record, filters=filters),))
    )
    _fails(case, "register_reads", new_db, "state")


def test_hidden_left_out_a_record_nothing_hides(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    case = _broken(generated, monkeypatch, _kit(generated), confidential=())
    _fails(case, "hidden_left_out", new_db, "could not be hidden")


def test_export_gate_a_door_left_open(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    kit = _kit(generated)
    (record,) = kit.records
    off = replace(kit, records=(replace(record, export="cli"),))
    case = _broken(generated, monkeypatch, off)
    real = register_routes.register_of

    def open_door(slug: str) -> Any:
        found = real(slug)
        return replace(found, record=replace(found.record, export="all"))

    monkeypatch.setattr(register_routes, "register_of", open_door)
    _fails(case, "export_gate", new_db, "is off, but answers")


def test_screens_a_list_that_drops_a_column_it_does_not_have(
    generated: Generated, monkeypatch: pytest.MonkeyPatch, new_db: NewDb
) -> None:
    kit = _kit(generated)
    (record,) = kit.records
    lists = tuple(replace(li, drop=("nope",)) for li in record.lists)
    case = _broken(generated, monkeypatch, replace(kit, records=(replace(record, lists=lists),)))
    _fails(case, "screens", new_db, "nope")


def test_every_rule_has_a_broken_module() -> None:
    here = Path(__file__).read_text(encoding="utf-8")
    assert [rule for rule in RULES if f"def test_{rule}_" not in here] == []
