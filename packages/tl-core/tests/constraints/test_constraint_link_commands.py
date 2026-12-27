"""P2-REQ1-C3: the links that start at a constraint belong to it (ADR-0010, ADR-0024).

A rule link (the constraint's ``blocks`` link) changes only through the constraint commands, and
every link command that starts at a constraint needs ``core.constraint.edit``. Both databases.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import as_target, open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.services.errors import (
    LinkNotFoundError,
    RecordNotFoundError,
    UnsupportedRecordTypeError,
)
from tl_core.services.links import (
    AddLink,
    FlagLink,
    RepinLink,
    RetractLink,
    SuggestLink,
    handle_add_link,
    handle_flag_link,
    handle_repin_link,
    handle_retract_link,
    handle_suggest_link,
)
from tl_testkit.accept import c2_checks as c2
from tl_testkit.awp.awp_world import SCOPE, hidden_record


@pytest.fixture
def w(db: str | Path) -> c2.C2:
    world = c2.C2(as_target(str(db)))
    world.people()
    world.editions()
    for name in ("user", "waiver", "viewer"):
        world.person(name, ("user",))
    for name, role in (("waiver", "superuser"), ("viewer", "viewer")):
        account = world.scalar("SELECT account_id FROM cur_account WHERE username = :n", n=name)
        grant = GrantModuleRole(
            actor="user:ada",
            source="test",
            account_id=account,
            project=SCOPE,
            module="*",
            role=role,
            reason="test",
        )
        with open_uow(world.db) as uow:
            grant_module_role(uow, grant)
    return world


def run(w: c2.C2, actor: str, model: type[Any], handler: Any, **fields: Any) -> Any:
    cmd = model(actor=actor, source="test", scope=SCOPE, **fields)
    with open_uow(w.db) as uow, cf.use_viewer(cf.viewer_for_actor(uow.conn(), actor)):
        return handler(uow, cmd)


def held(w: c2.C2) -> tuple[str, str, str]:
    """An IWP, a check hold on it and the hold's ``blocks`` link."""
    iwp = c2.iwp_in_check(w)
    cid = str(
        w.modraise(
            iwp, "check", severity="blocking", check_name="c2", facts_hash=c2.H1
        ).constraint_id
    )
    rows = w.rows("SELECT link_id FROM cur_links WHERE from_id = :i", i=cid)
    return iwp, cid, str(rows[0]["link_id"])


def link_row(w: c2.C2, link: str) -> dict[str, Any]:
    return w.rows("SELECT * FROM cur_links WHERE link_id = :i", i=link)[0]


LINK_ACTS: list[tuple[type[Any], Any, dict[str, Any]]] = [
    (RetractLink, handle_retract_link, {"reason": "x"}),
    (FlagLink, handle_flag_link, {"reason": "x", "status": "broken"}),
    (RepinLink, handle_repin_link, {"pin": "A"}),
]


@pytest.mark.parametrize(("model", "handler", "fields"), LINK_ACTS)
@pytest.mark.parametrize("who", ["user", "waiver", "ada"])
def test_a_person_does_not_change_the_rule_link_of_a_constraint(
    w: c2.C2, who: str, model: type[Any], handler: Any, fields: dict[str, Any]
) -> None:
    _, _, link = held(w)
    before = link_row(w, link)
    with pytest.raises(UnsupportedRecordTypeError):
        run(w, f"user:{who}", model, handler, link_id=link, **fields)
    assert link_row(w, link) == before


@pytest.mark.parametrize(
    ("model", "handler"), [(AddLink, handle_add_link), (SuggestLink, handle_suggest_link)]
)
@pytest.mark.parametrize("actor", ["user:viewer", "agent:bot"])
def test_adding_a_link_from_a_constraint_needs_the_edit_word(
    w: c2.C2, actor: str, model: type[Any], handler: Any
) -> None:
    _, cid, _ = held(w)
    other = c2.iwp_in_check(w)
    before = w.scalar("SELECT COUNT(*) FROM cur_links")
    with pytest.raises(ForbiddenError):
        run(w, actor, model, handler, from_id=cid, to_id=other, relation="blocks")
    assert w.scalar("SELECT COUNT(*) FROM cur_links") == before


def test_a_user_adds_and_removes_a_manual_link_but_a_viewer_does_not_remove_it(
    w: c2.C2,
) -> None:
    _, cid, _ = held(w)
    other = c2.iwp_in_check(w)
    made = run(
        w, "user:user", AddLink, handle_add_link, from_id=cid, to_id=other, relation="blocks"
    )
    link = str(made.stream_id)
    for actor in ("user:viewer", "agent:bot"):
        with pytest.raises(ForbiddenError):
            run(w, actor, RetractLink, handle_retract_link, link_id=link, reason="x")
    run(w, "user:user", RetractLink, handle_retract_link, link_id=link, reason="x")
    assert link_row(w, link)["status"] == "retracted"


def test_a_hidden_constraint_answers_as_one_that_does_not_exist(w: c2.C2) -> None:
    secret = hidden_record(w)
    with cf.system_view():
        cid = str(w.modraise(secret, "rule").constraint_id)
    link = str(w.rows("SELECT link_id FROM cur_links WHERE from_id = :i", i=cid)[0]["link_id"])
    iwp = c2.iwp_in_check(w)
    with pytest.raises(RecordNotFoundError):
        run(w, "user:viewer", AddLink, handle_add_link, from_id=cid, to_id=iwp, relation="blocks")
    with pytest.raises(LinkNotFoundError):
        run(w, "user:viewer", RetractLink, handle_retract_link, link_id=link, reason="x")


def test_a_person_does_not_repin_the_rule_link_of_a_module(w: c2.C2) -> None:
    w.areas_and_path(("A1",))
    w.new_cwp("PIP", "CWP", "A1")
    rows = w.rows("SELECT link_id FROM cur_links WHERE source = 'rule' AND relation = 'belongs_to'")
    with pytest.raises(UnsupportedRecordTypeError):
        run(w, "user:uma", RepinLink, handle_repin_link, link_id=str(rows[0]["link_id"]), pin="A")
