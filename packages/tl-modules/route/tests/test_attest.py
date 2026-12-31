"""What a signature covers (P2-COMPLETIONS S8; ADR-0090 d6, amended by Q43).

No shipped subject declares ``attest``, so the built-in scope item is given one here, over a copy
of the fixture route whose ``rebar`` step names a sign word after ``formwork``.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import jinja2
import pytest
import typer
import yaml
from pydantic import ValidationError
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_assign import errors as ae
from tl_mod_assign.testing import PACKAGE, RtWorld, provider
from tl_mod_route import errors as e
from tl_mod_route import subjects, views
from tl_mod_route.cli import traveler_app
from tl_mod_route.commands import ConfirmStep, WaiveStep
from tl_testkit.quality.punch_world import SCOPE
from tl_web.pages import step_confirm
from typer.testing import CliRunner

CODE, OTHER = "a1" * 32, "b2" * 32
COUNTS = {"tags": 3, "steps_waived": 1}


@dataclass
class Subject:
    """The scope item's subject with an ``attest`` a test steers."""

    code: str = CODE
    counts: dict[str, Any] | None = None
    fails: bool = False
    breaks: bool = False
    held: bool = False
    asked: int = 0
    viewer: cf.Viewer | None = None

    def attest(self, conn: Connection, subject_id: str, step_key: str) -> dict[str, Any]:
        self.asked += 1
        self.viewer = cf.current_viewer()
        if self.fails:
            raise RuntimeError("tag 47-P-0001 of 3 cannot be read")
        if self.breaks:
            conn.execute(text("SELECT 47 AS tag FROM no_such_table"))
        counts = COUNTS if self.counts is None else self.counts
        return {"hash": self.code, "counts": counts, "tags": ["47-P-0001"]}


@contextmanager
def _signed_world(new_db: Callable[[], DbTarget], tmp_path: Path) -> Iterator[RtWorld]:
    with provider(tmp_path) as directory:
        path = directory / f"{PACKAGE}.yaml"
        data = yaml.safe_load(path.read_text("utf-8"))
        rebar = next(s for s in data["routes"][0]["steps"] if s["key"] == "rebar")
        rebar["sign"], rebar["after"] = "awp.iwp.signoff", ["formwork"]
        path.write_text(yaml.safe_dump(data, sort_keys=False), "utf-8")
        with use_provider(DirectorySchemaProvider(directory)):
            target = new_db()
            create_schema(target)
            world = RtWorld(target)
            world.people()
            world.editions()
            world.grant("con", "awp", "superuser")
            yield world


@pytest.fixture
def signed(new_db: Callable[[], DbTarget], tmp_path: Path) -> Iterator[RtWorld]:
    with _signed_world(new_db, tmp_path) as world:
        yield world


@pytest.fixture
def subject(monkeypatch: pytest.MonkeyPatch) -> Subject:
    found = Subject()
    entry = replace(
        subjects.SCOPE_ITEM_SUBJECT,
        attest=found.attest,
        blockers=lambda _conn, ids: {i: ["rebar"] for i in ids} if found.held else {},
    )
    monkeypatch.setattr(subjects, "SCOPE_ITEM_SUBJECT", entry)
    return found


def _call(world: RtWorld, act: str, traveler: str, key: str = "rebar", **more: Any) -> Any:
    fields: dict[str, Any] = {"traveler_id": traveler, "step_key": key, "attempt": 1, **more}
    if act == "ConfirmStep":
        fields.setdefault("seen_fact_event_ids", world.fact_ids(traveler, key))
    else:
        fields.setdefault("reason", "Not needed")
    return world.call("con", act, **fields)


def _recorded(world: RtWorld) -> str:
    """A traveler whose ``formwork`` is signed off and whose signed ``rebar`` is recorded."""
    traveler = world.traveler()
    world.step("ria", traveler, "formwork")
    _call(world, "ConfirmStep", traveler, "formwork")
    world.step("rob", traveler, "rebar")
    return traveler


def _payload(world: RtWorld, result: Any) -> dict[str, Any]:
    event = result.events[0]
    raw = world.rows("SELECT payload FROM events WHERE event_id = :i", i=event.event_id)
    found = raw[0]["payload"]
    return json.loads(found) if isinstance(found, str) else found


