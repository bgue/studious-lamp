"""Hidden equals missing for every record type, as five readers (ADR-0016).

The restricted document hides a stored model and, by join, its scope and viewpoint. An external
model has no document: its own class column hides it (S5 sets that class by a rule; here the
column is forced, the stand-in of that rule). A reader that may not read a record sees exactly
what a ledger without it shows: the same answers, texts and counts.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.services.errors import RecordNotFoundError
from tl_mod_models import views
from tl_testkit.models.world import ELSEWHERE, LOCATOR, SCOPE, World, write_viewpoint

USER = cf.Viewer(actor="user:uma", level=0, account="user:uma")
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")
AGENT = cf.Viewer(actor="agent:bot", level=0, account="")
ADMIN = cf.Viewer(actor="user:ada", level=1, account="user:ada")
READERS = {"user": USER, "controller": CONTROLLER, "agent": AGENT, "admin": ADMIN, "system": None}
MAY_READ_RESTRICTED = {"controller", "admin", "system"}


@dataclass
class Ids:
    open_model: str
    open_ext: str
    hidden_model: str  # stored, on the restricted document
    hidden_ext: str  # external, class forced to restricted
    revisions: dict[str, str]  # model id -> its first revision
    scopes: dict[str, str]
    viewpoints: dict[str, str]

    @property
    def hidden(self) -> dict[str, list[str]]:
        h = (self.hidden_model, self.hidden_ext)
        return {
            "Model": list(h),
            "ModelRevision": [self.revisions[self.hidden_ext]],
            "Scope": [self.scopes[m] for m in h],
            "Viewpoint": [self.viewpoints[m] for m in h],
        }

    @property
    def visible(self) -> dict[str, list[str]]:
        v = (self.open_model, self.open_ext)
        return {
            "Model": list(v),
            "ModelRevision": [self.revisions[self.open_ext]],
            "Scope": [self.scopes[m] for m in v],
            "Viewpoint": [self.viewpoints[m] for m in v],
        }


def build(world: World, with_hidden: bool = True) -> Ids:
    """Two open models and (when asked) two hidden ones, each with a scope and a viewpoint."""
    ids = Ids("", "", "", "", {}, {}, {})
    kinds = [("open_model", "stored"), ("open_ext", "external")]
    if with_hidden:
        kinds += [("hidden_model", "stored"), ("hidden_ext", "external")]
    for name, storage in kinds:
        if storage == "stored":
            doc = world.secret_doc if name.startswith("hidden") else world.open_doc
            model = world.stored(doc=doc, title=name)
        else:
            model = world.register(title=name)
            ids.revisions[model] = world.revision_of(model)
        setattr(ids, name, model)
        place = (
            {"storage": "stored", "document_id": world.open_doc}
            if storage == "stored"
            else {"storage": "external", "locator": LOCATOR}
        )
        ids.scopes[model] = str(
            world.call("dora", "AddScope", model_id=model, title=f"{name} scope", **place).stream_id
        )
        ids.viewpoints[model] = str(write_viewpoint(world, "dora", model).stream_id)
    if with_hidden:  # the stand-in of the class rule of the next piece
        with open_uow(world.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_models_model SET confidentiality = 'restricted' WHERE id = :i"),
                {"i": ids.hidden_ext},
            )
    return ids


def viewer_of(name: str) -> cf.Viewer:
    found = READERS[name]
    if found is not None:
        return found
    with cf.system_view():
        return cf.current_viewer()


def hidden_ids(world: World, name: str, ids: list[str]) -> set[str]:
    with open_uow(world.db, readonly=True) as uow:
        return cf.hidden_among(uow.conn(), ids, viewer_of(name))


@pytest.mark.parametrize("reader", list(READERS))
def test_every_record_type_is_hidden_from_a_reader_without_clearance(
    world: World, reader: str
) -> None:
    ids = build(world)
    for kind, hidden in ids.hidden.items():
        expected = set() if reader in MAY_READ_RESTRICTED else set(hidden)
        assert hidden_ids(world, reader, hidden) == expected, (kind, reader)
    for kind, visible in ids.visible.items():
        assert hidden_ids(world, reader, visible) == set(), (kind, reader)


@pytest.mark.parametrize("reader", list(READERS))
def test_the_read_function_answers_each_reader_what_the_filter_says(
    world: World, reader: str
) -> None:
    ids = build(world)
    viewer = viewer_of(reader)
    sees_all = reader in MAY_READ_RESTRICTED
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        models = {m.id for m in views.list_models(conn, SCOPE, viewer=viewer)}
        scopes = {s.id for s in views.list_scopes(conn, SCOPE, viewer=viewer)}
        revisions = {
            r.id for m in ids.revisions for r in views.revisions_of(conn, SCOPE, m, viewer=viewer)
        }
    assert {*ids.visible["Model"]} <= models
    assert (set(ids.hidden["Model"]) <= models) is sees_all
    assert (set(ids.hidden["Scope"]) <= scopes) is sees_all
    assert (set(ids.hidden["ModelRevision"]) <= revisions) is sees_all
    assert {*ids.visible["Scope"]} <= scopes and {*ids.visible["ModelRevision"]} <= revisions


def test_the_default_viewer_is_the_lowest_clearance(world: World) -> None:
    ids = build(world)
    with open_uow(world.db, readonly=True) as uow:
        shown = {m.id for m in views.list_models(uow.conn(), SCOPE)}
    assert shown == set(ids.visible["Model"])


@pytest.mark.parametrize("reader", ["user", "agent"])
def test_a_ledger_with_the_hidden_records_reads_as_one_without_them(
    world: World, reader: str, new_db: Callable[[], DbTarget]
) -> None:
    """The twin: same titles, storage, counts of revisions and scopes, same totals."""
    build(world)
    target = new_db()
    create_schema(target)
    twin = World(target)
    build(twin, with_hidden=False)

    def shown(w: World) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
        with open_uow(w.db, readonly=True) as uow:
            conn = uow.conn()
            models = views.list_models(conn, SCOPE, viewer=READERS[reader])  # type: ignore[arg-type]
            scopes = views.list_scopes(conn, SCOPE, viewer=READERS[reader])  # type: ignore[arg-type]
        return (
            [(m.title, m.storage, m.lifecycle, m.revisions, m.scopes) for m in models],
            [(s.title, s.storage, s.lifecycle, s.locator is None) for s in scopes],
        )

    assert shown(world) == shown(twin)
    assert len(shown(world)[0]) == 2 == len(shown(world)[1])


@pytest.mark.parametrize("reader", ["user", "agent"])
def test_a_hidden_id_answers_as_an_id_that_never_existed(world: World, reader: str) -> None:
    ids = build(world)
    never = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
    viewer = READERS[reader]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        for hidden in ids.hidden["Model"]:
            assert views.get_model(conn, SCOPE, hidden, viewer=viewer) is None
            assert views.get_model(conn, SCOPE, never, viewer=viewer) is None
            assert views.revisions_of(conn, SCOPE, hidden, viewer=viewer) == []
        for hidden in ids.hidden["Scope"]:
            assert views.get_scope(conn, SCOPE, hidden, viewer=viewer) is None
        assert views.get_scope(conn, SCOPE, never, viewer=viewer) is None


def refusal(world: World, who: str, name: str, **fields: Any) -> tuple[type, str]:
    with pytest.raises(RecordNotFoundError) as caught:
        world.call(who, name, **fields)
    return type(caught.value), str(caught.value)


def test_a_command_on_a_hidden_id_is_refused_as_on_one_that_never_existed(world: World) -> None:
    """``rob`` holds the controller word and has no clearance: only the class stops him."""
    ids = build(world)
    never = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
    place = {"title": "S", "storage": "external", "locator": LOCATOR}
    for hidden in ids.hidden["Model"]:
        for name, more in (
            ("RetireModel", {"reason": "r"}),
            ("AddModelRevision", {"locator": ELSEWHERE}),
            ("AddScope", place),
        ):
            assert refusal(world, "rob", name, model_id=hidden, **more) == refusal(
                world, "rob", name, model_id=never, **more
            )
    for hidden in ids.hidden["Scope"]:
        assert refusal(world, "rob", "RetireScope", scope_id=hidden, reason="r") == refusal(
            world, "rob", "RetireScope", scope_id=never, reason="r"
        )
    with open_uow(world.db, readonly=True) as uow:  # nothing changed
        rows = uow.conn().execute(text("SELECT lifecycle FROM cur_models_model")).scalars().all()
    assert set(rows) == {"active"}


def test_the_controller_acts_on_what_the_controller_reads(world: World) -> None:
    ids = build(world)
    world.call("dora", "AddModelRevision", model_id=ids.hidden_ext, locator=ELSEWHERE)
    assert (
        world.scalar(
            "SELECT COUNT(*) FROM cur_models_model_revision WHERE model_id = :m", m=ids.hidden_ext
        )
        == 2
    )


def test_a_hidden_model_hides_its_counts_from_the_list_totals(world: World) -> None:
    ids = build(world)
    with open_uow(world.db, readonly=True) as uow:
        user = views.list_models(uow.conn(), SCOPE, viewer=USER)
    assert [m.id for m in user] == [ids.open_model, ids.open_ext]
    assert all(m.revisions <= 1 and m.scopes == 1 for m in user)


# --- a scope with a document of its own (review F1): the stricter of model and document wins ------


def build_scope_documents(
    world: World, with_hidden: bool = True
) -> tuple[dict[str, str], set[str]]:
    """Open models (stored and external) with scopes that have, or lack, a document of their own.

    Returns the scope ids by name and the names a reader without clearance must not see. A hidden
    scope document sits under an open model; a hidden model keeps its scope hidden whatever the
    scope's own document is."""
    open_model = world.stored(doc=world.open_doc, title="open stored")
    open_ext = world.register(title="open external")
    hidden_model = (
        world.stored(doc=world.secret_doc, title="hidden stored") if with_hidden else open_model
    )
    ext_place = {"storage": "external", "locator": LOCATOR}
    own = {"storage": "stored", "document_id": world.open_doc}
    secret = {"storage": "stored", "document_id": world.secret_doc}
    plan: list[tuple[str, str, dict[str, Any], bool]] = [
        ("open_own_open", open_model, own, False),
        ("open_no_doc", open_model, ext_place, False),
        ("ext_own_open", open_ext, own, False),
        ("ext_no_doc", open_ext, ext_place, False),
        ("open_own_hidden", open_model, secret, True),
        ("ext_own_hidden", open_ext, secret, True),
        ("hidden_model_open_doc", hidden_model, own, True),
        ("hidden_model_hidden_doc", hidden_model, secret, True),
    ]
    scopes: dict[str, str] = {}
    hidden: set[str] = set()
    for name, model, place, is_hidden in plan:
        if is_hidden and not with_hidden:
            continue
        scopes[name] = str(
            world.call("dora", "AddScope", model_id=model, title=name, **place).stream_id
        )
        if is_hidden:
            hidden.add(name)
    return scopes, hidden


