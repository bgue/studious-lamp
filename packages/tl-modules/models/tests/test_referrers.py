"""``referrers``: the reverse read, place to records (P2-MOD3 S4, ADR-0033 decision 9, S12).

The world is the Models ``World`` (a person with no clearance ``uma``, a controller ``dora``, an
admin ``ada``, the agent ``bot``). A record is "hidden" when it is a restricted RFI: ``uma`` and
``bot`` cannot read it, ``dora`` and ``ada`` can. Navigation is switched on for the three people
(an agent has no person). Runs on every adapter (the parity ``db``).
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event, text
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.locators.contract import BadCursor
from tl_core.locators.fragment import REFUSAL_TEXT
from tl_core.projection.promoted import table_columns
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import create_module_record
from tl_core.settings import resolver, service, set_setting
from tl_core.viewer import bytes_token, pane
from tl_mod_correspondence.testing import CorrWorld
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models import referrers as module
from tl_mod_models.names import REFERRERS_CAPPED, REFERRERS_NONE
from tl_mod_models.referrers import (
    CAP,
    PAGE,
    ReferrerRow,
    ReferrersAnswer,
    derive_cursor_key,
    referrers,
)
from tl_testkit.models.world import (
    ELSEWHERE,
    FIXTURES,
    LOCATOR,
    OTHER_SCOPE,
    SCOPE,
    World,
    without_xref_guard,
)
from tl_testkit.subjects import fill_subjects

PROJECT = "P123"
OTHER = "P999"
PRODUCT = "https://app.example.com"
VIEWER = "https://viewer.example.org"
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")
KEY = derive_cursor_key(b"s" * 32)
OTHER_KEY = derive_cursor_key(b"t" * 32)
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
G1, G2, G3 = "2O2Fr$t4X7Zf8NOew3FLOH", "3cUsTcYjX0$8qIEPc8T7Eh", "0xS3BuK4D3fAF$Fa1x0W7Z"
SIX = (
    "requisitions.LaborRequisition",
    "requisitions.MaterialRequisition",
    "requisitions.GeneralRequisition",
    "quality.PunchItem",
    "correspondence.TechnicalItem",
    "quality.Inspection",
)
READERS = {"user": "uma", "controller": "dora", "agent": "bot", "admin": "ada", "system": "system"}
SEES_RESTRICTED = {"controller", "admin", "system"}
PEOPLE = ("uma", "dora", "ada")
FIXED = {None, REFERRERS_NONE, REFERRERS_CAPPED, REFUSAL_TEXT}


@pytest.fixture(autouse=True)
def schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


@pytest.fixture(autouse=True)
def product(monkeypatch: pytest.MonkeyPatch) -> None:
    """``api.public_base_url`` is a platform default only: stand in for it, as the pane tests do."""
    real = resolver.value_of
    monkeypatch.setattr(
        pane,
        "value_of",
        lambda conn, key, **kw: PRODUCT if key == pane.KEY_PRODUCT else real(conn, key, **kw),
    )
    resolve = resolver.resolve
    monkeypatch.setattr(
        service,
        "resolve",
        lambda conn, key, **kw: (
            type("R", (), {"value": PRODUCT, "locked": False})()
            if key == pane.KEY_PRODUCT
            else resolve(conn, key, **kw)
        ),
    )


@pytest.fixture
def world(db: DbTarget) -> World:
    return World(db)


# --- the world -------------------------------------------------------------------------------


def put(world: World, key: str, value: Any, layer: str) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=key, layer=layer, value=value, actor="system:test", source="test",
            reason="test", accept_risk=True,
        )  # fmt: skip


def navigation_on(world: World, project: str = PROJECT) -> None:
    put(world, "viewer.origin", VIEWER, "company")
    put(world, "viewer.pane.allowed", True, "company")
    put(world, "viewer.pane.enabled", True, f"project:{project}")
    put(world, "viewer.navigation.enabled", True, f"project:{project}")
    for name in PEOPLE:
        put(world, "ui.web.viewer_pane", True, f"user:{name}")
        put(world, "ui.web.viewer_navigation", True, f"user:{name}")


def put_xref(world: World, record: tuple[str, int], **values: Any) -> str:
    stream_id, version = record
    with open_uow(world.db) as uow, cf.use_viewer(CONTROLLER):  # dora writes, a controller
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:dora", source="test", scope=SCOPE, stream_id=stream_id,
                expected_version=version, pset="xref", layer="standard", values=values,
            ),
        )  # fmt: skip
    return stream_id


def make(world: World, record_type: str, key: str, title: str | None = None) -> tuple[str, int]:
    if record_type == "correspondence.TechnicalItem":
        raised = CorrWorld(world.db).raise_technical(subject=title or key)
        return raised.stream_id, raised.version
    with open_uow(world.db) as uow:
        made = create_module_record(
            uow,
            Command(actor="user:dora", source="test", scope=SCOPE),
            record_type=record_type,
            title=title or key,
            key=key,
        )
        fill_subjects(uow.conn(), [made.stream_id])
    return made.stream_id, made.version


def refer(
    world: World, key: str, model: str, kind: str = "quality.PunchItem", **values: Any
) -> str:
    """A record of ``kind`` that says it sits in ``model`` (the write guard is on)."""
    return put_xref(world, make(world, kind, key), kind="model", document_id=model, **values)


def hidden_refer(world: World, model: str, **values: Any) -> str:
    """A restricted RFI that says it sits in ``model``: ``uma`` and ``bot`` cannot read it."""
    corr = CorrWorld(world.db)
    raised = corr.raise_technical()
    made = corr.set_class(raised.stream_id, "restricted")
    return put_xref(
        world, (raised.stream_id, made.version), kind="model", document_id=model, **values
    )


def scope_of(world: World, model: str, title: str = "L2") -> str:
    stored = world.scalar("SELECT storage FROM cur_models_model WHERE id = :i", i=model) == "stored"
    place: dict[str, str] = (
        {"storage": "stored", "document_id": world.open_doc}
        if stored
        else {"storage": "external", "locator": LOCATOR}
    )
    return str(world.call("dora", "AddScope", model_id=model, title=title, **place).stream_id)


def secret_model(world: World) -> str:
    """A stored model on the restricted document: ``uma`` and ``bot`` cannot read it, ``dora`` and
    ``ada`` can."""
    return world.stored("dora", world.secret_doc, "Secret")


def viewer_of(conn: Any, who: str) -> cf.Viewer:
    if who == "system":
        return cf.Viewer(actor="system", level=1, account="", system=True)
    actor = f"agent:{who}" if who == "bot" else f"user:{who}"
    return cf.viewer_for_actor(conn, actor)


def person_of(who: str) -> str | None:
    return None if who == "bot" else f"user:{'ada' if who == 'system' else who}"


def ask(
    world: World, reader: str, fragment: str, *, cursor: str | None = None, key: bytes = KEY,
    limit: int = PAGE, project: str = PROJECT,
) -> ReferrersAnswer:  # fmt: skip
    who = READERS.get(reader, reader)
    with open_uow(world.db, readonly=True) as uow:
        return referrers(
            uow, viewer_of(uow.conn(), who), project, person_of(who), fragment,
            cursor=cursor, key=key, limit=limit,
        )  # fmt: skip


def numbers(answer: ReferrersAnswer) -> list[str]:
    return [r.number for r in answer.rows]


def at(model: str, tail: str = "") -> str:
    return f"tlf:1/m/{model}@~{tail}"


def walk(world: World, reader: str, fragment: str, limit: int) -> list[list[str]]:
    """Every page of one walk, as the record ids of each page."""
    pages: list[list[str]] = []
    cursor = None
    for _ in range(40):
        got = ask(world, reader, fragment, cursor=cursor, limit=limit)
        pages.append([r.record_id for r in got.rows])
        cursor = got.next_cursor
        if cursor is None:
            return pages
    raise AssertionError("the walk does not end")


def forge(world: World, template: str, count: int, start: int = 0) -> list[str]:
    """``count`` more rows of ``cur_core_record`` that copy ``template`` (a record that carries an
    ``xref``), each one second newer than the last: the projection, not the ledger, is written, so a
    cap of 2 000 can be reached without 2 000 commands."""
    with open_uow(world.db) as uow:
        conn = uow.conn()
        row = dict(
            conn.execute(text("SELECT * FROM cur_core_record WHERE id = :i"), {"i": template})
            .mappings()
            .one()
        )
        base = row["created_at"]
        base = base if isinstance(base, datetime) else datetime.fromisoformat(str(base))
        columns = ", ".join(c for c in row if c not in ("id", "key", "created_at"))
        statement = text(
            f"INSERT INTO cur_core_record (id, key, created_at, {columns}) "  # noqa: S608
            f"SELECT :id, :key, :created, {columns} FROM cur_core_record WHERE id = :tpl"
        )
        params = [
            {
                "id": f"01JF{n:022d}",
                "key": f"F-{n:05d}",
                "created": (base + timedelta(seconds=n + 1)).isoformat(),
                "tpl": template,
            }
            for n in range(start, start + count)
        ]
        conn.execute(statement, params)
        fill_subjects(conn, [str(p["id"]) for p in params])
    return [str(p["id"]) for p in params]


def count_selects(world: World, reader: str, fragment: str) -> tuple[int, int]:
    """``(statements, reads of the xref columns)`` one ``referrers`` call makes."""
    who = READERS.get(reader, reader)
    seen: list[str] = []
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = viewer_of(conn, who)

        @event.listens_for(conn, "before_cursor_execute")
        def _(c: Any, cursor: Any, statement: str, *rest: Any) -> None:
            seen.append(statement)

        referrers(uow, viewer, PROJECT, person_of(who), fragment, cursor=None, key=KEY)
    reads = [s for s in seen if "pset__xref__document_id" in s and "ORDER BY created_at" in s]
    return len(seen), len(reads)


@pytest.fixture
def nav(world: World, tmp_path: Path) -> World:
    """Navigation on, and both documents hold a current revision (a stored model resolves)."""
    navigation_on(world)
    dw = DocumentsWorld(world.db, tmp_path / "objects")
    with cf.system_view():
        for number in ("DOC-0001", "DOC-0002"):
            dw.create_revision(number)
            dw.attach(number, "A")
            dw.issue(number, "A")
    return world


# --- hits --------------------------------------------------------------------------------------


@pytest.mark.parametrize("record_type", SIX)
def test_a_hit_by_scope_alone_on_each_of_the_six_types(nav: World, record_type: str) -> None:
    model = nav.register(title="Plant")
    scope = scope_of(nav, model)
    other_scope = scope_of(nav, model, "L3")
    wanted = refer(nav, "K-1", model, record_type, scope_id=scope, location_text="Level 2")
    refer(nav, "K-2", model, "quality.PunchItem", scope_id=other_scope)  # another scope
    refer(nav, "K-3", world_other(nav), "quality.PunchItem")  # another model
    got = ask(nav, "controller", at(model, f"?s={scope}"))
    assert got.refused is False and got.message is None and got.next_cursor is None
    (row,) = got.rows
    stored = nav.rows("SELECT key, title FROM cur_core_record WHERE id = :i", i=wanted)[0]
    assert row == ReferrerRow(
        record_id=wanted,
        type=record_type,
        number=stored["key"],
        title=stored["title"],
        location_text="Level 2",
        link=f"/web/p/{PROJECT}/records/{wanted}",
    )


def world_other(world: World) -> str:
    return world.register(title="Another")


def test_a_hit_by_e_sharing_one_of_several_ids(nav: World) -> None:
    model = nav.register(title="Plant")
    both = refer(nav, "K-1", model, fragment=at(model, f"?e={G1}.{G2}"))
    refer(nav, "K-2", model, fragment=at(model, f"?e={G3}"))  # shares nothing
    refer(nav, "K-3", model)  # the columns only: no stored fragment, no element
    got = ask(nav, "controller", at(model, f"?e={G2}.{G3}"))
    assert [r.record_id for r in got.rows][-1] == both and len(got.rows) == 2
    assert {r.number for r in got.rows} == {"K-1", "K-2"}
    only = ask(nav, "controller", at(model, f"?e={G1}"))
    assert [r.record_id for r in only.rows] == [both]


def test_the_revision_is_not_compared_for_e(nav: World) -> None:
    model = nav.register(title="Outside")
    first = nav.revision_of(model)
    nav.call("dora", "AddModelRevision", model_id=model, locator=ELSEWHERE)
    second = nav.rows(
        "SELECT id FROM cur_models_model_revision WHERE model_id = :m ORDER BY seq", m=model
    )[1]["id"]
    pinned = f"tlf:1/m/{model}@{first}?e={G1}"
    refer(nav, "K-1", model, revision_id=first, fragment=pinned)
    for revision in ("~", first, second):  # a GlobalId names the same element in every revision
        got = ask(nav, "controller", f"tlf:1/m/{model}@{revision}?e={G1}")
        assert numbers(got) == ["K-1"], revision


def test_a_stored_fragment_of_another_document_or_that_does_not_parse_is_dropped(
    nav: World,
) -> None:
    model, other = nav.register(title="Plant"), nav.register(title="Other")
    refer(nav, "K-1", model, fragment=at(model, f"?e={G1}"))
    with without_xref_guard():  # the state the guard would refuse: written by an older deployment
        for key, stored in (("K-2", at(other, f"?e={G1}")), ("K-3", "not a fragment"), ("K-4", "")):
            put_xref(
                nav, make(nav, "quality.PunchItem", key), kind="model", document_id=model,
                fragment=stored,
            )  # fmt: skip
    assert numbers(ask(nav, "controller", at(model, f"?e={G1}"))) == ["K-1"]


def test_the_scope_filter_applies_only_when_the_fragment_has_no_e(nav: World) -> None:
    model = nav.register(title="Plant")
    here, there = scope_of(nav, model), scope_of(nav, model, "L3")
    refer(nav, "K-1", model, scope_id=here, fragment=at(model, f"?s={here}&e={G1}"))
    by_e = ask(nav, "controller", at(model, f"?s={there}&e={G1}"))
    assert numbers(by_e) == ["K-1"]  # ``e`` is given, so the scope of the fragment is not a filter
    assert ask(nav, "controller", at(model, f"?s={there}")).message == REFERRERS_NONE


def test_a_drawing_xref_is_not_a_hit(nav: World) -> None:
    external = nav.register(title="Sheets")
    model = nav.register(title="Plant")
    put_xref(
        nav, make(nav, "quality.PunchItem", "K-1"), kind="drawing", document_id=external, page=2
    )
    assert ask(nav, "controller", at(model, f"?e={G1}")).message == REFERRERS_NONE
    assert ask(nav, "controller", at(external, f"?e={G1}")).message == REFERRERS_NONE


# --- five readers ----------------------------------------------------------------------------


@pytest.mark.parametrize("reader", sorted(READERS))
def test_each_reader_sees_exactly_what_they_may_read(nav: World, reader: str) -> None:
    model = nav.stored(title="Plant")
    scope = scope_of(nav, model)
    open_a = refer(nav, "K-1", model, scope_id=scope)
    hidden = hidden_refer(nav, model, scope_id=scope)
    open_b = refer(nav, "K-2", model, "quality.Inspection", scope_id=scope)
    got = ask(nav, reader, at(model, f"?s={scope}"))
    if reader == "agent":
        assert (got.refused, got.rows, got.message) == (True, (), REFUSAL_TEXT)
        return
    ids = [r.record_id for r in got.rows]
    assert ids == ([open_b, hidden, open_a] if reader in SEES_RESTRICTED else [open_b, open_a])
    assert got.refused is False and got.message is None and got.next_cursor is None


@pytest.mark.parametrize("reader", sorted(READERS))
def test_navigation_off_is_the_one_refusal_for_every_reader(world: World, reader: str) -> None:
    model = world.register(title="Plant")
    scope = scope_of(world, model)
    refer(world, "K-1", model, scope_id=scope)
    got = ask(world, reader, at(model, f"?s={scope}"))
    assert got == ReferrersAnswer(rows=(), next_cursor=None, message=REFUSAL_TEXT, refused=True)
    assert got.malformed is False


def test_one_person_who_has_not_switched_navigation_on_is_refused(nav: World) -> None:
    model = nav.register(title="Plant")
    scope = scope_of(nav, model)
    refer(nav, "K-1", model, scope_id=scope)
    put(nav, "ui.web.viewer_navigation", False, "user:uma")
    assert ask(nav, "user", at(model, f"?s={scope}")).refused is True
    assert ask(nav, "controller", at(model, f"?s={scope}")).refused is False


def test_a_hidden_record_leaves_no_trace_in_the_pages(nav: World) -> None:
    """Hidden records use up no place and leave no gap: pages of one for a reader who cannot read
    the middle one list the other two and end."""
    model = nav.stored(title="Plant")
    scope = scope_of(nav, model)
    a = refer(nav, "K-1", model, scope_id=scope)
    hidden_refer(nav, model, scope_id=scope)
    b = refer(nav, "K-2", model, scope_id=scope)
    assert walk(nav, "user", at(model, f"?s={scope}"), 1) == [[b], [a]]
    assert len(walk(nav, "controller", at(model, f"?s={scope}"), 1)) == 3
    first = ask(nav, "user", at(model, f"?s={scope}"), limit=2)
    assert len(first.rows) == 2 and first.next_cursor is None  # no cursor for a hidden one behind


def test_a_restricted_model_is_one_refusal_and_equal_to_a_missing_model(nav: World) -> None:
    secret = secret_model(nav)
    scope = "?e=" + G1
    hidden = ask(nav, "user", at(secret, scope))
    missing = ask(nav, "user", at(MISSING, scope))
    assert hidden == missing == ReferrersAnswer((), None, REFUSAL_TEXT, True)
    assert type(hidden) is type(missing)
    assert count_selects(nav, "user", at(secret, scope)) == count_selects(
        nav, "user", at(MISSING, scope)
    )  # the reads made before the filter are the same too
    assert ask(nav, "controller", at(secret, scope)).refused is False  # a reader who may read it


def test_a_retired_or_other_project_model_and_a_bad_scope_are_the_same_refusal(
    nav: World,
) -> None:
    gone = nav.register(title="Gone")
    nav.call("ada", "RetireModel", model_id=gone, reason="old")
    foreign = nav.register(title="Elsewhere", scope=OTHER_SCOPE)
    model = nav.register(title="Plant")
    for fragment in (
        at(gone, f"?e={G1}"),
        at(foreign, f"?e={G1}"),
        at(model, f"?s={MISSING}"),
        f"tlf:1/m/{model}@{MISSING}?e={G1}",
    ):
        assert ask(nav, "user", fragment) == ReferrersAnswer((), None, REFUSAL_TEXT, True)


def test_a_model_with_no_referrer_and_one_with_only_hidden_referrers_answer_alike(
    nav: World,
) -> None:
    empty, only_hidden = nav.stored(title="Empty"), nav.stored(title="Hidden only")
    hidden_refer(nav, only_hidden, fragment=at(only_hidden, f"?e={G1}"))
    plain = ask(nav, "user", at(empty, f"?e={G1}"))
    masked = ask(nav, "user", at(only_hidden, f"?e={G1}"))
    assert plain == masked == ReferrersAnswer((), None, REFERRERS_NONE, False)
    assert (
        count_selects(nav, "user", at(empty, f"?e={G1}"))[1]
        == count_selects(nav, "user", at(only_hidden, f"?e={G1}"))[1]
    )
    assert numbers(ask(nav, "controller", at(only_hidden, f"?e={G1}"))) != []  # the reader may


def test_no_row_is_not_a_refusal(nav: World) -> None:
    model = nav.register(title="Plant")
    got = ask(nav, "user", at(model, f"?e={G1}"))
    assert got == ReferrersAnswer((), None, REFERRERS_NONE, False)


# --- syntax, bounds ------------------------------------------------------------------------------


def test_a_fragment_the_grammar_refuses_is_malformed(nav: World) -> None:
    """ADR-0033 decision 1: a syntax failure is its own answer (422 at the route), decided from
    the string alone: the same for every reader, whatever the model is."""
    model = nav.register(title="Plant")
    for fragment in (
        "",
        "not a fragment",
        "tlf:1/m/" + MISSING,  # no revision
        at(model, f"?e={G1}") + "%41",
    ):
        for reader in ("controller", "agent"):
            got = ask(nav, reader, fragment)
            assert got == ReferrersAnswer((), None, REFUSAL_TEXT, True, True), (fragment, reader)


def test_a_parsed_fragment_this_read_cannot_use_is_the_plain_refusal(nav: World) -> None:
    """Parsed but not for this read (a box alone, a drawing, more than 20 ids): not malformed."""
    model = nav.register(title="Plant")
    external = nav.register(title="Sheets")
    ids = ".".join(f"2{n:021d}" for n in range(PAGE))
    for fragment in (
        at(model),  # neither ``s`` nor ``e``
        at(model, "?b=0,0,0,1,1,1"),  # a box alone is not a place of records
        f"tlf:1/d/{external}@~?p=1",  # a drawing
        at(model, f"?e={ids}"),  # more than 20 ids
    ):
        got = ask(nav, "controller", fragment)
        assert got == ReferrersAnswer((), None, REFUSAL_TEXT, True, False), fragment


def test_twenty_ids_are_read_and_twenty_one_are_refused(nav: World) -> None:
    model = nav.register(title="Plant")

    def many(n: int) -> str:
        return at(model, "?e=" + ".".join(f"2{i:021d}" for i in range(n)))

    assert ask(nav, "controller", many(20)).message == REFERRERS_NONE
    assert ask(nav, "controller", many(21)).refused is True


def test_limit_and_key_are_checked(nav: World) -> None:
    model = nav.register(title="Plant")
    for bad in (0, PAGE + 1, True):
        with pytest.raises(ValueError, match="limit"):
            ask(nav, "user", at(model, f"?e={G1}"), limit=bad)
    with pytest.raises(ValueError, match="key"):
        ask(nav, "user", at(model, f"?e={G1}"), key=b"")


def test_the_cap_text_and_no_cursor_when_more_than_the_cap_match(nav: World) -> None:
    model = nav.register(title="Plant")
    scope = scope_of(nav, model)
    seed = refer(nav, "K-0", model, scope_id=scope)
    forge(nav, seed, CAP)  # 2 001 rows in all
    got = ask(nav, "user", at(model, f"?s={scope}"))
    assert len(got.rows) == PAGE and got.next_cursor is None
    assert got.message == REFERRERS_CAPPED and got.refused is False
    assert (
        nav.scalar("SELECT count(*) FROM cur_core_record WHERE type = 'quality.PunchItem'")
        == CAP + 1
    )


def test_exactly_the_cap_is_not_capped_and_has_a_cursor(nav: World) -> None:
    model = nav.register(title="Plant")
    scope = scope_of(nav, model)
    seed = refer(nav, "K-0", model, scope_id=scope)
    forge(nav, seed, CAP - 1)  # 2 000 rows in all
    got = ask(nav, "user", at(model, f"?s={scope}"))
    assert len(got.rows) == PAGE and got.message is None and got.next_cursor is not None


def test_the_cap_counts_rows_after_the_filter_not_before(
    nav: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With the cap at 3: three visible records older than two hidden ones are all searched. A
    filter after the limit would spend the places on the hidden ones and say "capped"."""
    monkeypatch.setattr(module, "CAP", 3)
    model = nav.stored(title="Plant")
    scope = scope_of(nav, model)
    for n in range(3):
        refer(nav, f"K-{n}", model, scope_id=scope)
    hidden_refer(nav, model, scope_id=scope)
    hidden_refer(nav, model, scope_id=scope)
    seen = ask(nav, "user", at(model, f"?s={scope}"))
    assert len(seen.rows) == 3 and seen.message is None
    assert ask(nav, "controller", at(model, f"?s={scope}")).message == REFERRERS_CAPPED


