"""Prefill of a create form from a fragment (ADR-0033 decision 3; P2-MOD3 S3).

Five readers over an external model with scopes that stand for an IWP, a restricted IWP, a CWA, a
punch item and a record of another project, a scope on a restricted document, a stored model on a
restricted document and a retired model and scope. Each reader gets what that reader reads and
nothing more; a hidden source is empty with no marker, equal to a source that never existed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy import text as sql
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.services import queries
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models import prefill as pf
from tl_mod_models.prefill import EMPTY, Prefill, prefill_for_fragment
from tl_testkit.models.world import LOCATOR, OTHER_SCOPE, SCOPE, World

USER = cf.Viewer(actor="user:uma", level=0, account="user:uma")
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")
AGENT = cf.Viewer(actor="agent:bot", level=0, account="")
ADMIN = cf.Viewer(actor="user:ada", level=1, account="user:ada")
with cf.system_view():
    SYSTEM = cf.current_viewer()
READERS = {"user": USER, "controller": CONTROLLER, "agent": AGENT, "admin": ADMIN, "system": SYSTEM}
MAY_READ_RESTRICTED = {"controller", "admin", "system"}
NEVER = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"


@dataclass
class Ids:
    model: str  # external, public, "Plant Hall"
    secret_model: str  # stored on a restricted document, "Secret hall"
    scope_iwp: str  # "Level 2", stands for a readable IWP
    iwp: str
    scope_secret_iwp: str  # "Level 3", stands for a restricted IWP
    secret_iwp: str
    scope_secret: str  # "Vault", itself on a restricted document, stands for the readable IWP
    scope_cwa: str
    cwa: str
    scope_punch: str
    scope_other: str  # stands for an IWP of another project
    scope_bare: str  # no link
    scope_retired: str
    retired_model: str


def retype(world: World, record: str, kind: str, key: str | None = None) -> None:
    """Stand-in for the awp module's own commands: the record is of type ``kind``."""
    with open_uow(world.db) as uow:
        uow.conn().execute(
            sql("UPDATE cur_core_record SET type = :t WHERE id = :i"), {"t": kind, "i": record}
        )
        if key is not None:
            uow.conn().execute(
                sql("UPDATE cur_core_record SET key = :k WHERE id = :i"), {"k": key, "i": record}
            )


def add_scope(world: World, model: str, title: str, **more: Any) -> str:
    fields: dict[str, Any] = {"storage": "external", "locator": LOCATOR, **more}
    return str(world.call("dora", "AddScope", model_id=model, title=title, **fields).stream_id)


@pytest.fixture
def ids(world: World, tmp_path: Path) -> Ids:
    dw = DocumentsWorld(world.db, tmp_path / "objects")
    with cf.system_view():
        dw.create_revision("DOC-0002")
        dw.attach("DOC-0002", "A")
        dw.issue("DOC-0002", "A")
    model = world.register(title="Plant Hall")
    secret_model = world.stored(doc=world.secret_doc, title="Secret hall")
    iwp = world.document("DOC-IWP1")
    retype(world, iwp, "awp.IWP", "IWP-001")
    secret_iwp = world.document("DOC-IWP2", restricted=True)  # see ``restricted_link``
    cwa = world.document("DOC-CWA1")
    retype(world, cwa, "awp.CWA", "CWA-01")
    punch = world.document("DOC-PUNCH")
    retype(world, punch, "quality.PunchItem", "PUNCH-1")
    other = world.document("DOC-OTHER")
    retype(world, other, "awp.IWP", "IWP-999")
    scope_iwp = add_scope(world, model, "Level 2", link_id=iwp)
    scope_secret_iwp = add_scope(world, model, "Level 3", link_id=secret_iwp)
    scope_secret = add_scope(
        world, model, "Vault", storage="stored", document_id=world.secret_doc,
        locator=None, link_id=iwp,
    )  # fmt: skip
    scope_cwa = add_scope(world, model, "Area", link_id=cwa)
    scope_punch = add_scope(world, model, "Snag", link_id=punch)
    scope_other = add_scope(world, model, "Yard", link_id=other)
    with open_uow(world.db) as uow:  # the record moves to another project after the link
        uow.conn().execute(
            sql("UPDATE cur_core_record SET scope = :s WHERE id = :i"),
            {"s": OTHER_SCOPE, "i": other},
        )
    scope_bare = add_scope(world, model, "Bare")
    scope_retired = add_scope(world, model, "Gone", link_id=iwp)
    world.call("ada", "RetireScope", scope_id=scope_retired, reason="old")
    retired_model = world.register(title="Retired hall")
    world.call("ada", "RetireModel", model_id=retired_model, reason="old")
    return Ids(
        model=model, secret_model=secret_model, scope_iwp=scope_iwp, iwp=iwp,
        scope_secret_iwp=scope_secret_iwp, secret_iwp=secret_iwp, scope_secret=scope_secret,
        scope_cwa=scope_cwa, cwa=cwa, scope_punch=scope_punch, scope_other=scope_other,
        scope_bare=scope_bare, scope_retired=scope_retired, retired_model=retired_model,
    )  # fmt: skip


