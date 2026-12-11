"""The fragment resolver (ADR-0033 decisions 1, 2 and 4; P2-MOD2 S3).

Five readers over a world with a stored model on a public document, one on a restricted document,
an external model, a scope and a retired model. Every refusal is the same ``None``: a hidden record
answers as one that never existed (ADR-0016), and no refusal puts the input in an exception.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text as sql
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.locators import fragment as fr
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models import resolve as rs
from tl_mod_models.resolve import Resolved, resolve_fragment
from tl_testkit.models.world import ELSEWHERE, LOCATOR, OTHER_SCOPE, SCOPE, World

USER = cf.Viewer(actor="user:uma", level=0, account="user:uma")
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")
AGENT = cf.Viewer(actor="agent:bot", level=0, account="")
ADMIN = cf.Viewer(actor="user:ada", level=1, account="user:ada")
with cf.system_view():
    SYSTEM = cf.current_viewer()
READERS = {"user": USER, "controller": CONTROLLER, "agent": AGENT, "admin": ADMIN, "system": SYSTEM}
MAY_READ_RESTRICTED = {"controller", "admin", "system"}
NEVER = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
GID = "2O2Fr$t4X7Zf8NOew3FLOH"


@dataclass
class Ids:
    open_model: str
    secret_model: str
    external: str
    secret_external: str  # external, its own class forced to restricted
    other_external: str
    retired: str
    scope: str  # of open_model
    ext_scope: str  # of external
    retired_scope: str  # of open_model, retired
    open_revision: str
    secret_revision: str
    other_revision: str  # a revision of another document
    ext_first: str
    ext_second: str
    file_id: str


def file_of(dw: DocumentsWorld, number: str) -> tuple[str, str]:
    """The id of an issued revision A with one file attached, and the id of the file."""
    dw.create_revision(number)
    dw.attach(number, "A")
    dw.issue(number, "A")
    rev = dw.revision(number, "A")
    row = dw.rows("SELECT file_id FROM cur_files WHERE record_id = :r", r=rev.id)
    return rev.id, str(row[0]["file_id"])


@pytest.fixture
def ids(world: World, tmp_path: Path) -> Ids:
    dw = DocumentsWorld(world.db, tmp_path / "objects")
    world.document("DOC-0003")
    with cf.system_view():
        open_rev, file_id = file_of(dw, "DOC-0001")
        secret_rev, _ = file_of(dw, "DOC-0002")
        other_rev, _ = file_of(dw, "DOC-0003")
    open_model = world.stored(title="Open stored")
    secret_model = world.stored(doc=world.secret_doc, title="Secret stored")
    external = world.register(title="External")
    ext_first = world.revision_of(external)
    world.call("dora", "AddModelRevision", model_id=external, locator=ELSEWHERE)
    ext_second = str(
        world.scalar(
            "SELECT id FROM cur_models_model_revision WHERE model_id = :m AND seq = 2", m=external
        )
    )
    secret_external = world.register(title="Secret external")
    with open_uow(world.db) as uow:  # the stand-in of the class rule, as in test_confidentiality
        uow.conn().execute(
            sql("UPDATE cur_models_model SET confidentiality = 'restricted' WHERE id = :i"),
            {"i": secret_external},
        )
    retired = world.register(title="Retired")
    world.call("ada", "RetireModel", model_id=retired, reason="old")
    place = {"storage": "stored", "document_id": world.open_doc}
    scope = str(
        world.call("dora", "AddScope", model_id=open_model, title="Level 2", **place).stream_id
    )
    retired_scope = str(
        world.call("dora", "AddScope", model_id=open_model, title="Gone", **place).stream_id
    )
    world.call("ada", "RetireScope", scope_id=retired_scope, reason="old")
    ext_scope = str(
        world.call(
            "dora",
            "AddScope",
            model_id=external,
            title="Pump hall",
            storage="external",
            locator=LOCATOR,
        ).stream_id
    )
    other_external = world.register(title="Elsewhere", scope=OTHER_SCOPE)
    return Ids(
        open_model=open_model,
        secret_model=secret_model,
        external=external,
        secret_external=secret_external,
        other_external=other_external,
        retired=retired,
        scope=scope,
        ext_scope=ext_scope,
        retired_scope=retired_scope,
        open_revision=open_rev,
        secret_revision=secret_rev,
        other_revision=other_rev,
        ext_first=ext_first,
        ext_second=ext_second,
        file_id=file_id,
    )


def frag(model: str, rev: str = "~", *, kind: str = "m", query: str = "") -> str:
    return f"tlf:1/{kind}/{model}@{rev}{query}"


def resolve(world: World, text: str, viewer: cf.Viewer, project: str = SCOPE) -> Resolved | None:
    with open_uow(world.db, readonly=True) as uow:
        return resolve_fragment(uow, project, text, viewer=viewer)


def outcome(world: World, text: str, viewer: cf.Viewer = USER, project: str = SCOPE) -> str:
    """What a caller can tell about a refusal: the value, or the exception's type and text."""
    try:
        return repr(resolve(world, text, viewer, project))
    except Exception as exc:  # noqa: BLE001 - the point of the test
        return f"{type(exc).__name__}: {exc}"


