"""``locations_for``: where a record sits, as one reader may read it (P2-MOD2 S5).

Five readers over a world with a stored model on a public document, one on a restricted document,
an external model, a stored drawing with a PDF and an external drawing. Each reader gets exactly
the hits they may read, each with the link that opens it; hidden, missing and unknown answer alike.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy import text as sql
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.locators import (
    BadCursor,
    DrawingHit,
    FakeLocator,
    Hit,
    ModelHit,
    use_locators,
)
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import create_module_record
from tl_core.settings import lock_setting, resolver, service, set_setting
from tl_core.viewer import pane
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models import locations as loc
from tl_mod_models import views
from tl_mod_models.locations import (
    LocationHit,
    LocationsAnswer,
    OpenLink,
    locations_for,
)
from tl_mod_models.notice import EXTERNAL_NOTICE
from tl_testkit.models.world import FIXTURES, SCOPE, World, without_xref_guard
from tl_testkit.subjects import fill_subjects

USER = cf.Viewer(actor="user:uma", level=0, account="user:uma")
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")
AGENT = cf.Viewer(actor="agent:bot", level=0, account="")
ADMIN = cf.Viewer(actor="user:ada", level=1, account="user:ada")
with cf.system_view():
    SYSTEM = cf.current_viewer()
READERS = {"user": USER, "controller": CONTROLLER, "agent": AGENT, "admin": ADMIN, "system": SYSTEM}
PERSONS = {"user": "user:uma", "controller": "user:dora", "admin": "user:ada"}
MAY_READ_RESTRICTED = {"controller", "admin", "system"}
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
VIEWER_ORIGIN = "https://viewer.example.org"
PRODUCT = "https://app.example.com"
REGION = ("0.1", "0.2", "0.5", "0.6")


@dataclass
class Ids:
    open_model: str
    secret_model: str
    external: str
    ext_drawing: str
    open_revision: str
    other_revision: str
    secret_revision: str
    file_id: str
    other_file_id: str
    record: str  # a record the five hits hang on (served by a scripted locator)
    hits: dict[str, Hit]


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
            SimpleNamespace(value=PRODUCT) if key == pane.KEY_PRODUCT else resolve(conn, key, **kw)
        ),
    )


def put(world: World, key: str, value: Any, layer: str) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=key, layer=layer, value=value, actor="system:test", source="test",
            reason="test", accept_risk=True,
        )  # fmt: skip


def pane_on(world: World) -> None:
    put(world, "viewer.origin", VIEWER_ORIGIN, "company")
    put(world, "viewer.pane.allowed", True, "company")
    put(world, "viewer.pane.enabled", True, "project:P123")


def file_of(dw: DocumentsWorld, number: str) -> tuple[str, str]:
    dw.create_revision(number)
    dw.attach(number, "A")
    dw.issue(number, "A")
    rev = dw.revision(number, "A")
    row = dw.rows("SELECT file_id FROM cur_files WHERE record_id = :r", r=rev.id)
    return rev.id, str(row[0]["file_id"])


def raise_record(world: World, key: str = "K-1") -> tuple[str, int]:
    with open_uow(world.db) as uow:
        made = create_module_record(
            uow,
            Command(actor="user:dora", source="test", scope=SCOPE),
            record_type="quality.PunchItem",
            title=key,
            key=key,
        )
        fill_subjects(uow.conn(), [made.stream_id])
    return made.stream_id, made.version


def put_xref(world: World, record: tuple[str, int], **values: Any) -> str:
    stream_id, version = record
    with open_uow(world.db) as uow:
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:dora", source="test", scope=SCOPE, stream_id=stream_id,
                expected_version=version, pset="xref", layer="standard", values=values,
            ),
        )  # fmt: skip
    return stream_id


def put_stale_xref(world: World, record: tuple[str, int], **values: Any) -> str:
    """A value the write guard refuses (a hidden or missing model on a public record), written
    where the guard is not installed, to prove that the reader side still answers as one."""
    with without_xref_guard():
        return put_xref(world, record, **values)


@pytest.fixture
def ids(world: World, tmp_path: Path) -> Ids:
    dw = DocumentsWorld(world.db, tmp_path / "objects")
    world.document("DOC-0003")
    with cf.system_view():
        open_rev, file_id = file_of(dw, "DOC-0001")
        secret_rev, _ = file_of(dw, "DOC-0002")
        other_rev, other_file = file_of(dw, "DOC-0003")
    open_model = world.stored(title="Open stored")
    secret_model = world.stored(doc=world.secret_doc, title="Secret stored")
    external = world.register(title="External")
    ext_drawing = world.register(title="External drawing set")
    record = raise_record(world, "R-HOLDER")[0]
    drawing = f"tlf:1/d/{world.open_doc}@{open_rev}?p=2&r={','.join(REGION)}"
    hits: dict[str, Hit] = {
        "open": ModelHit(world.open_doc, open_model, f"tlf:1/m/{open_model}@~", "Open", None, "t"),
        "secret": ModelHit(
            world.secret_doc, secret_model, f"tlf:1/m/{secret_model}@~", "Secret", None, "t"
        ),
        "external": ModelHit(external, external, f"tlf:1/m/{external}@~", "Outside", None, "t"),
        "pdf": DrawingHit(world.open_doc, drawing, "Sheet", None, "t"),
        "ext_drawing": DrawingHit(ext_drawing, f"tlf:1/d/{ext_drawing}@~?p=1", "Set", None, "t"),
    }
    return Ids(
        open_model=open_model, secret_model=secret_model, external=external,
        ext_drawing=ext_drawing, open_revision=open_rev, other_revision=other_rev,
        secret_revision=secret_rev, file_id=file_id, other_file_id=other_file, record=record,
        hits=hits,
    )  # fmt: skip


@pytest.fixture
def scripted(ids: Ids, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """``TL_LOCATOR=fake`` over the five hits of the holder record (a scripted locator)."""
    monkeypatch.setenv("TL_LOCATOR", "fake")
    fake = FakeLocator.from_hits({ids.record: list(ids.hits.values())}, index_as_of="2026-12-01")
    with use_locators({"fake": lambda conn: fake}):
        yield


def ask(
    world: World,
    reader: str,
    record: str,
    *,
    kinds: Sequence[Any] = (),
    limit: int = 20,
    cursor: str | None = None,
) -> LocationsAnswer:
    with open_uow(world.db, readonly=True) as uow:
        return locations_for(
            uow, READERS[reader], PERSONS.get(reader), record, kinds, limit, cursor
        )


def fragments(answer: LocationsAnswer) -> set[str]:
    return {h.fragment for h in answer.hits}


def by_label(answer: LocationsAnswer) -> dict[str, LocationHit]:
    return {h.label: h for h in answer.hits}


# --- five readers ----------------------------------------------------------------------------


@pytest.mark.parametrize("reader", list(READERS))
def test_each_reader_gets_exactly_the_hits_they_may_read(
    world: World, ids: Ids, scripted: None, reader: str
) -> None:
    answer = ask(world, reader, ids.record)
    wanted = {"Open", "Outside", "Sheet", "Set"}
    if reader in MAY_READ_RESTRICTED:
        wanted.add("Secret")
    assert {h.label for h in answer.hits} == wanted
    assert answer.offered is True
    assert answer.index_as_of == "2026-12-01" and answer.next_cursor is None


def test_notice_is_on_the_hit_of_an_external_model_and_on_no_other(
    world: World, ids: Ids, scripted: None
) -> None:
    hits = by_label(ask(world, "controller", ids.record))
    assert (
        hits["Outside"].notice == EXTERNAL_NOTICE == "external, access not enforced by the platform"
    )
    assert hits["Set"].notice == EXTERNAL_NOTICE  # an external drawing is an external model
    for label in ("Open", "Secret", "Sheet"):
        assert hits[label].notice is None


def test_the_hit_carries_its_kind_fragment_label_and_matched_text(
    world: World, ids: Ids, scripted: None
) -> None:
    hits = by_label(ask(world, "user", ids.record))
    assert hits["Open"] == LocationHit(
        kind="model", fragment=f"tlf:1/m/{ids.open_model}@~", label="Open", confidence=None,
        matched_on="t", notice=None, open=OpenLink("none"),
    )  # fmt: skip
    assert hits["Sheet"].kind == "drawing" and hits["Sheet"].matched_on == "t"


# --- open ------------------------------------------------------------------------------------


def test_with_the_pane_off_every_hit_opens_as_none_except_the_stored_pdf(
    world: World, ids: Ids, scripted: None
) -> None:
    for reader in READERS:  # the default: no origin, no switch
        for hit in ask(world, reader, ids.record).hits:
            if hit.label == "Sheet":
                assert hit.open.kind == "pdf"
            else:
                assert hit.open == OpenLink("none", None)


def test_with_the_pane_on_a_hit_on_a_models_record_opens_in_the_pane(
    world: World, ids: Ids, scripted: None
) -> None:
    pane_on(world)
    for reader in ("user", "controller", "admin"):
        hits = by_label(ask(world, reader, ids.record))
        for label in ("Open", "Outside", "Set"):
            assert hits[label].open == OpenLink("pane", None)
        assert hits["Sheet"].open.kind == "pdf"  # a stored drawing opens through the PDF page
    assert by_label(ask(world, "controller", ids.record))["Secret"].open.kind == "pane"


@pytest.mark.parametrize("reader", ["agent", "system"])
def test_no_person_no_pane(world: World, ids: Ids, scripted: None, reader: str) -> None:
    pane_on(world)
    kinds = {h.open.kind for h in ask(world, reader, ids.record).hits}
    assert kinds == {"none", "pdf"}


def test_the_pane_off_for_the_person_gives_none_personal_switch_and_company_lock(
    world: World, ids: Ids, scripted: None
) -> None:
    pane_on(world)
    assert by_label(ask(world, "user", ids.record))["Open"].open.kind == "pane"  # the control
    put(world, "ui.web.viewer_pane", False, "user:uma")  # the person turns it off
    assert by_label(ask(world, "user", ids.record))["Open"].open.kind == "none"
    assert by_label(ask(world, "controller", ids.record))["Open"].open.kind == "pane"
    put(world, "ui.web.viewer_pane", False, "company")  # the company fixes it off for everyone
    with open_uow(world.db) as uow:
        lock_setting(
            uow, key="ui.web.viewer_pane", locked=True, bounds=None, actor="system:test",
            source="test", reason="t",
        )  # fmt: skip
    for reader in ("user", "controller", "admin"):
        assert {h.open.kind for h in ask(world, reader, ids.record).hits} <= {"none", "pdf"}


def test_a_stored_drawing_opens_the_pdf_page_with_page_and_box_exact(
    world: World, ids: Ids, scripted: None
) -> None:
    hit = by_label(ask(world, "user", ids.record))["Sheet"]
    assert hit.open == OpenLink(
        "pdf", f"/web/p/P123/files/{ids.file_id}/view?page=2&box=0.1,0.2,0.5,0.6"
    )


def test_a_pdf_link_without_a_region_has_no_box_and_a_floating_revision_takes_the_current_one(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    hit = DrawingHit(world.open_doc, f"tlf:1/d/{world.open_doc}@~?p=3", "Floating", None, "t")
    monkeypatch.setenv("TL_LOCATOR", "fake")
    fake = FakeLocator.from_hits({ids.record: [hit]})
    with use_locators({"fake": lambda conn: fake}):
        (shown,) = ask(world, "user", ids.record).hits
    assert shown.open == OpenLink("pdf", f"/web/p/P123/files/{ids.file_id}/view?page=3")


def test_the_pdf_is_a_file_of_the_revision_the_fragment_names_not_of_the_document(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A revision of another document under this document's fragment opens nothing, and a
    revision of this document opens its own file (never the file of another revision)."""
    named = DrawingHit(
        world.open_doc, f"tlf:1/d/{world.open_doc}@{ids.other_revision}?p=1", "Mixed", None, "t"
    )
    monkeypatch.setenv("TL_LOCATOR", "fake")
    fake = FakeLocator.from_hits({ids.record: [named]})
    with use_locators({"fake": lambda conn: fake}):
        (shown,) = ask(world, "controller", ids.record).hits
    assert shown.open == OpenLink("none")
    assert ids.other_file_id not in repr(shown)


