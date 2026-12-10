"""The read views as five readers, with twins, paging, the notice and the locator (P2-VP2 S5).

A hidden record answers as one that never existed: ``None`` for a ``get_*``, the same empty page
for an ``after``. Paging is a keyset after the filter, so hidden rows never shift a page.
"""

from __future__ import annotations

import ast
import dataclasses
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_mod_models import notice, views
from tl_mod_models.notice import EXTERNAL_NOTICE
from tl_testkit.models.world import ELSEWHERE, LOCATOR, OTHER_SCOPE, SCOPE, World, write_viewpoint

USER = cf.Viewer(actor="user:uma", level=0, account="user:uma")
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")
AGENT = cf.Viewer(actor="agent:bot", level=0, account="")
ADMIN = cf.Viewer(actor="user:ada", level=1, account="user:ada")
READERS = {"user": USER, "controller": CONTROLLER, "agent": AGENT, "admin": ADMIN, "system": None}
MAY_READ_RESTRICTED = {"controller", "admin", "system"}
NEVER = "01ARZ3NDEKTSV4RRFFQ69G5FAV"


def viewer_of(name: str) -> cf.Viewer:
    found = READERS[name]
    if found is not None:
        return found
    with cf.system_view():
        return cf.current_viewer()


def forced_restricted(world: World, model_id: str) -> None:
    """The stand-in of a class writer (none exists): force the class column of an external model."""
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_models_model SET confidentiality = 'restricted' WHERE id = :i"),
            {"i": model_id},
        )


@dataclass
class Ids:
    open_model: str = ""
    open_ext: str = ""
    hidden_model: str = ""  # stored, on the restricted document
    hidden_ext: str = ""  # external, class forced to restricted
    scopes: dict[str, str] = dataclasses.field(default_factory=dict[str, str])
    viewpoints: dict[str, str] = dataclasses.field(default_factory=dict[str, str])
    revision: str = ""  # first revision of the hidden external model
    doc_scope: str = ""  # a scope of an open model with a restricted document of its own
    doc_scope_viewpoint: str = ""  # a viewpoint pinned to it

    def hidden(self, kind: str) -> list[str]:
        if kind == "model":
            return [self.hidden_model, self.hidden_ext]
        if kind == "scope":
            return [self.scopes[self.hidden_model], self.scopes[self.hidden_ext], self.doc_scope]
        if kind == "viewpoint":
            return [
                self.viewpoints[self.hidden_model],
                self.viewpoints[self.hidden_ext],
                self.doc_scope_viewpoint,
            ]
        return [self.revision]

    def visible(self, kind: str) -> list[str]:
        models = [self.open_model, self.open_ext]
        if kind == "model":
            return models
        if kind == "scope":
            return [self.scopes[m] for m in models]
        if kind == "viewpoint":
            return [self.viewpoints[m] for m in models]
        return []


def build(world: World) -> Ids:
    ids = Ids()
    for name, storage in [
        ("open_model", "stored"),
        ("open_ext", "external"),
        ("hidden_model", "stored"),
        ("hidden_ext", "external"),
    ]:
        if storage == "stored":
            doc = world.secret_doc if name.startswith("hidden") else world.open_doc
            model = world.stored(doc=doc, title=name)
            place: dict[str, Any] = {"storage": "stored", "document_id": world.open_doc}
        else:
            model = world.register(title=name)
            place = {"storage": "external", "locator": LOCATOR}
        setattr(ids, name, model)
        made = world.call("dora", "AddScope", model_id=model, title=f"{name} scope", **place)
        ids.scopes[model] = str(made.stream_id)
        ids.viewpoints[model] = str(write_viewpoint(world, "dora", model).stream_id)
    ids.revision = world.revision_of(ids.hidden_ext)
    forced_restricted(world, ids.hidden_ext)
    own = world.call(
        "dora",
        "AddScope",
        model_id=ids.open_model,
        title="restricted part",
        storage="stored",
        document_id=world.secret_doc,
    )
    ids.doc_scope = str(own.stream_id)
    ids.doc_scope_viewpoint = str(
        write_viewpoint(world, "dora", ids.open_model, model_scope_id=ids.doc_scope).stream_id
    )
    return ids