@pytest.fixture
def restricted_link(monkeypatch: pytest.MonkeyPatch) -> None:
    """No awp record type has a class source yet, so no IWP is ever hidden: the restricted record
    is a document and its type is let through the type check for the test that needs a hidden
    source (the type check has its own tests)."""
    monkeypatch.setattr(pf, "LINK_TYPES", pf.LINK_TYPES | {"documents.Document"})


def frag(model: str, scope: str | None = None, *, kind: str = "m", query: str = "") -> str:
    more = query or ("" if scope is None else f"?s={scope}")
    return f"tlf:1/{kind}/{model}@~{more}"


def prefill(world: World, text: str, viewer: cf.Viewer = USER, project: str = SCOPE) -> Prefill:
    with open_uow(world.db, readonly=True) as uow:
        return prefill_for_fragment(uow, viewer, project, text)


# --- the open case -----------------------------------------------------------------------------


def test_a_public_model_with_a_scope_on_a_readable_iwp_fills_everything(
    world: World, ids: Ids
) -> None:
    got = prefill(world, frag(ids.model, ids.scope_iwp))
    assert got == Prefill("Plant Hall / Level 2", ids.iwp, "awp.IWP", "IWP-001")
    assert prefill(world, frag(ids.model)) == Prefill("Plant Hall", None, None, None)


def test_a_scope_without_a_link_gives_the_two_titles_and_no_link(world: World, ids: Ids) -> None:
    assert prefill(world, frag(ids.model, ids.scope_bare)) == Prefill(
        "Plant Hall / Bare", None, None, None
    )


# --- five readers ------------------------------------------------------------------------------


@pytest.mark.parametrize("reader", list(READERS))
def test_a_model_on_a_restricted_document_fills_only_for_those_who_read_it(
    world: World, ids: Ids, reader: str
) -> None:
    got = prefill(world, frag(ids.secret_model), READERS[reader])
    if reader in MAY_READ_RESTRICTED:
        assert got == Prefill("Secret hall", None, None, None)
    else:
        assert got is EMPTY


@pytest.mark.parametrize("reader", list(READERS))
def test_a_restricted_scope_gives_the_model_title_alone_to_those_who_cannot_read_it(
    world: World, ids: Ids, reader: str
) -> None:
    got = prefill(world, frag(ids.model, ids.scope_secret), READERS[reader])
    if reader in MAY_READ_RESTRICTED:
        assert got == Prefill("Plant Hall / Vault", ids.iwp, "awp.IWP", "IWP-001")
    else:
        assert got == Prefill("Plant Hall", None, None, None)
        assert "Vault" not in repr(got) and ids.iwp not in repr(got)


@pytest.mark.parametrize("reader", list(READERS))
def test_a_restricted_linked_iwp_is_a_link_only_for_those_who_read_it(
    world: World, ids: Ids, restricted_link: None, reader: str
) -> None:
    got = prefill(world, frag(ids.model, ids.scope_secret_iwp), READERS[reader])
    if reader in MAY_READ_RESTRICTED:
        assert got == Prefill(
            "Plant Hall / Level 3", ids.secret_iwp, "documents.Document", "DOC-IWP2"
        )
    else:
        assert got == Prefill("Plant Hall / Level 3", None, None, None)  # no marker
        assert ids.secret_iwp not in repr(got) and "DOC-IWP2" not in repr(got)