def test_a_walk_of_three_pages_has_no_duplicate_and_no_gap(nav: World) -> None:
    model = nav.register(title="Plant")
    scope = scope_of(nav, model)
    seed = refer(nav, "K-0", model, scope_id=scope)
    made = forge(nav, seed, 119)  # 120 rows in all
    pages = walk(nav, "user", at(model, f"?s={scope}"), PAGE)
    assert [len(p) for p in pages] == [50, 50, 20]
    walked = [i for page in pages for i in page]
    assert walked == [*reversed(made), seed] and len(set(walked)) == 120


def test_exactly_fifty_rows_have_no_cursor_and_fifty_one_have_one(nav: World) -> None:
    model = nav.register(title="Plant")
    scope = scope_of(nav, model)
    seed = refer(nav, "K-0", model, scope_id=scope)
    forge(nav, seed, 49)
    fifty = ask(nav, "user", at(model, f"?s={scope}"))
    assert len(fifty.rows) == 50 and fifty.next_cursor is None and fifty.message is None
    forge(nav, seed, 1, start=49)
    more = ask(nav, "user", at(model, f"?s={scope}"))
    assert len(more.rows) == 50 and more.next_cursor is not None
    last = ask(nav, "user", at(model, f"?s={scope}"), cursor=more.next_cursor)
    assert len(last.rows) == 1 and last.next_cursor is None