# --- five readers ------------------------------------------------------------------------------


@pytest.mark.parametrize("reader", list(READERS))
def test_the_restricted_model_resolves_only_for_those_who_may_read_it(
    world: World, ids: Ids, reader: str
) -> None:
    got = resolve(world, frag(ids.secret_model), READERS[reader])
    if reader in MAY_READ_RESTRICTED:
        assert got is not None
        assert got.model.id == ids.secret_model and got.revision_id == ids.secret_revision
        assert len(got.stored_files) == 1
    else:
        assert got is None


@pytest.mark.parametrize("reader", list(READERS))
def test_the_restricted_external_model_resolves_only_for_those_who_may_read_it(
    world: World, ids: Ids, reader: str
) -> None:
    """No document hides an external model: its own class is the only guard."""
    got = resolve(world, frag(ids.secret_external), READERS[reader])
    assert (got is not None) == (reader in MAY_READ_RESTRICTED)
    if got is not None:
        assert got.locators == (LOCATOR,)


@pytest.mark.parametrize("reader", list(READERS))
def test_the_open_stored_model_resolves_for_everyone(world: World, ids: Ids, reader: str) -> None:
    got = resolve(world, frag(ids.open_model), READERS[reader])
    assert got is not None and got.kind == "model"
    assert got.model.id == ids.open_model
    assert got.revision_id == ids.open_revision  # "~" floats to the current revision
    assert [f.file_id for f in got.stored_files] == [ids.file_id]
    assert got.stored_files[0].size > 0 and got.locators == ()
    assert got.fragment == frag(ids.open_model) and got.scope is None
    assert got.label == "Open stored"


@pytest.mark.parametrize("reader", list(READERS))
def test_the_external_model_resolves_for_everyone(world: World, ids: Ids, reader: str) -> None:
    got = resolve(world, frag(ids.external), READERS[reader])
    assert got is not None
    assert got.locators == (ELSEWHERE,) and got.stored_files == ()
    assert got.revision_id == ids.ext_second  # the latest address


def test_a_pinned_revision_is_the_one_named(world: World, ids: Ids) -> None:
    first = resolve(world, frag(ids.external, ids.ext_first), USER)
    assert first is not None and first.locators == (LOCATOR,) and first.revision_id == ids.ext_first
    pinned = resolve(world, frag(ids.open_model, ids.open_revision), USER)
    assert pinned is not None and pinned.revision_id == ids.open_revision


def test_a_scope_adds_its_title_to_the_label(world: World, ids: Ids) -> None:
    got = resolve(world, frag(ids.open_model, query=f"?s={ids.scope}"), USER)
    assert got is not None and got.scope is not None and got.scope.id == ids.scope
    assert got.label == "Open stored, Level 2"
    ext = resolve(world, frag(ids.external, query=f"?s={ids.ext_scope}"), USER)
    assert ext is not None and ext.label == "External, Pump hall"


def test_element_ids_pass_through_as_text_and_map_to_nothing(world: World, ids: Ids) -> None:
    text = frag(ids.open_model, ids.open_revision, query=f"?s={ids.scope}&e={GID}&b=0,0,0,1,1,1")
    got = resolve(world, text, USER)
    assert got is not None and got.fragment == text
    assert GID not in repr({k: v for k, v in got.__dict__.items() if k != "fragment"})


def test_a_drawing_of_an_external_model_resolves_a_stored_one_does_not(
    world: World, ids: Ids
) -> None:
    drawing = resolve(world, frag(ids.external, kind="d", query="?p=2"), USER)
    assert drawing is not None and drawing.kind == "drawing" and drawing.locators == (ELSEWHERE,)
    assert resolve(world, frag(ids.open_model, kind="d", query="?p=2"), CONTROLLER) is None


def test_a_floating_stored_revision_needs_a_current_one(world: World, ids: Ids) -> None:
    empty = world.stored(doc=world.document("DOC-0009"), title="No revision")
    assert resolve(world, frag(empty), CONTROLLER) is None


# --- one refusal ---------------------------------------------------------------------------------