def everything(conn: Connection, ids: Ids, viewer: cf.Viewer) -> dict[str, Any]:
    """Every view, asked for every id of the build, as a reader reads it."""
    every = ids.hidden("model") + ids.visible("model")
    return {
        "models": views.list_models(conn, SCOPE, viewer=viewer),
        "scopes": views.list_scopes(conn, SCOPE, viewer=viewer),
        "get_model": {i: views.get_model(conn, SCOPE, i, viewer=viewer) for i in every},
        "get_scope": {
            i: views.get_scope(conn, SCOPE, i, viewer=viewer)
            for i in ids.hidden("scope") + ids.visible("scope")
        },
        "get_viewpoint": {
            i: views.get_viewpoint(conn, SCOPE, i, viewer=viewer)
            for i in ids.hidden("viewpoint") + ids.visible("viewpoint")
        },
        "revisions": {m: views.revisions_of(conn, SCOPE, m, viewer=viewer) for m in every},
    }


@pytest.mark.parametrize("reader", list(READERS))
def test_every_view_answers_each_reader_what_the_filter_says(world: World, reader: str) -> None:
    ids = build(world)
    sees_all = reader in MAY_READ_RESTRICTED
    with open_uow(world.db, readonly=True) as uow:
        got = everything(uow.conn(), ids, viewer_of(reader))
    listed_models = {m.id for m in got["models"]}
    listed_scopes = {s.id for s in got["scopes"]}
    for kind, shown, listed in (
        ("model", got["get_model"], listed_models),
        ("scope", got["get_scope"], listed_scopes),
        ("viewpoint", got["get_viewpoint"], None),
    ):
        for found in ids.visible(kind):
            assert shown[found] is not None, (kind, reader)
            assert listed is None or found in listed
        for hidden in ids.hidden(kind):
            assert (shown[hidden] is not None) is sees_all, (kind, reader)
            if listed is not None:
                assert (hidden in listed) is sees_all, (kind, reader)
    assert bool(got["revisions"][ids.hidden_ext]) is sees_all
    assert got["revisions"][ids.open_ext]
    assert got["revisions"][ids.open_model] == []


@pytest.mark.parametrize("reader", ["user", "agent"])
def test_a_hidden_id_and_a_never_existing_id_read_the_same(world: World, reader: str) -> None:
    ids = build(world)
    with open_uow(world.db, readonly=True) as uow:
        conn, viewer = uow.conn(), viewer_of(reader)
        for hidden in ids.hidden("model"):
            assert repr(views.get_model(conn, SCOPE, hidden, viewer=viewer)) == repr(
                views.get_model(conn, SCOPE, NEVER, viewer=viewer)
            )
            assert repr(views.revisions_of(conn, SCOPE, hidden, viewer=viewer)) == repr(
                views.revisions_of(conn, SCOPE, NEVER, viewer=viewer)
            )
            assert repr(views.list_models(conn, SCOPE, viewer=viewer, after=hidden)) == repr(
                views.list_models(conn, SCOPE, viewer=viewer, after=NEVER)
            )
        for hidden in ids.hidden("scope"):
            assert repr(views.get_scope(conn, SCOPE, hidden, viewer=viewer)) == repr(
                views.get_scope(conn, SCOPE, NEVER, viewer=viewer)
            )
            assert repr(views.list_scopes(conn, SCOPE, viewer=viewer, after=hidden)) == repr(
                views.list_scopes(conn, SCOPE, viewer=viewer, after=NEVER)
            )
        for hidden in ids.hidden("viewpoint"):
            assert repr(views.get_viewpoint(conn, SCOPE, hidden, viewer=viewer)) == repr(
                views.get_viewpoint(conn, SCOPE, NEVER, viewer=viewer)
            )
        assert views.get_viewpoint(conn, SCOPE, ids.hidden("viewpoint")[0], viewer=viewer) is None