# --- the cursor ----------------------------------------------------------------------------------


@pytest.fixture
def paged(nav: World) -> tuple[World, str, str, str]:
    """A world with 3 readable records in one scope and the first page (limit 1) of ``dora``."""
    model = nav.register(title="Plant")
    scope = scope_of(nav, model)
    for n in range(3):
        refer(nav, f"K-{n}", model, scope_id=scope)
    fragment = at(model, f"?s={scope}")
    cursor = ask(nav, "controller", fragment, limit=1).next_cursor
    assert cursor is not None
    return nav, model, fragment, cursor


def test_a_good_cursor_continues_for_the_same_request(paged: tuple[World, str, str, str]) -> None:
    nav, _, fragment, cursor = paged
    nxt = ask(nav, "controller", fragment, cursor=cursor, limit=1)
    assert numbers(nxt) == ["K-1"] and nxt.next_cursor is not None
    assert nxt.next_cursor != cursor


def test_a_cursor_for_another_document_fragment_project_or_reader_is_bad(
    paged: tuple[World, str, str, str],
) -> None:
    nav, model, fragment, cursor = paged
    navigation_on(nav, OTHER)
    other_model = nav.register(title="Other")
    other_scope = scope_of(nav, model, "L9")
    for who, text_, project in (
        ("controller", at(other_model, f"?s={scope_of(nav, other_model)}"), PROJECT),  # document
        ("controller", at(model, f"?s={other_scope}"), PROJECT),  # fragment
        ("controller", at(model, f"?e={G1}"), PROJECT),  # fragment, another kind of place
        ("controller", fragment, OTHER),  # project
        ("admin", fragment, PROJECT),  # a reader of the same clearance: another account
        ("user", fragment, PROJECT),  # a reader of another clearance
    ):
        with pytest.raises(BadCursor):
            ask(nav, who, text_, cursor=cursor, limit=1, project=project)