# --- twins: hidden equals missing --------------------------------------------------------------


@dataclass
class Reads:
    """The calls of the read function of a record and the statements run, in total and before the
    first call (the statements that find the place the link hangs from)."""

    calls: int = 0
    statements: int = 0
    before_first_call: int = 0


def cost(world: World, text: str, monkeypatch: pytest.MonkeyPatch) -> Reads:
    reads = Reads()
    real = queries.get_record_by_id

    def counting(uow: Any, record_id: str) -> Any:
        reads.calls += 1
        if reads.calls == 1:
            reads.before_first_call = reads.statements
        return real(uow, record_id)

    def bump(*_a: Any) -> None:
        reads.statements += 1

    monkeypatch.setattr(pf, "get_record_by_id", counting)
    with open_uow(world.db, readonly=True) as uow:
        event.listen(uow.conn(), "before_cursor_execute", bump)
        prefill_for_fragment(uow, USER, SCOPE, text)
    return reads


def test_a_hidden_model_is_the_value_of_a_missing_one(world: World, ids: Ids) -> None:
    for reader in (USER, AGENT):
        hidden = prefill(world, frag(ids.secret_model), reader)
        missing = prefill(world, frag(NEVER), reader)
        assert hidden == missing == EMPTY
        scoped = prefill(world, frag(ids.secret_model, ids.scope_iwp), reader)
        assert scoped == prefill(world, frag(NEVER, ids.scope_iwp), reader) == EMPTY


def test_a_hidden_scope_is_the_value_of_a_missing_one(world: World, ids: Ids) -> None:
    hidden = prefill(world, frag(ids.model, ids.scope_secret), USER)
    assert hidden == prefill(world, frag(ids.model, NEVER), USER)
    assert hidden == prefill(world, frag(ids.model, ids.scope_retired), USER)
    assert hidden == Prefill("Plant Hall", None, None, None)


def test_a_hidden_link_is_the_value_of_a_missing_one(
    world: World, ids: Ids, restricted_link: None
) -> None:
    with open_uow(world.db) as uow:  # a scope whose link names nothing
        uow.conn().execute(
            sql("UPDATE cur_models_scope SET link_id = :l WHERE id = :i"),
            {"l": NEVER, "i": ids.scope_bare},
        )
    hidden = prefill(world, frag(ids.model, ids.scope_secret_iwp), USER)
    missing = prefill(world, frag(ids.model, ids.scope_bare), USER)
    assert (hidden.link_record_id, hidden.link_type, hidden.link_label) == (None, None, None)
    assert hidden == Prefill("Plant Hall / Level 3", None, None, None)
    assert missing == Prefill("Plant Hall / Bare", None, None, None)
    with open_uow(world.db) as uow:  # the two scopes with the same title: the values are equal
        uow.conn().execute(
            sql("UPDATE cur_core_record SET title = :t WHERE id = :i"),
            {"t": "Level 3", "i": ids.scope_bare},
        )
    assert prefill(world, frag(ids.model, ids.scope_bare), USER) == hidden