def refusals(world: World, ids: Ids) -> dict[str, tuple[str, cf.Viewer, str]]:
    """Every way to be refused, as (text, reader, project)."""
    return {
        "hidden model": (frag(ids.secret_model), USER, SCOPE),
        "hidden model, agent": (frag(ids.secret_model), AGENT, SCOPE),
        "hidden external model": (frag(ids.secret_external), USER, SCOPE),
        "never-existing model": (frag(NEVER), USER, SCOPE),
        "never-existing model, controller": (frag(NEVER), CONTROLLER, SCOPE),
        "malformed": ("tlf:1/m/not-an-id@~", USER, SCOPE),
        "not a fragment": ("hello", USER, SCOPE),
        "empty": ("", USER, SCOPE),
        "percent": (frag(ids.open_model) + "%41", USER, SCOPE),
        "other project": (frag(ids.other_external), USER, SCOPE),
        "other project, controller": (frag(ids.other_external), CONTROLLER, SCOPE),
        "retired model": (frag(ids.retired), CONTROLLER, SCOPE),
        "scope of another model": (frag(ids.external, query=f"?s={ids.scope}"), USER, SCOPE),
        "retired scope": (frag(ids.open_model, query=f"?s={ids.retired_scope}"), USER, SCOPE),
        "never-existing scope": (frag(ids.open_model, query=f"?s={NEVER}"), USER, SCOPE),
        "stored drawing": (frag(ids.open_model, kind="d", query="?p=1"), CONTROLLER, SCOPE),
        "unknown pinned revision": (frag(ids.open_model, NEVER), USER, SCOPE),
        "unknown pinned external revision": (frag(ids.external, NEVER), USER, SCOPE),
        "revision of another document": (frag(ids.open_model, ids.other_revision), USER, SCOPE),
        "revision of a hidden document": (frag(ids.open_model, ids.secret_revision), USER, SCOPE),
        "revision of another model": (frag(ids.external, ids.open_revision), USER, SCOPE),
    }


def test_every_refusal_is_the_same_none(world: World, ids: Ids) -> None:
    cases = refusals(world, ids)
    got = {name: outcome(world, text, who, project) for name, (text, who, project) in cases.items()}
    assert set(got.values()) == {"None"}, got


def test_a_hidden_model_answers_as_one_that_never_existed(world: World, ids: Ids) -> None:
    for reader in (USER, AGENT):
        hidden = outcome(world, frag(ids.secret_model), reader)
        missing = outcome(world, frag(NEVER), reader)
        assert hidden == missing == "None"
        pinned = outcome(world, frag(ids.secret_model, ids.secret_revision), reader)
        assert pinned == outcome(world, frag(NEVER, NEVER), reader)


def test_the_refusal_text_is_the_one_of_the_locator_module() -> None:
    assert (
        rs.REFUSAL_TEXT is fr.REFUSAL_TEXT and rs.REFUSAL_TEXT == "That location is not available."
    )


def test_no_refusal_puts_the_input_in_an_exception(world: World, ids: Ids) -> None:
    marker = "SECRET-MARKER"
    cases = [
        marker,
        f"tlf:1/m/{marker}@~",
        f"tlf:1/m/{NEVER}@~?e={marker}",
        frag(NEVER) + f"?s={marker}",
        marker + "é\x00",
    ]
    for text in cases:
        assert resolve(world, text, USER) is None  # no exception at all
    for _text, viewer, project in refusals(world, ids).values():
        assert marker not in outcome(world, _text, viewer, project)


def test_the_syntax_check_reads_the_string_alone(world: World, ids: Ids) -> None:
    with open_uow(world.db, readonly=True) as uow:
        assert resolve_fragment(uow, SCOPE, 42, viewer=USER) is None  # type: ignore[arg-type]
        assert resolve_fragment(uow, SCOPE, frag(ids.open_model) * 400, viewer=USER) is None


def test_the_label_is_plain_text_of_at_most_120_characters() -> None:
    assert rs.clean_label("a\x00b‮c\nd e") == "abcde"
    assert rs.clean_label("x" * 500) == "x" * 120
    assert rs.clean_label("  padded  ") == "padded"
    assert rs.clean_label("\x01\x02") == ""


def test_the_files_are_read_through_the_viewer_of_the_call(world: World, ids: Ids) -> None:
    """The same model for two readers who may both read it: the files are listed for each."""
    for who in (CONTROLLER, ADMIN, SYSTEM, USER):
        got: Any = resolve(world, frag(ids.open_model), who)
        assert got is not None and [f.file_id for f in got.stored_files] == [ids.file_id]