@pytest.mark.parametrize("reader", list(READERS))
def test_a_scope_with_a_hidden_document_is_hidden_under_an_open_model(
    world: World, reader: str
) -> None:
    scopes, hidden = build_scope_documents(world)
    sees_all = reader in MAY_READ_RESTRICTED
    answer = hidden_ids(world, reader, list(scopes.values()))
    for name, scope_id in scopes.items():
        assert (scope_id in answer) is (name in hidden and not sees_all), (name, reader)
    viewer = viewer_of(reader)
    with open_uow(world.db, readonly=True) as uow:
        listed = {s.title for s in views.list_scopes(uow.conn(), SCOPE, viewer=viewer)}
        for name, scope_id in scopes.items():
            got = views.get_scope(uow.conn(), SCOPE, scope_id, viewer=viewer)
            assert (got is not None) is (sees_all or name not in hidden), (name, reader)
    assert listed == (set(scopes) if sees_all else set(scopes) - hidden)


@pytest.mark.parametrize("reader", list(READERS))
def test_a_scope_document_hidden_vs_never_existed_reads_the_same(
    world: World, reader: str, new_db: Callable[[], DbTarget]
) -> None:
    """The twin of the scope document: same models (counts of scopes included), same scopes."""
    scopes, hidden = build_scope_documents(world)
    target = new_db()
    create_schema(target)
    twin = World(target)
    twin_scopes, _ = build_scope_documents(twin, with_hidden=False)
    viewer = viewer_of(reader)

    def shown(w: World) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
        with open_uow(w.db, readonly=True) as uow:
            conn = uow.conn()
            models = views.list_models(conn, SCOPE, viewer=viewer)
            found = views.list_scopes(conn, SCOPE, viewer=viewer)
        return (
            sorted((m.title, m.storage, m.lifecycle, m.revisions, m.scopes) for m in models),
            sorted((s.title, s.storage, s.lifecycle, s.locator is None) for s in found),
        )

    if reader in MAY_READ_RESTRICTED:
        assert len(shown(world)[1]) == len(scopes)
        return
    assert shown(world) == shown(twin)
    assert len(shown(world)[1]) == len(twin_scopes)
    never = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
    with open_uow(world.db, readonly=True) as uow:
        for name in hidden:
            assert views.get_scope(uow.conn(), SCOPE, scopes[name], viewer=viewer) is None
        assert views.get_scope(uow.conn(), SCOPE, never, viewer=viewer) is None
    for name in sorted(hidden)[:1]:  # a command on it is refused as on an id that never existed
        assert refusal(world, "rob", "RetireScope", scope_id=scopes[name], reason="r") == refusal(
            world, "rob", "RetireScope", scope_id=never, reason="r"
        )