def test_hidden_and_missing_cost_the_same_reads_up_to_the_filter(
    world: World, ids: Ids, restricted_link: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    hidden_model = cost(world, frag(ids.secret_model, ids.scope_iwp), monkeypatch)
    missing_model = cost(world, frag(NEVER, ids.scope_iwp), monkeypatch)
    assert hidden_model == missing_model and hidden_model.calls == 0
    hidden_scope = cost(world, frag(ids.model, ids.scope_secret), monkeypatch)
    missing_scope = cost(world, frag(ids.model, NEVER), monkeypatch)
    assert hidden_scope == missing_scope and hidden_scope.calls == 0
    with open_uow(world.db) as uow:  # a scope whose link names nothing
        uow.conn().execute(
            sql("UPDATE cur_models_scope SET link_id = :l WHERE id = :i"),
            {"l": NEVER, "i": ids.scope_bare},
        )
    hidden_link = cost(world, frag(ids.model, ids.scope_secret_iwp), monkeypatch)
    missing_link = cost(world, frag(ids.model, ids.scope_bare), monkeypatch)
    # one call of the read in both, the same statements before it, and the filter's own on a row
    # that is there: the statement count of each is printed in the report
    assert hidden_link.calls == missing_link.calls == 1
    assert hidden_link.before_first_call == missing_link.before_first_call
    assert 0 <= hidden_link.statements - missing_link.statements <= 1  # core's filter on a row


# --- bounds ------------------------------------------------------------------------------------


def set_title(world: World, table: str, record: str, title: str) -> None:
    """Stand-in: the commands cap a title at 120 characters; the read must hold anyway."""
    with open_uow(world.db) as uow:
        uow.conn().execute(
            sql(f"UPDATE {table} SET title = :t WHERE id = :i"), {"t": title, "i": record}
        )


def test_a_long_title_is_cut_at_200_characters_without_an_ellipsis(world: World, ids: Ids) -> None:
    set_title(world, "cur_core_record", ids.model, "A" * 300)
    got = prefill(world, frag(ids.model))
    assert got.location_text == "A" * 200
    both = prefill(world, frag(ids.model, ids.scope_iwp))
    assert both.location_text == ("A" * 300 + " / Level 2")[:200] == "A" * 200


def test_a_title_is_one_clean_line(world: World, ids: Ids) -> None:
    set_title(world, "cur_core_record", ids.model, "Plant\n  Hall\u202e\u2066\x07\u2028 East\t")
    got = prefill(world, frag(ids.model, ids.scope_iwp))
    assert got.location_text == "Plant Hall East / Level 2"
    assert all(c.isprintable() for c in got.location_text)


def test_a_link_to_another_project_or_to_a_punch_item_is_none(world: World, ids: Ids) -> None:
    for scope in (ids.scope_other, ids.scope_punch):
        got = prefill(world, frag(ids.model, scope), CONTROLLER)
        assert got.link_record_id is None and got.link_type is None and got.link_label is None
        assert got.location_text.startswith("Plant Hall / ")


def test_a_cwa_link_comes_back_with_its_type(world: World, ids: Ids) -> None:
    assert prefill(world, frag(ids.model, ids.scope_cwa)) == Prefill(
        "Plant Hall / Area", ids.cwa, "awp.CWA", "CWA-01"
    )


def test_a_voided_link_is_none(world: World, ids: Ids) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(
            sql("UPDATE cur_core_record SET voided = :y WHERE id = :i"),
            {"y": True, "i": ids.iwp},
        )
    assert prefill(world, frag(ids.model, ids.scope_iwp)).link_record_id is None


def test_a_project_that_is_not_the_models_gets_nothing(world: World, ids: Ids) -> None:
    assert prefill(world, frag(ids.model, ids.scope_iwp), USER, OTHER_SCOPE) is EMPTY


def test_a_drawing_gives_its_title_and_no_link(world: World, ids: Ids) -> None:
    got = prefill(world, frag(ids.model, kind="d", query="?p=2"))
    assert got == Prefill("Plant Hall", None, None, None)
    assert prefill(world, frag(ids.secret_model, kind="d", query="?p=2"), CONTROLLER) is EMPTY


@pytest.mark.parametrize("text", ["", "nonsense", "tlf:2/m/x@~", "tlf:1/m/@~", "tlf:1/z/a@~"])
def test_an_unparseable_fragment_is_empty(world: World, ids: Ids, text: str) -> None:
    assert prefill(world, text) is EMPTY
    assert prefill(world, text * 3000) is EMPTY


# --- retired -----------------------------------------------------------------------------------


def test_a_retired_model_is_empty_and_a_retired_scope_drops_out_alone(
    world: World, ids: Ids
) -> None:
    assert prefill(world, frag(ids.retired_model), CONTROLLER) is EMPTY
    assert prefill(world, frag(ids.model, ids.scope_retired), CONTROLLER) == Prefill(
        "Plant Hall", None, None, None
    )


# --- no locator --------------------------------------------------------------------------------


def test_nothing_here_builds_a_locator(
    world: World, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("a locator was built")

    monkeypatch.setattr("tl_core.locators.registry.build_locator", boom)
    monkeypatch.setattr("tl_mod_models.locations.build_locator", boom)
    assert not hasattr(pf, "build_locator")
    assert prefill(world, frag(ids.model, ids.scope_iwp)).link_record_id == ids.iwp
    assert prefill(world, frag(ids.secret_model)) is EMPTY