def test_a_revision_of_a_hidden_document_under_a_readable_one_opens_nothing(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    hidden = DrawingHit(
        world.open_doc, f"tlf:1/d/{world.open_doc}@{ids.secret_revision}?p=1", "Hid", None, "t"
    )
    monkeypatch.setenv("TL_LOCATOR", "fake")
    fake = FakeLocator.from_hits({ids.record: [hidden]})
    with use_locators({"fake": lambda conn: fake}):
        (shown,) = ask(world, "user", ids.record).hits  # the hit's document is readable
    assert shown.open == OpenLink("none")  # the revision of a hidden document opens nothing
    assert ids.file_id not in repr(shown)


def test_a_stored_drawing_with_no_pdf_opens_nothing(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dw = DocumentsWorld(world.db, tmp_path / "objects")
    other = world.document("DOC-0004")
    with cf.system_view():
        dw.create_revision("DOC-0004")
        dw.attach("DOC-0004", "A", slot="native", data=b"x", name="plan.dwg")
        dw.issue("DOC-0004", "A")
        revision = dw.revision("DOC-0004", "A").id
    hit = DrawingHit(other, f"tlf:1/d/{other}@{revision}?p=1", "Native", None, "t")
    monkeypatch.setenv("TL_LOCATOR", "fake")
    fake = FakeLocator.from_hits({ids.record: [hit]})
    with use_locators({"fake": lambda conn: fake}):
        (shown,) = ask(world, "user", ids.record).hits
    assert shown.open == OpenLink("none")


@pytest.mark.parametrize(
    ("content_type", "name", "expected"),
    [
        ("application/pdf", "x.bin", True),
        ("application/octet-stream", "Sheet.PDF", True),
        ("application/octet-stream", "sheet.dwg", False),
        ("text/plain", "pdf", False),
    ],
)
def test_is_pdf_is_the_web_viewers_rule(content_type: str, name: str, expected: bool) -> None:
    assert loc.is_pdf(content_type, name) is expected


def test_a_link_is_built_from_ids_and_escapes_what_it_holds() -> None:
    assert loc._project_key("project:P123") == "P123"  # pyright: ignore[reportPrivateUsage]
    for bad in (None, "company", "project:", "project:a/b", "project:a b", "project:" + "x" * 65):
        assert loc._project_key(bad) is None  # pyright: ignore[reportPrivateUsage]


# --- one batch read, and nothing before the filter ------------------------------------------


def test_one_models_statement_for_a_page_of_twenty_hits(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    gids = [f"2O2Fr$t4X7Zf8NOew3FL{c}{d}" for c in "ABCDE" for d in "0123"]
    many: list[Hit] = [
        ModelHit(
            ids.external if n % 2 else world.open_doc,
            ids.external if n % 2 else ids.open_model,
            f"tlf:1/m/{ids.external if n % 2 else ids.open_model}@~?e={gid}",
            f"H{n}", None, "t",
        )
        for n, gid in enumerate(gids)
    ]  # fmt: skip
    assert len(many) == 20
    monkeypatch.setenv("TL_LOCATOR", "fake")
    fake = FakeLocator.from_hits({ids.record: many})
    seen: list[str] = []
    with use_locators({"fake": lambda conn: fake}), open_uow(world.db, readonly=True) as uow:

        @event.listens_for(uow.conn(), "before_cursor_execute")
        def _(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
            seen.append(statement)

        answer = locations_for(uow, USER, "user:uma", ids.record, (), 20, None)
    assert len(answer.hits) == 20
    models = [s for s in seen if "AS revisions" in s]  # the one statement of ``_model_sql``
    assert len(models) == 1


def test_the_batch_read_never_names_a_hidden_hit(
    world: World, ids: Ids, scripted: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[set[str]] = []
    real = views.get_models

    def spy(conn: Any, scope: str, wanted: Any, **kw: Any) -> Any:
        asked.append(set(wanted))
        return real(conn, scope, wanted, **kw)

    monkeypatch.setattr(views, "get_models", spy)
    ask(world, "agent", ids.record)
    assert len(asked) == 1
    assert ids.secret_model not in asked[0]  # the filter ran first
    assert {ids.open_model, ids.external, ids.ext_drawing} <= asked[0]


def test_get_models_is_one_statement_with_the_class_filter(world: World, ids: Ids) -> None:
    with open_uow(world.db, readonly=True) as uow:
        got = views.get_models(
            uow.conn(), SCOPE, [ids.open_model, ids.secret_model, ids.external, MISSING, ""],
            viewer=AGENT,
        )  # fmt: skip
        assert set(got) == {ids.open_model, ids.external}
        assert got[ids.open_model].title == "Open stored"
        assert views.get_models(uow.conn(), SCOPE, [], viewer=AGENT) == {}
        everything = views.get_models(
            uow.conn(), SCOPE, [ids.open_model, ids.secret_model], viewer=CONTROLLER
        )
        assert set(everything) == {ids.open_model, ids.secret_model}
        assert views.get_models(uow.conn(), "project:OTHER", [ids.open_model], viewer=SYSTEM) == {}


# --- the twin: hidden is missing --------------------------------------------------------------


@pytest.mark.parametrize("reader", ["user", "agent"])
def test_no_xref_a_hidden_model_a_missing_model_and_all_hidden_are_one_answer(
    world: World, ids: Ids, reader: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_LOCATOR", "xref")
    plain = raise_record(world, "K-PLAIN")[0]
    hidden = put_stale_xref(
        world, raise_record(world, "K-H"), kind="model", document_id=ids.secret_model
    )
    missing = put_stale_xref(world, raise_record(world, "K-M"), kind="model", document_id=MISSING)
    drawing = put_stale_xref(
        world, raise_record(world, "K-D"), kind="drawing", document_id=world.secret_doc, page=1
    )
    answers = [ask(world, reader, r) for r in (plain, hidden, missing, drawing)]
    assert answers[0] == LocationsAnswer((), None, None, True)
    assert all(a == answers[0] and repr(a) == repr(answers[0]) for a in answers)
    # the control: the reader who may read the model sees the hit
    shown = ask(world, "controller", hidden)
    assert [h.kind for h in shown.hits] == ["model"]


def test_a_page_whose_hits_are_all_hidden_equals_a_page_with_no_hits(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    only_hidden = [ids.hits["secret"]]
    monkeypatch.setenv("TL_LOCATOR", "fake")
    fake = FakeLocator.from_hits({ids.record: only_hidden}, index_as_of="2026-12-01")
    with use_locators({"fake": lambda conn: fake}):
        hidden = ask(world, "agent", ids.record)
        none_there = ask(world, "agent", raise_record(world, "K-NONE")[0])
    assert hidden == none_there and repr(hidden) == repr(none_there)
    assert hidden.index_as_of is None and hidden.next_cursor is None


def test_a_hidden_record_and_a_missing_record_raise_the_same_error_and_text(
    world: World, ids: Ids, scripted: None
) -> None:
    errors: list[tuple[type, str]] = []
    for record in (world.secret_doc, MISSING):
        with pytest.raises(RecordNotFoundError) as caught:
            ask(world, "agent", record)
        errors.append((type(caught.value), str(caught.value).replace(record, "<id>")))
    assert errors[0] == errors[1]
    assert ask(world, "controller", world.secret_doc).hits == ()  # the control: it exists


def test_no_answer_type_has_a_total_a_count_or_an_id_gap() -> None:
    for kind in (LocationsAnswer, LocationHit, OpenLink):
        names = {f.name for f in dataclasses.fields(kind)}
        assert not {n for n in names if "total" in n or "count" in n or n in ("id", "ids", "gap")}
        assert not hasattr(kind, "total") and not hasattr(kind, "count")
    assert [f.name for f in dataclasses.fields(LocationsAnswer)] == [
        "hits", "next_cursor", "index_as_of", "offered",
    ]  # fmt: skip
    assert [f.name for f in dataclasses.fields(LocationHit)] == [
        "kind", "fragment", "label", "confidence", "matched_on", "notice", "open",
    ]  # fmt: skip


def test_the_answers_are_frozen() -> None:
    answer = LocationsAnswer((), None, None, False)
    with pytest.raises(dataclasses.FrozenInstanceError):
        answer.offered = True  # type: ignore[misc]


# --- the xref locator end to end -------------------------------------------------------------


def test_an_xref_record_answers_through_the_active_locator_for_each_reader(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_LOCATOR", "xref")
    pane_on(world)
    shown = put_xref(world, raise_record(world, "K-S"), kind="model", document_id=ids.open_model)
    secret = put_stale_xref(
        world, raise_record(world, "K-X"), kind="model", document_id=ids.secret_model
    )
    sheet = put_xref(
        world, raise_record(world, "K-P"), kind="drawing", document_id=world.open_doc,
        revision_id=ids.open_revision, page=2,
    )  # fmt: skip
    for reader in READERS:
        assert fragments(ask(world, reader, shown)) == {f"tlf:1/m/{ids.open_model}@~"}
        may = reader in MAY_READ_RESTRICTED
        assert bool(ask(world, reader, secret).hits) is may
        (pdf,) = ask(world, reader, sheet).hits
        assert pdf.open == OpenLink("pdf", f"/web/p/P123/files/{ids.file_id}/view?page=2")
    assert ask(world, "user", shown).hits[0].open.kind == "pane"
    assert ask(world, "agent", shown).hits[0].open.kind == "none"


def test_the_locator_none_is_offered_false_and_an_empty_answer(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TL_LOCATOR", raising=False)
    answer = ask(world, "controller", ids.record)
    assert answer == LocationsAnswer((), None, None, False)
    monkeypatch.setenv("TL_LOCATOR", "xref")
    assert ask(world, "controller", ids.record).offered is True


def test_the_page_limit_the_cursor_and_the_kinds_follow_visible_page(
    world: World, ids: Ids, scripted: None
) -> None:
    first = ask(world, "controller", ids.record, limit=2)
    assert len(first.hits) == 2 and first.next_cursor is not None
    seen = {h.label for h in first.hits}
    second = ask(world, "controller", ids.record, limit=10, cursor=first.next_cursor)
    assert seen.isdisjoint({h.label for h in second.hits})
    assert len(seen) + len(second.hits) == 5 and second.next_cursor is None
    assert {h.kind for h in ask(world, "controller", ids.record, kinds=["model"]).hits} == {"model"}
    with pytest.raises(BadCursor):
        ask(world, "controller", ids.record, cursor="nope")
    for bad in (0, 51):
        with pytest.raises(ValueError, match="limit must be 1 to 50"):
            ask(world, "controller", ids.record, limit=bad)


def test_locations_for_writes_nothing(world: World, ids: Ids, scripted: None) -> None:
    tables = ("events", "cur_core_record", "cur_files", "cur_models_model")
    before = {t: world.count(t) for t in tables}
    snapshot = world.rows("SELECT id, version FROM cur_core_record ORDER BY id")
    for reader in READERS:
        ask(world, reader, ids.record)
    assert {t: world.count(t) for t in tables} == before
    assert world.rows("SELECT id, version FROM cur_core_record ORDER BY id") == snapshot
    assert world.scalar("SELECT count(*) FROM cur_core_record WHERE id = :i", i=ids.record) == 1


# --- the title and id of a scope the reader cannot read (security finding F1) ---------------

SCOPE_TITLE = "ZZ-SCOPE-TITLE-4417"


@pytest.mark.parametrize("reader", list(READERS))
def test_a_scope_the_reader_cannot_read_is_left_out_of_the_fragment_and_the_label(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch, reader: str
) -> None:
    """The scope's document is made restricted AFTER the xref was set (so the write guard passed):
    the readers of the restricted document still read the stored text, the others read the model
    title alone and a fragment without ``s``; the record itself stays readable by all."""
    monkeypatch.setenv("TL_LOCATOR", "xref")
    model = world.register(title="Unit 1")
    doc = world.document("DOC-0004")
    scope = str(
        world.call(
            "dora", "AddScope", model_id=model, title=SCOPE_TITLE, storage="stored", document_id=doc
        ).stream_id
    )
    stored = f"tlf:1/m/{model}@~?s={scope}"
    record = put_xref(
        world, raise_record(world, "K-F1"), kind="model", document_id=model, scope_id=scope,
        fragment=stored, location_text=f"Unit 1, {SCOPE_TITLE}",
    )  # fmt: skip
    seen = ask(world, reader, record)
    assert [(h.fragment, h.label) for h in seen.hits] == [(stored, f"Unit 1, {SCOPE_TITLE}")]
    with open_uow(world.db) as uow:  # reclassified later: the stand-in of the class rule
        uow.conn().execute(
            sql("UPDATE cur_documents_document SET confidentiality = 'restricted' WHERE id = :i"),
            {"i": doc},
        )
    after = ask(world, reader, record)
    (hit,) = after.hits
    if reader in MAY_READ_RESTRICTED:
        assert (hit.fragment, hit.label) == (stored, f"Unit 1, {SCOPE_TITLE}")
    else:
        assert (hit.fragment, hit.label) == (f"tlf:1/m/{model}@~", "Unit 1")
        assert SCOPE_TITLE not in repr(after) and scope not in repr(after)
    assert hit.kind == "model" and hit.matched_on == "xref"


def test_a_model_hit_with_no_scope_costs_no_scope_read(
    world: World, ids: Ids, scripted: None
) -> None:
    seen: list[str] = []
    with open_uow(world.db, readonly=True) as uow:

        @event.listens_for(uow.conn(), "before_cursor_execute")
        def _(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
            seen.append(statement)

        locations_for(uow, USER, "user:uma", ids.record, (), 20, None)
    assert not [s for s in seen if "s.id IN" in s]


def test_the_scopes_of_many_hits_are_one_read(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_LOCATOR", "fake")
    first, second = (
        str(
            world.call(
                "dora", "AddScope", model_id=ids.external, title=name, storage="external",
                locator=f"https://files.example.com/{name}.ifc",
            ).stream_id
        )
        for name in ("a", "b")
    )  # fmt: skip
    many: list[Hit] = [
        ModelHit(ids.external, ids.external, f"tlf:1/m/{ids.external}@~?s={s}", f"H{n}", None, "t")
        for n, s in enumerate((first, second, first))
    ]
    fake = FakeLocator.from_hits({ids.record: many})
    seen: list[str] = []
    with use_locators({"fake": lambda conn: fake}), open_uow(world.db, readonly=True) as uow:

        @event.listens_for(uow.conn(), "before_cursor_execute")
        def _(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
            seen.append(statement)

        answer = locations_for(uow, USER, "user:uma", ids.record, (), 20, None)
    assert sorted(h.label for h in answer.hits) == ["H0", "H1", "H2"]  # readable scopes: as stored
    assert len([s for s in seen if "s.id IN" in s]) == 1