def test_the_default_viewer_is_the_lowest_clearance_for_every_view(world: World) -> None:
    ids = build(world)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert {m.id for m in views.list_models(conn, SCOPE)} == set(ids.visible("model"))
        assert {s.id for s in views.list_scopes(conn, SCOPE)} == set(ids.visible("scope"))
        for hidden in ids.hidden("viewpoint"):
            assert views.get_viewpoint(conn, SCOPE, hidden) is None
        assert views.get_viewpoint(conn, SCOPE, ids.visible("viewpoint")[0]) is not None


def test_a_viewpoint_of_a_scope_with_a_hidden_document_is_hidden_with_it(world: World) -> None:
    ids = build(world)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert views.get_viewpoint(conn, SCOPE, ids.doc_scope_viewpoint, viewer=USER) is None
        assert views.get_scope(conn, SCOPE, ids.doc_scope, viewer=USER) is None
        found = views.get_viewpoint(conn, SCOPE, ids.doc_scope_viewpoint, viewer=CONTROLLER)
        assert found is not None and found.model_scope_id == ids.doc_scope
        assert views.get_model(conn, SCOPE, ids.open_model, viewer=USER) is not None


def test_a_viewpoint_of_another_project_reads_as_missing(world: World) -> None:
    ids = build(world)
    with open_uow(world.db, readonly=True) as uow:
        found = views.get_viewpoint(uow.conn(), OTHER_SCOPE, ids.visible("viewpoint")[0])
    assert found is None


def test_the_viewpoint_row_as_built(world: World) -> None:
    model = world.register()
    made = write_viewpoint(world, "uma", model, guid="vp-1", fragment="tlf:1;m=x")
    with open_uow(world.db, readonly=True) as uow:
        row = views.get_viewpoint(uow.conn(), SCOPE, str(made.stream_id))
    assert row is not None
    assert [f.name for f in dataclasses.fields(row)] == [
        "id",
        "model_id",
        "revision_id",
        "model_scope_id",
        "guid",
        "fragment",
        "viewpoint",
        "title",
        "storage",
        "recorded_by",
    ]
    assert (row.model_id, row.guid, row.fragment) == (model, "vp-1", "tlf:1;m=x")
    assert (row.title, row.storage, row.recorded_by) == ("North face", "external", "user:uma")
    assert row.viewpoint.startswith("{") and row.notice == EXTERNAL_NOTICE


# --- paging ---------------------------------------------------------------------------------


def hidden_first(world: World) -> tuple[list[str], list[str]]:
    """Three hidden stored models first, then three visible; each with a scope in the same order
    (the hidden scopes carry a restricted document of their own)."""
    hidden = [world.stored(doc=world.secret_doc, title=f"hidden {n}") for n in range(3)]
    shown = [world.stored(title=f"shown {n}") for n in range(3)]
    return hidden, shown


def test_the_filter_runs_before_the_limit_for_models(world: World) -> None:
    hidden, shown = hidden_first(world)
    with open_uow(world.db, readonly=True) as uow:
        first = views.list_models(uow.conn(), SCOPE, viewer=USER, limit=2)
    assert [m.id for m in first] == shown[:2]
    assert hidden


def test_the_filter_runs_before_the_limit_for_scopes(world: World) -> None:
    model = world.stored()
    for n in range(3):
        world.call(
            "dora",
            "AddScope",
            model_id=model,
            title=f"hidden {n}",
            storage="stored",
            document_id=world.secret_doc,
        )
    shown = [
        str(
            world.call(
                "dora",
                "AddScope",
                model_id=model,
                title=f"shown {n}",
                storage="stored",
                document_id=world.open_doc,
            ).stream_id
        )
        for n in range(3)
    ]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        first = views.list_scopes(conn, SCOPE, model, viewer=USER, limit=2)
        paged: list[str] = []
        after: str | None = None
        while page := views.list_scopes(conn, SCOPE, viewer=USER, limit=2, after=after):
            paged += [s.id for s in page]
            after = page[-1].id
    assert [s.id for s in first] == shown[:2]
    assert paged == shown