def test_a_damaged_or_foreign_cursor_is_bad(paged: tuple[World, str, str, str]) -> None:
    nav, _, fragment, cursor = paged
    flipped = ("B" if cursor[0] != "B" else "C") + cursor[1:]
    tail = cursor[:-1] + ("B" if cursor[-1] != "B" else "C")
    for bad in (
        "", "x", "!!", cursor[:-1], cursor[:40], cursor + "A", cursor + "=", flipped, tail,
        cursor.replace("A", "é"), "A" * len(cursor), "\x00" * 83,
    ):  # fmt: skip
        with pytest.raises(BadCursor):
            ask(nav, "controller", fragment, cursor=bad, limit=1)
    with pytest.raises(BadCursor):  # one that another key made
        ask(nav, "controller", fragment, cursor=cursor, limit=1, key=OTHER_KEY)


def test_a_flipped_bit_in_every_byte_is_bad(paged: tuple[World, str, str, str]) -> None:
    import base64

    nav, _, fragment, cursor = paged
    raw = base64.urlsafe_b64decode(cursor + "=")
    for at_ in range(len(raw)):
        damaged = bytearray(raw)
        damaged[at_] ^= 0x01
        text_ = base64.urlsafe_b64encode(bytes(damaged)).decode().rstrip("=")
        with pytest.raises(BadCursor):
            ask(nav, "controller", fragment, cursor=text_, limit=1)