# --- a viewpoint pinned to a scope with a hidden document (second review F2) ---------------------


def build_viewpoints(world: World, with_hidden: bool = True) -> tuple[dict[str, str], set[str]]:
    """Viewpoints on an open model, pinned to nothing or to a scope; a cleared writer pins one to a
    scope whose own document is hidden. Returns viewpoint ids by title and the hidden titles."""
    open_model = world.stored(doc=world.open_doc, title="open stored")
    own = {"storage": "stored", "document_id": world.open_doc}
    plain = {"storage": "external", "locator": LOCATOR}
    secret = {"storage": "stored", "document_id": world.secret_doc}
    plan: list[tuple[str, dict[str, Any] | None, bool]] = [
        ("whole", None, False),
        ("scope_open_doc", own, False),
        ("scope_no_doc", plain, False),
        ("scope_hidden_doc", secret, True),
    ]
    made: dict[str, str] = {}
    hidden: set[str] = set()
    for title, place, is_hidden in plan:
        if is_hidden and not with_hidden:
            continue
        more: dict[str, Any] = {"title": title}
        if place is not None:
            more["model_scope_id"] = str(
                world.call(
                    "dora", "AddScope", model_id=open_model, title=f"{title} scope", **place
                ).stream_id
            )
        made[title] = str(write_viewpoint(world, "dora", open_model, **more).stream_id)
        if is_hidden:
            hidden.add(title)
    return made, hidden


