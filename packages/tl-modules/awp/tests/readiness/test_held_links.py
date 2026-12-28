"""P2-REQ1-C3: a link that a readiness check reads is not removed by a plain user (D20, D21), and a
split drops no hold (D23).

``uma`` is a plain user; ``cy`` is a superuser, who holds ``core.constraint.waive``.
The system raises the hold from a blocked check, and clears it when the check passes. So taking
the link away would end the hold with its cause still there. Both databases.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from tl_adapters.db import make_engine, open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.constraints.commands import RaiseConstraint
from tl_core.constraints.handlers import handle_raise_constraint
from tl_core.modules import load_modules
from tl_core.readiness import IwpFacts, load_checks
from tl_core.services.errors import UnsupportedRecordTypeError
from tl_core.services.links import (
    AddLink,
    DeclineLink,
    FlagLink,
    RepinLink,
    RetractLink,
    SuggestLink,
    handle_add_link,
    handle_decline_link,
    handle_flag_link,
    handle_repin_link,
    handle_retract_link,
    handle_suggest_link,
)
from tl_core.util import new_ulid
from tl_mod_awp.errors import ScopeRuleError
from tl_mod_awp.readiness import engine
from tl_mod_correspondence.testing import CorrWorld
from tl_mod_documents.resolver import RepinDocumentLink, handle_repin_document_link
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_permits.checks import PermitsPlanned
from tl_testkit.awp.awp_world import SCOPE, World
from tl_testkit.materials.acc_s3 import World as MaterialsWorld
from tl_testkit.permits.permit_world import World as PermitWorld
from tl_testkit.scaffold.scaffold_world import World as ScaffoldWorld

TEXT = "a readiness check reads this link: removing it needs the core.constraint.waive access word"
PIN_TEXT = "a pin that a readiness check reads names an issued revision of its document"
TODAY = date(2026, 10, 1)


#: Each readiness check that reads links: the relation and the type of the record it reads.
LINK_CHECKS = {
    "documents_current": ("references", "documents.Document"),
    "rfis_answered": ("references", "correspondence.TechnicalItem"),
    "scaffold_tagged": ("requires", "scaffold.Scaffold"),
}


@dataclass
class Held:
    w: World
    iwp: str
    link: str
    check: str
    cause: Callable[[], Any]  # solve the cause through the owning module's own commands

    def evaluate(self) -> bool:
        checks = {
            k: v for k, v in load_checks().items() if k in (self.check, "constraints_cleared")
        }
        with open_uow(self.w.db) as uow:
            return engine.evaluate_now(uow, self.iwp, TODAY, checks).ready

    def row(self) -> dict[str, Any]:
        return self.w.rows("SELECT * FROM cur_links WHERE link_id = :i", i=self.link)[0]

    def holds(self) -> list[str]:
        sql = (
            "SELECT r.status FROM cur_core_constraint c JOIN cur_core_record r ON r.id = c.id "
            "WHERE c.subject_id = :i AND c.check_name = :n"
        )
        return [str(r["status"] or "Open") for r in self.w.rows(sql, i=self.iwp, n=self.check)]


def run(w: World, who: str, model: type[Any], handler: Any, **fields: Any) -> Any:
    cmd = model(actor=who if ":" in who else f"user:{who}", source="test", scope=SCOPE, **fields)
    with open_uow(w.db) as uow, cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
        return handler(uow, cmd)


def iwp_in_check(w: World) -> str:
    iwp = str(w.call("uma", "CreateIwp", discipline="PIP", title="T").stream_id)
    w.call("uma", "AddIwpScope", iwp=iwp, items=w.items(["10.0"] * 8))
    w.call("uma", "StartIwpDevelopment", iwp=iwp)
    w.call("uma", "SendIwpToConstraintCheck", iwp=iwp)
    return iwp


def link_of(w: World, from_id: str, to_id: str) -> str:
    sql = "SELECT link_id FROM cur_links WHERE from_id = :f AND to_id = :t"
    return str(w.rows(sql, f=from_id, t=to_id)[0]["link_id"])


def add(w: World, from_id: str, to_id: str, relation: str) -> str:
    made = run(w, "uma", AddLink, handle_add_link, from_id=from_id, to_id=to_id, relation=relation)
    return str(made.stream_id)


@pytest.fixture
def w(world: World) -> World:
    world.person("cy", ("user",))
    account = world.scalar("SELECT account_id FROM cur_account WHERE username = 'cy'")
    grant = GrantModuleRole(
        actor="user:ada",
        source="test",
        account_id=account,
        project=SCOPE,
        module="*",
        role="superuser",  # holds core.constraint.waive
        reason="test",
    )
    with open_uow(world.db) as uow:
        grant_module_role(uow, grant)
    return world


def documents(w: World, tmp_path: Path, iwp: str) -> tuple[DocumentsWorld, str]:
    doc = w.documents(tmp_path / "objects", "ISO-1")["ISO-1"]
    w.call("uma", "PinIwpDocument", iwp=iwp, document=doc, pin="A")
    return DocumentsWorld(w.db, tmp_path / "objects"), doc


def held_document(w: World, tmp_path: Path) -> Held:
    iwp = iwp_in_check(w)
    docs, doc = documents(w, tmp_path, iwp)
    link = link_of(w, iwp, doc)
    docs.create_revision("ISO-1")
    docs.attach("ISO-1", "B")
    docs.issue("ISO-1", "B")

    def solve() -> None:
        run(w, "uma", RepinDocumentLink, handle_repin_document_link, link_id=link, pin="B")

    return Held(w, iwp, link, "documents_current", solve)


def held_rfi(w: World, tmp_path: Path) -> Held:
    iwp = iwp_in_check(w)
    rfi = str(CorrWorld(w.db).raise_technical().stream_id)
    link = add(w, iwp, rfi, "references")
    return Held(w, iwp, link, "rfis_answered", lambda: None)


def held_scaffold(w: World, tmp_path: Path) -> Held:
    iwp = iwp_in_check(w)
    scaffolds = ScaffoldWorld(w.db)
    scaffolds.person("rob", ("user",))
    scaffolds.person("sam", ("user",), {"scaffold": "superuser", "requisitions": "superuser"})
    sid = str(
        scaffolds.call(
            "rob",
            "RegisterScaffold",
            request_id=_request(scaffolds),
            title="Scaffold A",
        ).stream_id
    )
    link = add(w, iwp, sid, "requires")

    def solve() -> None:
        for who, name in (
            ("rob", "DesignScaffold"),
            ("rob", "ErectScaffold"),
            ("sam", "TagScaffoldGreen"),
        ):
            scaffolds.call(who, name, scaffold=sid)

    return Held(w, iwp, link, "scaffold_tagged", solve)


def _request(scaffolds: ScaffoldWorld) -> str:
    from tl_testkit.scaffold.scaffold_world import SCAFFOLD_REQUEST

    made = scaffolds.call("rob", "RaiseRequisition", requisition=dict(SCAFFOLD_REQUEST))
    rid = str(made.stream_id)
    scaffolds.call(
        "sam", "ApproveRequisition", requisition=rid, expected_version=scaffolds.version(rid)
    )
    return rid


BUILDERS = {"document": held_document, "rfi": held_rfi, "scaffold": held_scaffold}
ACTS: dict[str, tuple[type[Any], Any, dict[str, Any]]] = {
    "retract": (RetractLink, handle_retract_link, {"reason": "x"}),
    "broken": (FlagLink, handle_flag_link, {"reason": "x", "status": "broken"}),
    "stale": (FlagLink, handle_flag_link, {"reason": "x", "status": "stale"}),
}


def act(held: Held, who: str, name: str) -> Any:
    model, handler, fields = ACTS[name]
    return run(held.w, who, model, handler, link_id=held.link, **fields)


@pytest.mark.parametrize("name", ["retract", "broken", "stale"])
@pytest.mark.parametrize("relation", sorted(BUILDERS))
def test_a_plain_user_cannot_take_the_link_from_a_system_hold(
    w: World, tmp_path: Path, relation: str, name: str
) -> None:
    held = BUILDERS[relation](w, tmp_path)
    assert held.evaluate() is False
    assert held.holds() == ["Open"]
    before = held.row()
    with pytest.raises(ForbiddenError) as refused:
        act(held, "uma", name)
    assert str(refused.value) == TEXT
    assert held.row() == before
    assert held.evaluate() is False
    assert held.holds() == ["Open"]
    assert w.state(held.iwp) == "Constraint check"


@pytest.mark.parametrize("relation", sorted(BUILDERS))
def test_the_link_is_kept_before_any_evaluation_and_from_an_agent(
    w: World, tmp_path: Path, relation: str
) -> None:
    held = BUILDERS[relation](w, tmp_path)
    before = held.row()
    for who in ("uma", "agent:bot"):
        with pytest.raises(ForbiddenError):
            act(held, who, "retract")
    assert held.row() == before
    assert held.holds() == []


@pytest.mark.parametrize("relation", sorted(BUILDERS))
def test_a_holder_of_the_waive_word_may_take_the_link(
    w: World, tmp_path: Path, relation: str
) -> None:
    held = BUILDERS[relation](w, tmp_path)
    assert held.evaluate() is False
    act(held, "cy", "retract")
    assert held.row()["status"] == "retracted"
    assert held.evaluate() is True


@pytest.mark.parametrize("relation", ["document", "scaffold"])
def test_solving_the_cause_still_ends_the_hold(w: World, tmp_path: Path, relation: str) -> None:
    held = BUILDERS[relation](w, tmp_path)
    assert held.evaluate() is False
    held.cause()
    assert held.evaluate() is True
    assert held.holds() == ["Cleared"]


def test_links_no_check_reads_stay_removable_by_a_user(w: World, tmp_path: Path) -> None:
    iwp = iwp_in_check(w)
    docs, doc = documents(w, tmp_path, iwp)
    cwp_link = add(w, str(docs.register("ISO-9").stream_id), doc, "references")
    other = add(w, iwp, doc, "requires")  # an IWP link to a document by another relation
    for link in (cwp_link, other):
        run(w, "uma", RetractLink, handle_retract_link, link_id=link, reason="x")


def test_a_suggested_scaffold_link_is_read_so_it_is_not_declined_by_a_user(
    w: World, tmp_path: Path
) -> None:
    held = held_scaffold(w, tmp_path)
    scaffold = str(held.row()["to_id"])
    act(held, "cy", "retract")
    made = run(
        w, "uma", SuggestLink, handle_suggest_link,
        from_id=held.iwp, to_id=scaffold, relation="requires", link_source="manual",
    )  # fmt: skip
    held.link = str(made.stream_id)
    assert held.evaluate() is False
    with pytest.raises(ForbiddenError) as refused:
        run(w, "uma", DeclineLink, handle_decline_link, link_id=held.link)
    assert str(refused.value) == TEXT
    assert held.evaluate() is False
    run(w, "cy", DeclineLink, handle_decline_link, link_id=held.link)
    assert held.evaluate() is True


def test_a_suggested_document_link_is_not_read_so_a_user_declines_it(
    w: World, tmp_path: Path
) -> None:
    iwp = iwp_in_check(w)
    doc = w.documents(tmp_path / "objects", "ISO-1")["ISO-1"]
    made = run(
        w, "uma", SuggestLink, handle_suggest_link,
        from_id=iwp, to_id=doc, relation="references", link_source="manual",
    )  # fmt: skip
    run(w, "uma", DeclineLink, handle_decline_link, link_id=str(made.stream_id))


@pytest.mark.parametrize("pin", ["Z", "C", ""])
def test_a_held_pin_names_an_issued_revision(w: World, tmp_path: Path, pin: str) -> None:
    held = held_document(w, tmp_path)
    DocumentsWorld(w.db, tmp_path / "objects").create_revision("ISO-1")  # C is a draft
    assert held.evaluate() is False
    before = held.row()
    for who in ("uma", "cy"):
        with pytest.raises(UnsupportedRecordTypeError) as refused:
            run(w, who, RepinLink, handle_repin_link, link_id=held.link, pin=pin)
        assert str(refused.value) == PIN_TEXT
    assert held.row() == before


@pytest.mark.parametrize("pin", ["B", None])
def test_a_user_may_still_repin_to_what_pinning_allows(
    w: World, tmp_path: Path, pin: str | None
) -> None:
    held = held_document(w, tmp_path)
    assert held.evaluate() is False
    run(w, "uma", RepinLink, handle_repin_link, link_id=held.link, pin=pin)
    assert held.evaluate() is True


def test_a_pin_to_a_voided_document_is_not_moved(w: World, tmp_path: Path) -> None:
    held = held_document(w, tmp_path)
    with open_uow(w.db) as uow:  # a projection write: the document record is voided
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :y WHERE id = :i"),
            {"y": True, "i": held.row()["to_id"]},
        )
    with pytest.raises(UnsupportedRecordTypeError):
        run(w, "uma", RepinLink, handle_repin_link, link_id=held.link, pin="B")


def test_every_check_that_reads_links_has_its_row(w: World) -> None:
    """A new check whose SQL reads ``cur_links`` is added to ``LINK_CHECKS`` with what it reads,
    and its module declares that row."""
    specs = {spec.name: spec for spec in load_modules()}
    iwp = w.iwp()
    facts = IwpFacts(
        record_id=iwp,
        scope=SCOPE,
        key="IWP-1",
        status="Draft",
        estimated_hours=10.0,
        planned_start=TODAY,
        planned_finish=TODAY,
    )
    engine_ = make_engine(w.db)
    seen: list[str] = []
    event.listen(engine_, "before_cursor_execute", lambda *a: seen.append(str(a[2])))
    readers: dict[str, str] = {}
    try:
        for name, check in sorted(load_checks().items()):
            seen.clear()
            with engine_.connect() as conn:
                assert check.evaluate(conn, facts, TODAY).state != "unknown", name
            package = type(check).__module__
            found = importlib.util.find_spec(package)
            assert found is not None and found.origin is not None
            source = Path(found.origin).read_text(encoding="utf-8")
            if "cur_links" in source or any("cur_links" in s for s in seen):
                readers[name] = package.split(".")[0].removeprefix("tl_mod_")
    finally:
        engine_.dispose()
    assert sorted(readers) == sorted(LINK_CHECKS)
    for name, module in readers.items():
        relation, to_type = LINK_CHECKS[name]
        declared = {(r.from_type, r.relation, r.to_type) for r in specs[module].held_links}
        assert ("awp.IWP", relation, to_type) in declared, name
    every = {(r.relation, r.to_type) for s in specs.values() for r in s.held_links}
    assert every == set(LINK_CHECKS.values())  # no row that no check reads


# --- a split drops no hold (D23) -------------------------------------------------------------

MSG_OPEN = "clear or withdraw the open constraints of this package first"
MSG_CHECK = (
    "a readiness check raised a hold on this package: "
    "splitting it needs the core.constraint.waive access word"
)


def split(w: World, who: str, iwp: str) -> Any:
    sql = "SELECT from_id FROM cur_links WHERE to_id = :i AND relation = 'belongs_to'"
    items = [str(r["from_id"]) for r in w.rows(sql + " AND status = 'active'", i=iwp)]
    return w.call(
        who,
        "SplitIwp",
        iwp=iwp,
        mode="by_scope",
        groups=[items[: len(items) // 2], items[len(items) // 2 :]],
        reason="x",
    )


def new_ids(made: Any) -> list[str]:
    return next(e.payload["new_ids"] for e in made.events if e.event_type == "IWP.Split")


def links_of(w: World, iwp: str) -> list[tuple[str, str, str, str | None, str]]:
    sql = (
        "SELECT to_id, relation, status, pin, source FROM cur_links WHERE from_id = :i "
        "AND status <> 'retracted' ORDER BY relation, to_id, pin"
    )
    return [
        (str(r["to_id"]), str(r["relation"]), str(r["status"]), r["pin"], str(r["source"]))
        for r in w.rows(sql, i=iwp)
    ]


def constraints_of(w: World, iwp: str) -> list[tuple[str, str]]:
    sql = (
        "SELECT c.source, r.status FROM cur_core_constraint c JOIN cur_core_record r "
        "ON r.id = c.id WHERE c.subject_id = :i ORDER BY r.key"
    )
    return [(str(r["source"]), str(r["status"] or "Open")) for r in w.rows(sql, i=iwp)]


def untouched(w: World, iwp: str, call: Any, error: type[Exception]) -> str:
    """``call`` is refused and writes nothing; the refusal text."""
    before = (w.scalar("SELECT COUNT(*) FROM events"), w.state(iwp), links_of(w, iwp))
    with pytest.raises(error) as refused:
        call()
    assert (w.scalar("SELECT COUNT(*) FROM events"), w.state(iwp), links_of(w, iwp)) == before
    return str(refused.value)


def raise_manual(w: World, iwp: str) -> None:
    cmd = RaiseConstraint(
        actor="user:uma",
        source="test",
        scope=SCOPE,
        subject=iwp,
        phase="complete",
        severity="advisory",
        category="other",
        owner="user:uma",
    )
    with open_uow(w.db) as uow:
        handle_raise_constraint(uow, cmd)


def raise_by_module(w: World, iwp: str, source: str) -> None:
    from tl_core.constraints import raise_constraint

    with open_uow(w.db) as uow:
        raise_constraint(
            uow,
            subject_id=iwp,
            phase="ready",
            severity="advisory",
            category="other",
            source=source,  # pyright: ignore[reportArgumentType]
            check_name=None,
            facts_hash=None,
            by_module="awp",
        )


def follow(w: World, held: Held, new: str) -> Held:
    """The same hold as it stands on a package made by a split."""
    link = next(
        str(r["link_id"])
        for r in w.rows("SELECT link_id FROM cur_links WHERE from_id = :i", i=new)
        if held.row()["to_id"]
        == w.scalar("SELECT to_id FROM cur_links WHERE link_id = :l", l=r["link_id"])
    )
    return Held(w, new, link, held.check, held.cause)


@pytest.mark.parametrize("relation", sorted(BUILDERS))
def test_a_split_of_a_held_package_needs_the_waive_word_and_carries_the_link(
    w: World, tmp_path: Path, relation: str
) -> None:
    held = BUILDERS[relation](w, tmp_path)
    assert held.evaluate() is False
    refusal = untouched(w, held.iwp, lambda: split(w, "uma", held.iwp), ForbiddenError)
    assert refusal == MSG_CHECK
    carried = links_of(w, held.iwp)

    made = split(w, "cy", held.iwp)

    new = new_ids(made)
    keys = [str(w.column("cur_core_record", "key", n)) for n in new]
    assert w.state(held.iwp) == "Split"
    assert held.holds() == ["Cleared"]
    reason = w.rows(
        "SELECT payload FROM events WHERE event_type = 'Constraint.Cleared' AND actor = 'svc:awp'"
    )
    assert f"split into {', '.join(keys)}" in str(reason[-1]["payload"])
    for n in new:
        assert links_of(w, n) == carried
        assert w.state(n) == "Planned"  # not Ready before its own evaluation
        w.call("uma", "StartIwpDevelopment", iwp=n)
        w.call("uma", "SendIwpToConstraintCheck", iwp=n)
        part = follow(w, held, n)
        assert part.evaluate() is False
        assert w.state(n) == "Constraint check"
        assert part.holds() == ["Open"]


@pytest.mark.parametrize("relation", sorted(BUILDERS))
def test_a_split_with_no_hold_runs_as_a_user_and_carries_the_link(
    w: World, tmp_path: Path, relation: str
) -> None:
    held = BUILDERS[relation](w, tmp_path)
    carried = links_of(w, held.iwp)
    for n in new_ids(split(w, "uma", held.iwp)):
        assert links_of(w, n) == carried


@pytest.mark.parametrize("who", ["uma", "cy", "ada"])
@pytest.mark.parametrize("source", ["manual", "rule", "feed_hold", "thread_hold"])
def test_an_open_constraint_no_check_raised_refuses_everybody(
    w: World, who: str, source: str
) -> None:
    iwp = iwp_in_check(w)
    if source == "manual":
        raise_manual(w, iwp)
    else:
        raise_by_module(w, iwp, source)
    key = w.rows("SELECT r.key FROM cur_core_constraint c JOIN cur_core_record r ON r.id = c.id")
    refusal = untouched(w, iwp, lambda: split(w, who, iwp), ScopeRuleError)
    assert refusal == f"{MSG_OPEN} (1: {key[0]['key']})"
    assert [state for _, state in constraints_of(w, iwp)] == ["Open"]


def test_a_cleared_constraint_does_not_stop_a_split(w: World) -> None:
    iwp = iwp_in_check(w)
    raise_manual(w, iwp)
    cid = w.rows("SELECT id FROM cur_core_constraint")[0]["id"]
    w.set_status(str(cid), "Cleared")
    assert len(new_ids(split(w, "uma", iwp))) == 2


def test_a_stale_and_a_suggested_link_stay_as_they_are(w: World, tmp_path: Path) -> None:
    held = BUILDERS["document"](w, tmp_path)  # the pin of A is stale: B is issued
    scaffold = BUILDERS["scaffold"]
    other = scaffold(w, tmp_path)
    scaffold_id = str(other.row()["to_id"])
    run(w, "cy", RetractLink, handle_retract_link, link_id=other.link, reason="x")
    run(
        w, "uma", SuggestLink, handle_suggest_link,
        from_id=held.iwp, to_id=scaffold_id, relation="requires", link_source="manual",
    )  # fmt: skip
    carried = links_of(w, held.iwp)
    assert sorted(row[2] for row in carried) == ["stale", "suggested"]
    for n in new_ids(split(w, "uma", held.iwp)):
        assert links_of(w, n) == carried


def test_a_hidden_pinned_document_is_carried_and_named_to_nobody(w: World, tmp_path: Path) -> None:
    iwp = iwp_in_check(w)
    _, doc = documents(w, tmp_path, iwp)
    with open_uow(w.db) as uow:  # a projection write: the document becomes restricted
        uow.conn().execute(
            text("UPDATE cur_documents_document SET confidentiality = 'restricted' WHERE id = :i"),
            {"i": doc},
        )
    with open_uow(w.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), "user:uma")
        assert cf.is_hidden(uow.conn(), doc, viewer)
    carried = links_of(w, iwp)
    mark = int(w.scalar("SELECT MAX(seq) FROM events"))

    with cf.use_viewer(viewer):
        made = split(w, "uma", iwp)

    assert doc not in made.model_dump_json()
    for n in new_ids(made):
        assert links_of(w, n) == carried
    rows = w.rows(
        "SELECT event_id, stream_id, stream_type, event_type, payload FROM events WHERE seq > :s",
        s=mark,
    )
    with open_uow(w.db, readonly=True) as uow:
        hidden = cf.hidden_row_ids(uow.conn(), rows, viewer)
    shown = [r for r in rows if r["event_id"] not in hidden]
    assert shown and not [r for r in shown if doc in str(r["payload"])]


def test_a_link_to_a_missing_record_is_kept_and_carried(w: World, tmp_path: Path) -> None:
    held = BUILDERS["document"](w, tmp_path)
    doc = str(held.row()["to_id"])
    with open_uow(w.db) as uow:  # a damaged ledger: the target row is gone
        uow.conn().execute(text("DELETE FROM cur_core_record WHERE id = :i"), {"i": doc})
    with pytest.raises(ForbiddenError):
        run(w, "uma", RetractLink, handle_retract_link, link_id=held.link, reason="x")
    carried = links_of(w, held.iwp)
    for n in new_ids(split(w, "uma", held.iwp)):
        assert links_of(w, n) == carried


# --- the split looks at the source (D24) ---------------------------------------------------------


def permit(w: World, iwp: str, rejected: bool) -> None:
    permits = PermitWorld(w.db)
    made = permits.request(who="uma", for_record_id=iwp)
    if rejected:
        permits.call("ada", "RejectPermit", permit=made, reason="no")


def evaluate_permits(w: World, iwp: str) -> None:
    checks = {"permits_planned": load_checks()["permits_planned"]}
    with open_uow(w.db) as uow:
        engine.evaluate_now(uow, iwp, TODAY, checks)


def cause_permit_requested(w: World, tmp_path: Path, iwp: str) -> None:
    permit(w, iwp, rejected=False)
    evaluate_permits(w, iwp)  # pending: it raises no hold


def cause_permit_rejected(w: World, tmp_path: Path, iwp: str) -> None:
    permit(w, iwp, rejected=True)  # blocked and not evaluated: no hold yet


def cause_materials(w: World, tmp_path: Path, iwp: str) -> None:
    materials = MaterialsWorld(w.db, tmp_path / "materials")
    materials.project = SCOPE
    materials.mto_line(new_ulid(), "6.000", work_package=iwp)


CAUSES = {
    "permit-requested": cause_permit_requested,
    "permit-rejected": cause_permit_rejected,
    "materials": cause_materials,
}


@pytest.mark.parametrize("cause", sorted(CAUSES))
def test_a_cause_the_split_leaves_behind_needs_the_waive_word(
    w: World, tmp_path: Path, cause: str
) -> None:
    iwp = iwp_in_check(w)
    CAUSES[cause](w, tmp_path, iwp)
    assert constraints_of(w, iwp) == []  # no hold stands: only the source's own checks see it

    refusal = untouched(w, iwp, lambda: split(w, "uma", iwp), ForbiddenError)

    assert refusal == MSG_CHECK
    assert len(new_ids(split(w, "cy", iwp))) == 2


def test_an_early_split_with_a_blocked_check_that_names_nothing_is_free(w: World) -> None:
    iwp = iwp_in_check(w)
    with open_uow(w.db, readonly=True) as uow:
        found = engine.evaluate(uow.conn(), iwp, TODAY).results
    labour = next(r for r in found if r.name == "labour_requested")
    assert (labour.state, labour.resolve_via) == ("blocked", [])
    assert len(new_ids(split(w, "uma", iwp))) == 2


def test_a_check_that_fails_to_answer_needs_the_waive_word(
    w: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    iwp = iwp_in_check(w)

    def broken(self: object, conn: object, facts: object, today: object) -> None:
        raise RuntimeError("no answer")

    monkeypatch.setattr(PermitsPlanned, "evaluate", broken)
    assert untouched(w, iwp, lambda: split(w, "uma", iwp), ForbiddenError) == MSG_CHECK


def test_the_holds_a_split_closes_carry_its_correlation_id(w: World, tmp_path: Path) -> None:
    held = BUILDERS["document"](w, tmp_path)
    assert held.evaluate() is False
    split(w, "cy", held.iwp)
    found = {
        str(r["event_type"]): str(r["correlation_id"])
        for r in w.rows(
            "SELECT event_type, correlation_id FROM events "
            "WHERE event_type IN ('IWP.Split', 'Constraint.Cleared')"
        )
    }
    assert found["Constraint.Cleared"] == found["IWP.Split"]


def test_the_refused_split_reads_the_same_number_of_times_for_any_scope(
    w: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    counts: list[int] = []
    for size in (4, 16):
        iwp = str(w.call("uma", "CreateIwp", discipline="PIP", title="T").stream_id)
        w.call("uma", "AddIwpScope", iwp=iwp, items=w.items(["1.0"] * size))
        permit(w, iwp, rejected=True)
        seen: list[str] = []

        def listen(*args: Any, seen: list[str] = seen) -> None:
            seen.append(str(args[2]))

        event.listen(Engine, "before_cursor_execute", listen)
        try:
            with pytest.raises(ForbiddenError):
                split(w, "uma", iwp)
        finally:
            event.remove(Engine, "before_cursor_execute", listen)
        counts.append(len(seen))
    assert counts[0] == counts[1] > 0