def test_a_forged_cursor_with_the_right_shape_and_no_key_is_bad(
    paged: tuple[World, str, str, str],
) -> None:
    import base64
    import struct

    nav, _, fragment, cursor = paged
    raw = base64.urlsafe_b64decode(cursor + "=")
    forged = struct.pack(">I", 0) + raw[4:30] + hashlib.sha256(raw[:30]).digest()
    with pytest.raises(BadCursor):
        ask(
            nav,
            "controller",
            fragment,
            cursor=base64.urlsafe_b64encode(forged).decode().rstrip("="),
        )


def test_a_cursor_reads_as_bad_whatever_the_model_is(nav: World) -> None:
    """The cursor is opened before the model is read, so a bad one tells nothing about the model."""
    secret = secret_model(nav)
    visible = nav.register(title="Plant")
    for model in (secret, MISSING, visible):
        with pytest.raises(BadCursor):
            ask(nav, "user", at(model, f"?e={G1}"), cursor="A" * 83)


def test_a_bad_cursor_is_not_looked_at_when_navigation_is_off(world: World) -> None:
    model = world.register(title="Plant")
    got = ask(world, "user", at(model, f"?e={G1}"), cursor="garbage")
    assert got.refused is True


def test_an_empty_page_carries_no_cursor(paged: tuple[World, str, str, str]) -> None:
    nav, model, fragment, cursor = paged
    none = ask(nav, "controller", at(model, f"?s={MISSING}"))
    assert none.refused is True and none.next_cursor is None
    empty = ask(nav, "user", at(nav.register(title="Empty"), f"?e={G1}"))
    assert empty.next_cursor is None and empty.rows == ()