def test_after_visits_every_visible_model_once(world: World) -> None:
    hidden, shown = hidden_first(world)
    more = [world.register(title=f"ext {n}") for n in range(2)]
    visited: list[str] = []
    after: str | None = None
    with open_uow(world.db, readonly=True) as uow:
        while page := views.list_models(uow.conn(), SCOPE, viewer=USER, limit=2, after=after):
            assert len(page) <= 2
            visited += [m.id for m in page]
            after = page[-1].id
    assert visited == [*shown, *more]
    assert not set(visited) & set(hidden)


def test_a_reader_who_may_read_all_pages_through_all(world: World) -> None:
    hidden, shown = hidden_first(world)
    with open_uow(world.db, readonly=True) as uow:
        page = views.list_models(uow.conn(), SCOPE, viewer=CONTROLLER, limit=4)
        rest = views.list_models(uow.conn(), SCOPE, viewer=CONTROLLER, limit=4, after=page[-1].id)
    assert [m.id for m in page + rest] == [*hidden, *shown]


def test_an_after_that_is_hidden_unknown_or_foreign_answers_an_empty_page(world: World) -> None:
    hidden, shown = hidden_first(world)
    foreign = str(
        world.call(
            "dora",
            "RegisterModel",
            scope=OTHER_SCOPE,
            title="Elsewhere",
            storage="external",
            locator=LOCATOR,
        ).stream_id
    )
    scope = str(
        world.call(
            "dora",
            "AddScope",
            model_id=shown[0],
            title="part",
            storage="stored",
            document_id=world.open_doc,
        ).stream_id
    )
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        for after in (hidden[0], NEVER, foreign):
            assert views.list_models(conn, SCOPE, viewer=USER, after=after) == []
            assert views.list_scopes(conn, SCOPE, viewer=USER, after=after) == []
        assert views.list_models(conn, SCOPE, viewer=USER, after=shown[0])
        assert views.list_scopes(conn, SCOPE, viewer=USER, after=NEVER) == []
        assert [s.id for s in views.list_scopes(conn, SCOPE, viewer=USER)] == [scope]


def test_the_page_size_is_capped_at_the_limit(world: World) -> None:
    _, shown = hidden_first(world)
    assert views.LIMIT == 200
    with open_uow(world.db, readonly=True) as uow:
        assert len(views.list_models(uow.conn(), SCOPE, viewer=USER, limit=10_000)) == len(shown)
        assert views.list_models(uow.conn(), SCOPE, viewer=USER, limit=0) == []


def test_list_models_filters_on_lifecycle_and_storage(world: World) -> None:
    stored = world.stored(title="S")
    external = world.register(title="E")
    world.call("rob", "RetireModel", model_id=external, reason="superseded")
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        ids = lambda **kw: [m.id for m in views.list_models(conn, SCOPE, viewer=USER, **kw)]  # noqa: E731
        assert ids(status="active") == [stored]
        assert ids(status="retired") == [external]
        assert ids(storage="stored") == [stored]
        assert ids(storage="external") == [external]
        assert ids(status="retired", storage="stored") == []
        assert ids() == [stored, external]


# --- the notice, no totals, no network, the locator ------------------------------------------