def _refused(world: RtWorld, message: str, act: str, traveler: str, **more: Any) -> None:
    events = world.count("events")
    with pytest.raises(e.RouteStateError) as caught:
        _call(world, act, traveler, **more)
    assert str(caught.value) == message
    assert world.count("events") == events


ACTS = ["ConfirmStep", "WaiveStep"]


@pytest.mark.parametrize("act", ACTS)
def test_a_signed_step_with_no_code_is_refused_and_nothing_is_written(
    signed: RtWorld, subject: Subject, act: str
) -> None:
    _refused(signed, e.MSG_ATTEST_NEEDED, act, _recorded(signed))


@pytest.mark.parametrize("act", ACTS)
def test_a_code_that_moved_is_refused(signed: RtWorld, subject: Subject, act: str) -> None:
    traveler = _recorded(signed)
    subject.code = OTHER  # the signer was shown CODE
    _refused(signed, e.MSG_ATTEST_CHANGED, act, traveler, attest_hash=CODE)
    assert _call(signed, act, traveler, attest_hash=OTHER).events


@pytest.mark.parametrize("act", ACTS)
def test_an_attest_that_raises_refuses_the_act(
    signed: RtWorld, subject: Subject, act: str, caplog: pytest.LogCaptureFixture
) -> None:
    traveler = _recorded(signed)
    subject.fails = True
    with caplog.at_level("WARNING"):
        _refused(signed, e.MSG_ATTEST_FAILED, act, traveler, attest_hash=CODE)
    said = [r.getMessage() for r in caplog.records if "attest failed" in r.getMessage()]
    assert said == ["attest failed: awp.ScopeItem, step rebar, RuntimeError"]


@pytest.mark.parametrize("act", ACTS)
def test_a_statement_that_fails_in_attest_refuses_the_act(
    signed: RtWorld, subject: Subject, act: str
) -> None:
    traveler = _recorded(signed)
    subject.breaks = True
    _refused(signed, e.MSG_ATTEST_FAILED, act, traveler, attest_hash=CODE)
    subject.breaks = False
    assert _call(signed, act, traveler, attest_hash=CODE).events


@pytest.mark.parametrize(
    ("code", "counts"),
    [
        ("A1" * 32, None),
        ("a1" * 31, None),
        (CODE, {"tags": "three"}),
        (CODE, {"tags": True}),
        (CODE, {"tags": -1}),
        (CODE, {"47-P-0001": 1}),
        (CODE, {"tags\0": 1}),
        (CODE, {f"count_{n:04}": n for n in range(200)}),
    ],
)
def test_an_answer_out_of_shape_refuses_the_act(
    signed: RtWorld, subject: Subject, code: str, counts: dict[str, Any] | None
) -> None:
    traveler = _recorded(signed)
    subject.code, subject.counts = code, counts
    _refused(signed, e.MSG_ATTEST_FAILED, "ConfirmStep", traveler, attest_hash="a1" * 32)


@pytest.mark.parametrize("act", ACTS)
def test_the_event_holds_exactly_the_computed_code_and_counts(
    signed: RtWorld, subject: Subject, act: str
) -> None:
    traveler = _recorded(signed)
    made = _call(signed, act, traveler, attest_hash=CODE)  # the signer is a controller
    assert _payload(signed, made)["attest"] == {"hash": CODE, "counts": COUNTS}
    assert subject.viewer == cf.LOWEST


def test_a_code_is_sixty_four_lower_case_hex() -> None:
    base = {"actor": "user:con", "source": "t", "scope": SCOPE, "traveler_id": "x"}
    base |= {"step_key": "y", "attempt": 1}
    for bad in ("", "a1" * 31, "A1" * 32, "g1" * 32, CODE + "\n"):
        with pytest.raises(ValidationError):
            ConfirmStep.model_validate({**base, "seen_fact_event_ids": ["a"], "attest_hash": bad})
        with pytest.raises(ValidationError):
            WaiveStep.model_validate({**base, "reason": "r", "attest_hash": bad})


def _offer(world: RtWorld, traveler: str) -> Any:
    return world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "rebar"}],
    )