def test_the_cursor_is_short_and_the_key_has_its_own_label() -> None:
    assert derive_cursor_key(b"s" * 32) != bytes_token.derive_key(b"s" * 32)
    assert (
        derive_cursor_key(b"s" * 32)
        == hmac.new(b"s" * 32, b"referrers-cursor-v1", hashlib.sha256).digest()
    )
    with pytest.raises(ValueError, match="empty"):
        derive_cursor_key(b"")


# --- nothing leaks, nothing is written -------------------------------------------------------


def test_no_xref_column_yet_is_the_no_row_answer(nav: World) -> None:
    model = nav.register(title="Plant")
    with open_uow(nav.db, readonly=True) as uow:
        assert "pset__xref__kind" not in table_columns(uow.conn(), "cur_core_record")
    make(nav, "quality.PunchItem", "K-1")  # a record, but no xref ever written
    got = ask(nav, "controller", at(model, f"?e={G1}"))
    assert got == ReferrersAnswer((), None, REFERRERS_NONE, False)
    assert ask(nav, "controller", at(model, f"?s={MISSING}")).refused is True  # still resolved


def test_hostile_stored_text_is_cleaned_to_one_line_and_the_message_is_fixed(nav: World) -> None:
    model = nav.register(title="Plant")
    scope = scope_of(nav, model)
    evil = "A‮B\nC\r<script>x</script>​" + "z" * 300
    record = make(nav, "quality.PunchItem", "K-1", title=evil)
    put_xref(nav, record, kind="model", document_id=model, scope_id=scope, location_text=evil[:200])
    got = ask(nav, "controller", at(model, f"?s={scope}"))
    (row,) = got.rows
    for shown in (row.title, row.location_text, row.number):
        assert shown.isprintable() and "\n" not in shown and "‮" not in shown
    assert row.title.startswith("AB" + "C<script>x</script>") and len(row.title) <= 120
    assert got.message in FIXED and got.message is None
    assert set(vars(got)) == {
        "rows",
        "next_cursor",
        "message",
        "refused",
        "malformed",
    }


