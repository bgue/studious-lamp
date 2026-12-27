"""The depth check (P2-SITEFORMS S4; ADR-0080 decision 2; Sec-11, F14).

The hidden statement follows a subject two hops and lets the record reached govern, so a form about
a record whose own subject has a subject is refused: ``MSG_UNKNOWN`` when the viewer cannot read the
subject, else ``MSG_NOT_A_SUBJECT``. The subject links are read and not changed.
"""

from __future__ import annotations

from typing import Any, cast

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import subject_chain
from tl_core.forms.registry import load_form_sources
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_core.util import new_ulid
from tl_mod_correspondence.handlers.create import create_item
from tl_mod_correspondence.handlers.models import Recipient
from tl_mod_correspondence.testing import frozen_today
from tl_mod_forms import subject_depth
from tl_mod_forms.errors import MSG_NOT_A_SUBJECT, MSG_UNKNOWN, FormRuleError
from tl_mod_forms.subject_depth import GOVERNED_HOPS, chain_hops, subject_hops
from tl_testkit.forms.forms_world import SCOPE, World

#: What each subject link's column holds, for the three types the design names (section 7).
TARGETS = {
    "permits.GasTest": "permits.Permit",
    "assign.Assignment": "route.Traveler",
    "forms.IntakeItem": "forms.IntakeCode",
}


def letter(world: World) -> str:
    """A correspondence item left at the internal class."""
    cmd = Command(actor="user:dora", source="test", scope=SCOPE)
    with cf.system_view(), frozen_today("2026-10-19"), open_uow(world.db) as uow:
        made = create_item(
            uow,
            cmd,
            subject="Letter",
            direction="in",
            medium="letter",
            received_via="manual",
            to=[Recipient(name="Someone")],
            body="Body",
            received_on="2026-10-19",
            received=True,
        )
    return str(made.stream_id)


@pytest.fixture
def chain(world: World) -> dict[str, str]:
    """An intake item (three hops: item, code, context), a code (two) and a letter (one). The
    context is a letter, which can be restricted: a chain that ends at an IWP has nothing to hide
    and counts nothing."""
    template = world.intake_template()
    context = letter(world)
    code = world.stage_code(template, context_id=context)
    item = world.stage_item(code)
    return {"context": context, "code": code, "item": item, "template": world.template()}


def both(world: World, name: str, template: str, **more: Any) -> None:
    """Run SaveFormDraft or SubmitForm as ``uma`` about a subject."""
    getattr(world, name)("uma", template, **more)


@pytest.mark.parametrize("command", ["save", "submit"])
def test_a_subject_of_three_hops_is_refused_with_the_fixed_text(
    world: World, chain: dict[str, str], command: str
) -> None:
    with pytest.raises(FormRuleError) as caught:
        both(world, command, chain["template"], subject_id=chain["item"])
    assert str(caught.value) == MSG_NOT_A_SUBJECT == "that record cannot be a form's subject"
    assert world.count("cur_forms_submission") == 0


@pytest.mark.parametrize("command", ["save", "submit"])
def test_a_subject_of_two_hops_or_one_is_accepted(
    world: World, chain: dict[str, str], command: str
) -> None:
    both(world, command, chain["template"], subject_id=chain["code"])  # code, then its context
    both(world, command, chain["template"], subject_id=chain["context"])  # a record, no subject
    assert world.count("cur_forms_submission") == 2


@pytest.mark.parametrize("command", ["save", "submit"])
def test_an_unreadable_deep_subject_answers_as_an_unknown_record(
    world: World, command: str
) -> None:
    """The readable check comes first: a viewer who may not read the item is told nothing of its
    depth, the same words as for an id that does not exist."""
    template = world.template()
    tpl = world.intake_template()
    secret = world.hidden_record("restricted")
    item = world.stage_item(world.stage_code(tpl, context_id=secret))
    texts: list[str] = []
    for subject in (item, new_ulid()):
        with pytest.raises(RecordNotFoundError) as caught:
            both(world, command, template, subject_id=subject)
        texts.append(str(caught.value))
    assert texts == [MSG_UNKNOWN, MSG_UNKNOWN]
    # a reader of the context is told the fixed text instead
    with pytest.raises(FormRuleError) as refused:
        getattr(world, command)("dora", template, subject_id=item)
    assert str(refused.value) == MSG_NOT_A_SUBJECT