def test_the_notice_is_on_every_row_of_an_external_model_and_on_none_of_a_stored_one(
    world: World,
) -> None:
    ids = build(world)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        for model, external in ((ids.open_ext, True), (ids.open_model, False)):
            expect = EXTERNAL_NOTICE if external else None
            assert views.get_model(conn, SCOPE, model, viewer=USER).notice == expect  # type: ignore[union-attr]
            assert [
                m.notice for m in views.list_models(conn, SCOPE, viewer=USER) if m.id == model
            ] == [expect]
            scope = views.get_scope(conn, SCOPE, ids.scopes[model], viewer=USER)
            assert scope is not None and scope.notice == expect
            assert [s.notice for s in views.list_scopes(conn, SCOPE, model, viewer=USER)][:1] == [
                expect
            ]
            vp = views.get_viewpoint(conn, SCOPE, ids.viewpoints[model], viewer=USER)
            assert vp is not None and vp.notice == expect
        revisions = views.revisions_of(conn, SCOPE, ids.open_ext, viewer=USER)
        assert revisions and all(r.notice == EXTERNAL_NOTICE for r in revisions)
    assert notice.notice_for("stored") is None


def test_the_notice_is_a_property_so_the_repr_stays_comparable() -> None:
    for row in (views.ModelRow, views.ScopeRow, views.RevisionRow, views.ViewpointRow):
        assert "notice" not in {f.name for f in dataclasses.fields(row)}
        assert isinstance(row.__dict__["notice"], property)


def test_no_row_or_list_type_has_a_total_or_a_count() -> None:
    for row in (views.ModelRow, views.ScopeRow, views.RevisionRow, views.ViewpointRow):
        names = {f.name for f in dataclasses.fields(row)} | set(dir(row))
        assert not {n for n in names if n in {"total", "count", "total_count", "n"}}, row


def test_a_list_is_a_plain_list_with_no_total(world: World) -> None:
    build(world)
    with open_uow(world.db, readonly=True) as uow:
        for page in (views.list_models(uow.conn(), SCOPE), views.list_scopes(uow.conn(), SCOPE)):
            assert type(page) is list
            assert not hasattr(page, "total") and not hasattr(page, "count_total")


def test_the_views_import_no_network_module() -> None:
    source = Path(views.__file__).read_text()
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    network = {"socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp"}
    assert not imported & network, imported & network


def test_a_stored_model_carries_no_locator_and_an_external_one_its_current_address(
    world: World,
) -> None:
    ids = build(world)
    world.call("dora", "AddModelRevision", model_id=ids.open_ext, locator=ELSEWHERE)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        stored = views.get_model(conn, SCOPE, ids.open_model, viewer=USER)
        external = views.get_model(conn, SCOPE, ids.open_ext, viewer=USER)
        scopes = {s.id: s for s in views.list_scopes(conn, SCOPE, viewer=USER)}
    assert stored is not None and stored.locator is None
    assert external is not None and external.locator == ELSEWHERE
    assert scopes[ids.scopes[ids.open_model]].locator is None
    assert scopes[ids.scopes[ids.open_ext]].locator == LOCATOR


@pytest.mark.parametrize("reader", list(READERS))
def test_an_external_locator_goes_to_a_reader_who_can_read_the_model(
    world: World, reader: str
) -> None:
    ids = build(world)
    sees = reader in MAY_READ_RESTRICTED
    with open_uow(world.db, readonly=True) as uow:
        conn, viewer = uow.conn(), viewer_of(reader)
        model = views.get_model(conn, SCOPE, ids.hidden_ext, viewer=viewer)
        scope = views.get_scope(conn, SCOPE, ids.scopes[ids.hidden_ext], viewer=viewer)
        revisions = views.revisions_of(conn, SCOPE, ids.hidden_ext, viewer=viewer)
        seen = repr(views.list_models(conn, SCOPE, viewer=viewer)) + repr(
            views.list_scopes(conn, SCOPE, viewer=viewer)
        )
    assert (model is not None and model.locator == LOCATOR) is sees
    assert (scope is not None and scope.locator == LOCATOR) is sees
    assert (len(revisions) == 1 and revisions[0].locator == LOCATOR) is sees
    assert (seen.count(LOCATOR) > 0) is True  # the open external model's address is readable
    if not sees:
        assert model is None and scope is None and revisions == []