def test_the_answer_never_holds_a_text_but_the_fixed_ones(nav: World) -> None:
    model = nav.register(title="Plant")
    texts = {
        ask(nav, who, at(model, f"?e={G1}"), limit=1).message
        for who in ("user", "agent", "controller")
    }
    texts.add(ask(nav, "user", "garbage").message)
    assert texts <= FIXED


def test_it_reads_one_statement_for_the_rows_and_writes_nothing(nav: World) -> None:
    model = nav.stored(title="Plant")
    scope = scope_of(nav, model)
    refer(nav, "K-1", model, scope_id=scope)
    hidden_refer(nav, model, scope_id=scope)
    before = (nav.count("events"), nav.count("cur_core_record"))
    for reader in ("user", "controller", "system"):
        _, reads = count_selects(nav, reader, at(model, f"?s={scope}"))
        assert reads == 1, reader  # one read of the six types, not one for each
    assert (nav.count("events"), nav.count("cur_core_record")) == before


# --- the title of a scope the reader cannot read (security finding F1) -------------------------

SCOPE_TITLE = "ZZ-SCOPE-TITLE-4417"


@pytest.mark.parametrize("reader", sorted(READERS))
def test_a_row_whose_scope_the_reader_cannot_read_shows_the_model_title_only(
    nav: World, reader: str
) -> None:
    """A record written when its scope was readable (or by an older deployment) keeps the stored
    text "model, scope"; the reverse read gives that text only to a reader who reads the scope."""
    model = nav.register(title="Plant")
    secret_scope = str(
        nav.call(
            "dora", "AddScope", model_id=model, title=SCOPE_TITLE,
            storage="stored", document_id=nav.secret_doc,
        ).stream_id
    )  # fmt: skip
    open_scope = scope_of(nav, model, title="L2")
    with without_xref_guard():  # the state the guard now refuses
        old = refer(
            nav, "K-1", model, scope_id=secret_scope,
            fragment=at(model, f"?s={secret_scope}&e={G1}"), location_text=f"Plant, {SCOPE_TITLE}",
        )  # fmt: skip
        plain = refer(
            nav, "K-2", model, scope_id=open_scope, fragment=at(model, f"?s={open_scope}&e={G1}"),
            location_text="Plant, L2",
        )  # fmt: skip
    got = ask(nav, reader, at(model, f"?e={G1}"))
    if reader == "agent":
        assert (got.refused, got.rows, got.message) == (True, (), REFUSAL_TEXT)
        return
    reads = reader in SEES_RESTRICTED
    texts = {r.record_id: r.location_text for r in got.rows}
    assert texts == {old: f"Plant, {SCOPE_TITLE}" if reads else "Plant", plain: "Plant, L2"}
    assert (SCOPE_TITLE in repr(got)) is reads
    by_scope = ask(nav, reader, at(model, f"?s={secret_scope}"))  # naming it needs reading it
    if reads:
        assert {r.record_id: r.location_text for r in by_scope.rows} == {
            old: f"Plant, {SCOPE_TITLE}"
        }
    else:
        assert (by_scope.refused, by_scope.rows, by_scope.message) == (True, (), REFUSAL_TEXT)
        assert SCOPE_TITLE not in repr(by_scope)