def list_viewpoints(world: World, reader: str) -> list[str]:
    """What a plain read of the viewpoint table shows the reader: the filter every read applies."""
    viewer = viewer_of(reader)
    with open_uow(world.db, readonly=True) as uow:
        clause, params = cf.not_hidden("v.id", viewer)
        rows = uow.conn().execute(
            text(
                "SELECT r.title FROM cur_models_viewpoint v JOIN cur_core_record r ON r.id = v.id "
                f"WHERE {clause}"
            ),
            params,
        )
        return sorted(rows.scalars().all())


def test_the_scope_document_is_copied_from_the_scope_and_never_given(world: World) -> None:
    made, hidden = build_viewpoints(world)
    for title, viewpoint_id in made.items():
        row = world.rows("SELECT * FROM cur_models_viewpoint WHERE id = :i", i=viewpoint_id)[0]
        expected = {
            "scope_hidden_doc": world.secret_doc,
            "scope_open_doc": world.open_doc,
        }.get(title)
        assert row["scope_document_id"] == expected, title
    event = world.rows("SELECT payload FROM events WHERE event_type = 'Viewpoint.Recorded'")
    assert len(event) == len(made) and all("scope_document_id" in str(e["payload"]) for e in event)
    model = world.stored(doc=world.open_doc, title="m")
    with pytest.raises(ValidationError):  # the writer's input has no such field
        write_viewpoint(world, "dora", model, scope_document_id=world.secret_doc)


@pytest.mark.parametrize("reader", list(READERS))
def test_a_viewpoint_on_a_hidden_scope_document_is_hidden_under_an_open_model(
    world: World, reader: str
) -> None:
    made, hidden = build_viewpoints(world)
    sees_all = reader in MAY_READ_RESTRICTED
    answer = hidden_ids(world, reader, list(made.values()))
    for title, viewpoint_id in made.items():
        assert (viewpoint_id in answer) is (title in hidden and not sees_all), (title, reader)
    assert list_viewpoints(world, reader) == sorted(made if sees_all else set(made) - hidden)


@pytest.mark.parametrize("reader", list(READERS))
def test_a_viewpoint_hidden_vs_never_existed_reads_the_same(
    world: World, reader: str, new_db: Callable[[], DbTarget]
) -> None:
    """The twin: list, get and the refusal of a command that names the viewpoint's scope."""
    made, hidden = build_viewpoints(world)
    target = new_db()
    create_schema(target)
    twin = World(target)
    build_viewpoints(twin, with_hidden=False)
    if reader in MAY_READ_RESTRICTED:
        assert list_viewpoints(world, reader) == sorted(made)
        return
    assert list_viewpoints(world, reader) == list_viewpoints(twin, reader)  # list
    never = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
    gone = [made[title] for title in hidden]
    assert hidden_ids(world, reader, [*gone, never]) == set(gone)  # get: hidden, as unknown
    scope_id = world.scalar(  # the scope the hidden viewpoint names: it reads as never existed
        "SELECT model_scope_id FROM cur_models_viewpoint WHERE id = :i", i=gone[0]
    )
    model = world.scalar("SELECT model_id FROM cur_models_viewpoint WHERE id = :i", i=gone[0])
    for who in ("rob",):  # a writer with no clearance, pinning the scope the viewpoint names
        with pytest.raises(RecordNotFoundError) as seen:
            write_viewpoint(world, who, model, model_scope_id=scope_id)
        with pytest.raises(RecordNotFoundError) as missing:
            write_viewpoint(world, who, model, model_scope_id=never)
        assert (type(seen.value), str(seen.value)) == (type(missing.value), str(missing.value))