def test_the_walk_follows_the_data_and_stops_at_a_root(world: World, chain: dict[str, str]) -> None:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert chain_hops(conn, chain["context"]) == 0
        assert chain_hops(conn, chain["code"]) == 1
        assert chain_hops(conn, chain["item"]) == 2
        assert chain_hops(conn, new_ulid()) == 0
    # a code with no context is its own root, so an item of it is only two hops
    bare = world.stage_code(world.intake_template(), context_id=None)
    only = world.stage_item(bare)
    with open_uow(world.db, readonly=True) as uow:
        assert chain_hops(uow.conn(), only) == 0  # no record of it is of a classed type
    world.save("uma", chain["template"], subject_id=only)


def test_a_synthetic_chain_of_any_depth_and_a_cycle(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The walker on a table of its own: depth, a dangling subject, a null one and a loop."""
    with open_uow(world.db) as uow:
        uow.conn().execute(text("CREATE TABLE tmp_links (id TEXT PRIMARY KEY, sub TEXT)"))
    ids = [world.record("awp.IWP", f"N-{n}") for n in range(5)]
    rows = {ids[0]: ids[1], ids[1]: ids[2], ids[2]: ids[3], ids[3]: None, ids[4]: ids[4]}
    with open_uow(world.db) as uow:
        for rid, sub in rows.items():
            uow.conn().execute(
                text("INSERT INTO tmp_links (id, sub) VALUES (:i, :s)"), {"i": rid, "s": sub}
            )
    monkeypatch.setattr(subject_chain, "link_rows", lambda: [("awp.IWP", "tmp_links", "id", "sub")])
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        # no source classes an IWP: nothing to hide, unless the count limit cut the chain off
        assert [chain_hops(conn, i) for i in ids] == [0, 0, 0, 0, GOVERNED_HOPS + 2]
    # as records that can be restricted, the walker counts them
    monkeypatch.setattr(subject_chain, "_classed_types", lambda: frozenset({"awp.IWP"}))
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert [chain_hops(conn, i) for i in ids[:4]] == [3, 2, 1, 0]
        assert chain_hops(conn, ids[4]) == GOVERNED_HOPS + 2  # a loop stops at the bound
    with open_uow(world.db, readonly=True) as uow:
        for rid, refused in zip(ids[:4], (True, True, False, False), strict=True):
            with pytest.raises(FormRuleError) if refused else _nothing():
                subject_depth.require_subject_depth(uow, cast("Command", _Cmd()), rid)


class _Cmd:
    scope = "project:P123"
    actor = "user:uma"


class _nothing:
    def __enter__(self) -> None: ...
    def __exit__(self, *_: object) -> None: ...


def test_the_hops_are_the_hidden_statements_and_the_links_are_read_only() -> None:
    assert GOVERNED_HOPS == cf._HOPS == 2  # noqa: SLF001 (the pin: they move together)
    links = cf.subject_links()
    assert len({link.record_type for link in links}) == len(links) == 23
    assert cf.OWN_CLASS_TYPES == frozenset({"forms.Submission"})
    assert len(cf.ALSO_SUBJECT_LINKS) == 2
    assert subject_hops("forms.IntakeItem") == 1
    assert subject_hops("awp.IWP") is None


def test_the_three_named_types_need_three_hops_and_every_flow_in_use_needs_two_or_fewer() -> None:
    """The type structure: a gas test, an assignment and an intake item have a subject that has a
    subject (the form adds the first hop), so the form needs three. Every record type a form is
    about in the tree - the form sources' (permit, inspection), a traveler (step evidence), a scope
    item, an IWP, a scaffold, a tag, an intake code - takes two at most when its own subject is a
    root, which is how each flow is made."""
    for deep, target in TARGETS.items():
        assert subject_hops(deep) == 1 and subject_hops(target) == 1
        assert 1 + 1 + 1 > GOVERNED_HOPS
    in_use = {
        *load_form_sources(),
        "route.Traveler",
        "awp.ScopeItem",
        "awp.IWP",
        "scaffold.Scaffold",
        "engineering.Tag",
        "forms.IntakeCode",
        "core.Constraint",
    }
    assert {"permits.Permit", "quality.Inspection"} <= set(load_form_sources())
    for record_type in in_use:
        assert 1 + (subject_hops(record_type) or 0) <= GOVERNED_HOPS, record_type
    assert not set(TARGETS) & in_use


def test_depth_is_not_checked_without_a_subject(world: World) -> None:
    assert world.submit("uma", world.template()).key == "P123-FRM-0001"
