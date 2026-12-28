"""P2-REQ1-R2 round 3: the job reads as the system and sign-off as the lowest viewer. They give the
same ``facts`` when nothing behind a check is restricted, so a waiver reaches issue; a pin that
only the job can read is never waived at sign-off. Real checks, the real worker."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.constraints.commands import ClearConstraint
from tl_core.constraints.handlers import handle_clear_constraint
from tl_core.readiness.registry import load_checks
from tl_core.services.links import AddLink, handle_add_link
from tl_mod_awp import readiness as rd
from tl_mod_awp.errors import IwpNotReadyError
from tl_mod_awp.handlers import signoff
from tl_mod_awp.readiness import engine, views
from tl_mod_awp.worker import build_worker
from tl_mod_correspondence.handlers.technical import RaiseTechnical, handle_raise_technical
from tl_mod_documents.testing import DocumentsWorld
from tl_testkit.awp.awp_world import SCOPE, World
from tl_testkit.materials import acc_s3
from tl_testkit.permits.permit_world import World as PermitWorld
from tl_testkit.quality.insp_world import InspWorld
from tl_testkit.requisitions.req_world import World as ReqWorld
from tl_testkit.scaffold.scaffold_world import World as ScaffoldWorld

EIGHT = frozenset(
    {
        "documents_current",
        "inspections_planned",
        "labour_requested",
        "materials_reserved",
        "permits_planned",
        "requisitions_fulfilled",
        "rfis_answered",
        "scaffold_tagged",
    }
)


def stale_pin(w: World, tmp_path: Path, iwp: str) -> Callable[[], None]:
    """``iwp`` pins revision A of a drawing; the answer issues revision B."""
    objects = tmp_path / "drawings"
    drawing = w.documents(objects, "ISO-1")["ISO-1"]
    docs = DocumentsWorld(w.db, objects)
    w.call("uma", "PinIwpDocument", iwp=iwp, document=drawing, pin="A")

    def newer() -> None:
        docs.create_revision("ISO-1")
        docs.attach("ISO-1", "B")
        docs.issue("ISO-1", "B", "IFR")

    return newer


def job(w: World, iwp: str) -> views.ReadinessView:
    with open_uow(w.db) as uow:
        rd.request(uow, [iwp], reason="test")
    with build_worker(w.db) as worker:
        worker.runner.run_until_idle()
    with open_uow(w.db, readonly=True) as uow:
        view = views.readiness_of(uow.conn(), iwp)
    assert view is not None
    return view


def holds(w: World, iwp: str) -> list[tuple[str, str, str]]:
    sql = (
        "SELECT c.id, c.check_name, r.status FROM cur_core_constraint c "
        "JOIN cur_core_record r ON r.id = c.id WHERE c.subject_id = :i ORDER BY r.key"
    )
    return [
        (str(r["id"]), str(r["check_name"]), str(r["status"] or "Open")) for r in w.rows(sql, i=iwp)
    ]


def waive_all(w: World, iwp: str) -> None:
    for hold, _, status in holds(w, iwp):
        if status == "Open":
            w.module_call(_clear, hold=hold)


def _clear(uow: Any, cmd: Any, *, hold: str) -> None:
    handle_clear_constraint(
        uow,
        ClearConstraint(
            actor="user:ada", source="test", scope=SCOPE, constraint=hold, reason="not needed"
        ),
    )


def sign_and_issue(w: World, iwp: str) -> None:
    w.person("amy", ("admin",))
    with open_uow(w.db, readonly=True) as uow:
        current = signoff.iwp_record_hash(uow.conn(), iwp)
    for who in ("ada", "amy"):
        w.call(who, "SignOffIwp", iwp=iwp, record_hash=current)
    w.call("ada", "IssueIwp", iwp=iwp, record_hash=current, foreman="user:uma")


def everything_blocked(w: World, tmp_path: Path) -> str:
    """A package in Constraint check with something behind each of the eight checks."""
    iwp = w.iwp(
        estimated_hours="40",
        planned_start="2026-11-16",
        planned_finish="2026-11-20",
        foreman="user:uma",
    )
    stale_pin(w, tmp_path, iwp)()
    # permits and inspections: a rejected permit beside a requested one, a planned inspection
    w.person("rob", ("user",))  # the permit world asks as rob
    permits = PermitWorld(w.db)
    refused = permits.request(permit_kind="hot_work", for_record_id=iwp)
    permits.call("ada", "RejectPermit", permit=refused, reason="No")
    permits.request(permit_kind="general", for_record_id=iwp)
    InspWorld(w.db).plan(iwp)
    # a material requisition and a take-off line with nothing to cover them
    yard = acc_s3.World(w.db, tmp_path / "objects")
    yard.project, yard.number = SCOPE, "P123"
    yard.tree()
    item = yard.item(yard.code("FLG"), category="flange")
    yard.mto_line(item, "4.000", work_package=iwp)
    body = {
        "kind": "material",
        "subject": "Flanges",
        "lines": [{"item_id": item, "qty": "4", "uom": "EA"}],
    }
    reqs = ReqWorld(w.db)
    made = str(reqs.call("uma", "RaiseRequisition", requisition=body, for_record_id=iwp).stream_id)
    reqs.call("ada", "ApproveRequisition", requisition=made, expected_version=reqs.version(made))
    # an RFI still in draft, and a required scaffold that does not stand
    scaffolds = ScaffoldWorld(w.db)
    wanted = scaffolds.request(approve=False)
    reqs.call(
        "ada", "ApproveRequisition", requisition=wanted, expected_version=reqs.version(wanted)
    )
    scaffolds.require(iwp, scaffolds.register(wanted, who="ada"))
    with open_uow(w.db) as uow:
        rfi = handle_raise_technical(
            uow,
            RaiseTechnical(
                actor="user:uma",
                source="test",
                scope=SCOPE,
                subtype="rfi",
                subject="Which gasket",
                question="Which gasket goes on the flange?",
            ),
        )
    link = AddLink(
        actor="user:uma",
        source="test",
        scope=SCOPE,
        from_id=iwp,
        to_id=str(rfi.stream_id),
        relation="references",
    )
    with open_uow(w.db) as uow:
        handle_add_link(uow, link, by_module=True)
    w.set_status(iwp, "Constraint check")
    return iwp


def test_the_eight_checks_give_the_job_and_sign_off_the_same_facts(
    world: World, tmp_path: Path
) -> None:
    w = world
    iwp = everything_blocked(w, tmp_path)
    first = job(w, iwp)
    assert {c.name for c in first.checks if c.state == "blocked"} >= EIGHT
    with open_uow(w.db, readonly=True) as uow:
        day = engine.evaluation_day(uow.conn(), SCOPE)
        with cf.system_view():
            as_job = engine.evaluate(uow.conn(), iwp, day)
        with cf.use_viewer(cf.LOWEST):
            as_signer = engine.evaluate(uow.conn(), iwp, day)
    facts = {r.name: r.facts for r in as_job.results if r.name in EIGHT}
    assert None not in facts.values() and len(facts) == len(EIGHT)
    assert facts == {r.name: r.facts for r in as_signer.results if r.name in EIGHT}

    waive_all(w, iwp)
    assert job(w, iwp).ready and w.state(iwp) == "Ready"
    sign_and_issue(w, iwp)
    assert w.state(iwp) == "Issued"


def test_a_restricted_stale_pin_is_ready_by_the_job_and_refused_at_sign_off(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world
    iwp = w.iwp(foreman="user:uma")
    newer = stale_pin(w, tmp_path, iwp)
    newer()
    w.set_status(iwp, "Constraint check")
    with open_uow(w.db) as uow:
        uow.conn().execute(text("UPDATE cur_documents_document SET confidentiality = 'restricted'"))
    found = load_checks()
    monkeypatch.setattr(
        engine,
        "load_checks",
        lambda: {n: found[n] for n in ("constraints_cleared", "documents_current")},
    )
    job(w, iwp)
    waive_all(w, iwp)
    assert job(w, iwp).ready and w.state(iwp) == "Ready"
    before = holds(w, iwp)
    with pytest.raises(IwpNotReadyError):
        sign_and_issue(w, iwp)
    assert holds(w, iwp) == before == [(before[0][0], "documents_current", "Cleared")]
    assert w.state(iwp) == "Ready"