def test_a_scope_that_is_gone_is_no_scope_the_reader_may_read(nav: World) -> None:
    model = nav.register(title="Plant")
    with without_xref_guard():
        refer(
            nav, "K-1", model, scope_id=MISSING, fragment=at(model, f"?e={G1}"),
            location_text=f"Plant, {SCOPE_TITLE}",
        )  # fmt: skip
    got = ask(nav, "controller", at(model, f"?e={G1}"))
    assert [r.location_text for r in got.rows] == ["Plant"]


def test_the_scope_titles_are_checked_in_one_read_and_only_when_a_row_needs_it(nav: World) -> None:
    """No row at a scope, or every row at the scope the reader named: no extra read; otherwise one
    statement for all the rows' scopes (not one for each row)."""
    model = nav.register(title="Plant")
    one, two = scope_of(nav, model), scope_of(nav, model, "L3")

    def scope_reads(fragment: str) -> int:
        seen: list[str] = []
        with open_uow(nav.db, readonly=True) as uow:
            conn = uow.conn()
            viewer = viewer_of(conn, "dora")

            @event.listens_for(conn, "before_cursor_execute")
            def _(c: Any, cursor: Any, statement: str, *rest: Any) -> None:
                seen.append(statement)

            referrers(uow, viewer, PROJECT, "user:dora", fragment, cursor=None, key=KEY)
        return len([s for s in seen if "s.id IN" in s])

    refer(nav, "K-1", model, fragment=at(model, f"?e={G1}"))
    assert scope_reads(at(model, f"?e={G1}")) == 0  # a row at no scope
    refer(nav, "K-2", model, scope_id=one, fragment=at(model, f"?s={one}&e={G1}"))
    refer(nav, "K-3", model, scope_id=two, fragment=at(model, f"?s={two}&e={G1}"))
    refer(nav, "K-4", model, scope_id=two, fragment=at(model, f"?s={two}&e={G1}"))
    assert scope_reads(at(model, f"?e={G1}")) == 1  # two scopes, three rows: one read
    assert scope_reads(at(model, f"?s={one}")) == 0  # the scope the reader named is read already