def _offered(world: RtWorld, traveler: str) -> tuple[str, list[dict[str, Any]]]:
    """A done assignment of the signed ``rebar`` step, and what a confirmer saw. It is offered
    while the subject declares no ``attest``: with one, the offer is refused."""
    entry = subjects.SCOPE_ITEM_SUBJECT
    with pytest.MonkeyPatch.context() as earlier:
        earlier.setattr(subjects, "SCOPE_ITEM_SUBJECT", replace(entry, attest=None))
        made = _offer(world, traveler)
    assignment = str(made.stream_id)
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    world.step("ria", traveler, "formwork")
    _call(world, "ConfirmStep", traveler, "formwork")
    world.step("rob", traveler, "rebar", assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    seen = {"traveler_id": traveler, "step_key": "rebar", "attempt": 1}
    return assignment, [{**seen, "seen_fact_event_ids": world.fact_ids(traveler, "rebar")}]


def test_an_assignment_confirm_of_such_a_step_is_refused(signed: RtWorld, subject: Subject) -> None:
    traveler = signed.traveler()
    assignment, seen = _offered(signed, traveler)
    events = signed.count("events")
    with pytest.raises(ae.AssignStateError) as caught:
        signed.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)
    assert str(caught.value) == ae.MSG_SIGN_ON_TRAVELER
    assert signed.count("events") == events
    # the way through: cancel the assignment, then sign on the traveler with the code
    signed.call("uma", "CancelAssignment", assignment_id=assignment, reason="Sign on traveler")
    assert _call(signed, "ConfirmStep", traveler, attest_hash=CODE).events


def test_an_offer_of_such_a_step_is_refused(signed: RtWorld, subject: Subject) -> None:
    traveler = signed.traveler()
    events = signed.count("events")
    with pytest.raises(ae.AssignStateError) as caught:
        _offer(signed, traveler)
    assert str(caught.value) == ae.MSG_SIGN_ON_TRAVELER
    assert signed.count("events") == events and subject.asked == 0


def test_an_assignment_confirm_without_attest_is_as_before(signed: RtWorld) -> None:
    traveler = signed.traveler()
    assignment, seen = _offered(signed, traveler)
    signed.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)
    assert signed.step_rows(traveler)[("rebar", 1)]["state"] == "confirmed"


CONFIRMED_KEYS = {
    "record_id",
    "step_key",
    "attempt",
    "seen_fact_event_ids",
    "confirmed_by",
    "assignment_id",
    "feed_policy",
}
WAIVED_KEYS = {"record_id", "step_key", "attempt", "reason", "waived_by", "feed_policy"}


@pytest.mark.parametrize(
    ("act", "keys"), [("ConfirmStep", CONFIRMED_KEYS), ("WaiveStep", WAIVED_KEYS)]
)
@pytest.mark.parametrize("given", [None, CODE])
def test_a_subject_with_no_attest_writes_the_event_as_before(
    signed: RtWorld, act: str, keys: set[str], given: str | None
) -> None:
    made = _call(signed, act, _recorded(signed), attest_hash=given)
    assert set(_payload(signed, made)) == keys  # no key at all, never null


def test_an_unsigned_step_asks_nothing(signed: RtWorld, subject: Subject) -> None:
    traveler = signed.traveler()
    signed.step("ria", traveler, "formwork")
    made = _call(signed, "ConfirmStep", traveler, "formwork", attest_hash=OTHER)
    assert "attest" not in _payload(signed, made) and subject.asked == 0


def test_no_refusal_text_holds_a_number_key_or_id() -> None:
    texts = (
        e.MSG_ATTEST_NEEDED,
        e.MSG_ATTEST_CHANGED,
        e.MSG_ATTEST_FAILED,
        ae.MSG_SIGN_ON_TRAVELER,
    )
    for each in texts:
        assert re.search(r"[0-9{}%]|user:", each) is None, each


def _shown(world: RtWorld, traveler: str, key: str = "rebar") -> views.Attestation | None:
    traveler_key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler)
    with open_uow(world.db, readonly=True) as uow:
        found = views.traveler_detail(uow.conn(), SCOPE, str(traveler_key))
    assert found is not None
    return next(s for s in found.steps if s.step_key == key).attest


def test_the_detail_shows_the_code_of_a_done_signed_step_only(
    signed: RtWorld, subject: Subject
) -> None:
    traveler = signed.traveler()
    assert _shown(signed, traveler) is None  # not done
    signed.step("ria", traveler, "formwork")
    assert _shown(signed, traveler, "formwork") is None and subject.asked == 0  # no sign
    _call(signed, "ConfirmStep", traveler, "formwork")
    signed.step("rob", traveler, "rebar")
    assert _shown(signed, traveler) == views.Attestation(CODE, COUNTS)
    with open_uow(signed.db, readonly=True) as uow:
        page = views.traveler_list(uow.conn(), SCOPE)
    assert page.total == 1 and subject.asked == 1  # the list asks nothing
    _call(signed, "ConfirmStep", traveler, attest_hash=CODE)
    assert _shown(signed, traveler) is None  # signed


def test_the_detail_asks_what_holds_once_and_a_next_step_read_asks_no_code(
    signed: RtWorld, subject: Subject, monkeypatch: pytest.MonkeyPatch
) -> None:
    traveler = _recorded(signed)
    key = str(signed.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler))
    holds_asked: list[int] = []

    def blockers(_conn: Connection, ids: Any) -> dict[str, list[str]]:
        holds_asked.append(len(ids))
        return {}

    entry = replace(subjects.SCOPE_ITEM_SUBJECT, blockers=blockers)
    monkeypatch.setattr(subjects, "SCOPE_ITEM_SUBJECT", entry)
    with open_uow(signed.db, readonly=True) as uow:
        found = views.traveler_detail(uow.conn(), SCOPE, key)
        assert found is not None and any(s.attest for s in found.steps)
        assert holds_asked == [1] and subject.asked == 1
        views.next_ready_step(uow.conn(), SCOPE, key)
        bare = views.traveler_detail(uow.conn(), SCOPE, key, codes=False)
    assert bare is not None and not any(s.attest for s in bare.steps) and subject.asked == 1


@pytest.mark.parametrize("flag", ["held", "fails", "breaks"])
def test_the_detail_shows_no_code_for_a_held_step_or_a_failed_read(
    signed: RtWorld, subject: Subject, flag: str
) -> None:
    traveler = _recorded(signed)
    setattr(subject, flag, True)
    assert _shown(signed, traveler) is None


def test_the_command_line_prints_the_counts_and_sends_the_code(
    tmp_path: Path, subject: Subject
) -> None:
    """A ledger file on either run: on a server ledger the command line needs a sign-in."""
    with _signed_world(lambda: tmp_path / "cli.db", tmp_path) as world:
        _confirm_on_the_command_line(world)


def _confirm_on_the_command_line(signed: RtWorld) -> None:
    traveler = _recorded(signed)
    key = str(signed.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler))
    app = typer.Typer()

    @app.callback()
    def root(ctx: typer.Context) -> None:
        ctx.obj = signed.db

    app.add_typer(traveler_app, name="traveler")
    args = ["traveler", "confirm", key, "rebar", "--project", SCOPE.partition(":")[2]]
    done = CliRunner().invoke(app, [*args, "--actor", "user:con", "--yes"])
    assert done.exit_code == 0, done.output
    assert "covers  steps_waived 1, tags 3" in done.output
    assert signed.step_state(traveler, "rebar") == "confirmed"


def test_the_web_page_holds_the_code_and_posts_it(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, Any]] = []

    async def form(_request: Any) -> dict[str, str]:
        return {"attempt": "1", "seen": "a,b", "code": CODE}

    monkeypatch.setattr(step_confirm, "_form", form)
    monkeypatch.setattr(step_confirm, "_send", lambda *args: sent.append(args[4]))
    asyncio.run(step_confirm.confirm_step(None, "P123", "K", "rebar", "user:con"))  # type: ignore[arg-type]
    assert sent[0]["attest_hash"] == CODE
    templates = Path(step_confirm.__file__).parents[1] / "templates"
    environment = jinja2.Environment(loader=jinja2.FileSystemLoader(templates), autoescape=True)
    page = environment.get_template("step_confirm.html")
    step = {"name": "Rebar", "attempt": 1, "attest": views.Attestation(CODE, COUNTS)}
    shown = page.render(step=step, waiting=True)
    assert f'<input type="hidden" name="code" value="{CODE}">' in shown
    assert "This signature covers: steps_waived 1, tags 3</p>" in shown
    assert 'name="code"' not in page.render(step={**step, "attest": None}, waiting=True)
