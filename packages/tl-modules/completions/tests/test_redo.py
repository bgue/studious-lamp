"""RedoItrs and the hold on an ended check sheet (P2-COMPLETIONS S11; Q38, Q41, Q45, Q46 defaults).

Redo voids the ITR travelers of member tags, finished ones too; ``GenerateItrs`` makes new ones. A
confirmed ITR step whose sheet was returned, voided or sent again holds the certificate.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

import pytest
from completions_world import CompletionsWorld
from test_holds import (
    Plant,
    _classed_tags,  # pyright: ignore[reportPrivateUsage]
    _failed_inspection,  # pyright: ignore[reportPrivateUsage]
    planted,
)
from tl_adapters._unit import BaseUnitOfWork
from tl_adapters.db import is_postgres, open_uow
from tl_core import confidentiality as cf
from tl_core.actions import allowed_actions
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import command_index
from tl_core.kit.errors import MSG_UNKNOWN, KitRuleError, KitStaleError
from tl_core.services.errors import NoChangesError, RecordNotFoundError, ServiceError
from tl_core.text import MSG_RECORD_ID
from tl_core.typed_ids import TypedIdError
from tl_core.util import new_ulid
from tl_mod_assign.walk_world import count_statements
from tl_mod_completions import holds
from tl_mod_completions.sections import system_sections
from tl_mod_route.errors import MSG_EVIDENCE, MSG_TRAVELER_STATE, RouteRuleError, RouteStateError
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer
from tl_testkit.quality.punch_world import SCOPE

SIGNED = "withdraw the certificate before you redo ITRs"
PUMP = "47-P-0001"
WHY = "the class was wrong"


@pytest.fixture
def plant(world: CompletionsWorld) -> Plant:
    made = planted(world)
    world.grant("uma", "route", "superuser")  # uma: completions.system.edit and VoidTraveler
    return made


def redo(plant: Plant, tags: str = PUMP, who: str = "uma", **more: Any) -> Any:
    fields = {"system": plant.sub, "tags": tags, "reason": WHY, **more}
    return plant.world.call(who, "RedoItrs", **fields)


def refused(plant: Plant, kind: type[Exception], words: str | None, act: Callable[[], Any]) -> None:
    before = plant.world.count("events")
    with pytest.raises(kind) as caught:
        act()
    assert words is None or str(caught.value) == words
    assert plant.world.count("events") == before


def live(plant: Plant, tag: str) -> str | None:
    rows = plant.world.rows(
        "SELECT t.id FROM cur_route_traveler t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.subject_id = :s AND COALESCE(r.status, 'Open') <> 'Void'",
        s=tag,
    )
    return str(rows[0]["id"]) if rows else None


def sheets_of(plant: Plant, traveler: str) -> list[str]:
    rows = plant.world.rows(
        "SELECT id FROM cur_forms_submission WHERE subject_id = :s ORDER BY id", s=traveler
    )
    return [str(r["id"]) for r in rows]


def set_class(plant: Plant, tag: str, class_code: str) -> None:
    plant.sql("UPDATE cur_engineering_tag SET class_code = :c WHERE id = :i", c=class_code, i=tag)


def test_redo_of_a_finished_tag_gives_a_new_traveler_without_the_old_work(plant: Plant) -> None:
    old = plant.world.traveler_of(plant.pump)
    old_sheets = sheets_of(plant, old)
    version = plant.world.version(plant.sub)
    done = redo(plant, expected_version=version)
    assert done.version == version == plant.world.version(plant.sub)
    assert plant.world.state_of(old, "Open") == "Void"
    assert [e.event_type for e in done.events].count("Traveler.Voided") == 1
    assert live(plant, plant.pump) is None
    assert plant.failing() == {"itrs"}
    plant.generate()
    new = live(plant, plant.pump)
    assert new is not None and new != old
    keys = plant.world.itr_keys(new)
    assert [plant.world.step_state(new, k) for k in keys][0] == "ready"
    assert plant.failing() == {"itrs"}
    with pytest.raises(ServiceError):  # a sheet of the old traveler does not count on the new one
        plant.world.step("rob", new, keys[0], evidence={"submission_id": old_sheets[0]})
    for key in keys:
        plant.world.itr_step(new, key)
    assert plant.failing() == set()
    plant.record()
    plant.confirm()


def test_a_sheet_about_the_tag_does_not_count_again_after_a_redo(plant: Plant) -> None:
    """It fits every traveler of the tag, so the void of the traveler must take it along."""
    tag = plant.add("47-P-0002")
    plant.generate()
    old = plant.world.traveler_of(tag)
    keys = plant.world.itr_keys(old)
    sheets = {key: plant.world.itr_step(old, key, about=tag) for key in keys}
    assert plant.failing() == set()
    redo(plant, "47-P-0002")
    plant.generate()
    new = live(plant, tag)
    assert new is not None
    refused(
        plant,
        RouteRuleError,
        MSG_EVIDENCE,
        lambda: plant.world.itr_step(new, keys[0], sheet=sheets[keys[0]]),
    )
    for key in keys:  # a new sheet about the tag is taken
        plant.world.itr_step(new, key, about=tag)
    assert plant.failing() == set()


def test_a_sheet_about_the_tag_is_used_up_by_an_open_traveler_that_is_voided(plant: Plant) -> None:
    """Also when it was voided by mistake: a new sheet is filled."""
    tag = plant.add("47-P-0002")
    plant.generate()
    old = plant.world.traveler_of(tag)
    sheet = plant.world.itr_step(old, "a-install", about=tag, confirm=False)
    plant.world.call("con", "VoidTraveler", traveler_id=old, reason="by mistake")
    plant.generate()
    new = live(plant, tag)
    assert new is not None
    refused(
        plant,
        RouteRuleError,
        MSG_EVIDENCE,
        lambda: plant.world.itr_step(new, "a-install", sheet=sheet),
    )


def test_a_sheet_about_the_tag_counts_again_on_its_own_live_traveler(plant: Plant) -> None:
    tag = plant.add("47-P-0002")
    plant.generate()
    old = plant.world.traveler_of(tag)
    sheet = plant.world.itr_step(old, "a-install", about=tag, confirm=False)
    other = plant.add("47-P-0003")
    plant.generate()
    refused(  # the sheet of another tag, whose traveler is live
        plant,
        RouteRuleError,
        MSG_EVIDENCE,
        lambda: plant.world.itr_step(plant.world.traveler_of(other), "a-install", sheet=sheet),
    )
    plant.world.call(
        "con", "RefuseStep", traveler_id=old, step_key="a-install", attempt=1, reason="again"
    )
    plant.world.step("rob", old, "a-install", evidence={"submission_id": sheet})


@pytest.mark.parametrize("cause", ["class changed", "route gone", "another package"])
def test_redo_clears_the_hold_of_a_traveler_that_is_no_longer_the_tags(
    plant: Plant, cause: str
) -> None:
    tag = plant.add("47-P-0002")
    plant.generate()
    plant.world.finish_itrs(tag)
    if cause == "another package":
        plant.sql(
            "UPDATE cur_route_traveler SET route_package = 'co.other.x@1.0.0' WHERE id = :i",
            i=plant.world.traveler_of(tag),
        )
    else:
        set_class(plant, tag, "Motor" if cause == "class changed" else "Vessel")
    assert plant.failing() == {"itrs"}
    redo(plant, "47-P-0002")
    if cause == "route gone":
        with pytest.raises(NoChangesError):
            plant.generate()
    else:
        plant.generate()
        new = live(plant, tag)
        assert new is not None
        for key in plant.world.itr_keys(new):
            plant.world.itr_step(new, key)
    assert plant.failing() == set()


def test_redo_is_refused_while_a_signature_stands_and_allowed_after_withdrawal(
    plant: Plant,
) -> None:
    plant.record()
    plant.confirm()
    refused(plant, KitRuleError, SIGNED, lambda: redo(plant))
    plant.world.call("con", "WithdrawCertificate", system=plant.sub, reason=WHY)
    redo(plant)
    assert live(plant, plant.pump) is None


def move_tag(plant: Plant, source: str, target: str) -> None:
    plant.world.call("uma", "RemoveMembers", system=source, tags=PUMP, reason="moved")
    plant.world.call("uma", "AssignMembers", system=target, tags=PUMP)


@pytest.mark.parametrize("act", ["confirm", "waive"])
def test_a_tag_moved_out_of_a_signed_subsystem_is_not_redone_elsewhere(
    plant: Plant, act: str
) -> None:
    """Else it could be moved back, and that certificate would stand on voided ITRs."""
    other = plant.world.subsystem(plant.system, key="200-02")
    plant.record()
    {"confirm": plant.confirm, "waive": plant.waive}[act]()
    move_tag(plant, plant.sub, other)
    key = plant.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=plant.sub)
    words = f"{PUMP} is covered by the certificate of {key}: withdraw that one first"
    refused(plant, KitRuleError, words, lambda: redo(plant, system=other))
    plant.world.call("con", "WithdrawCertificate", system=plant.sub, reason=WHY)
    redo(plant, system=other)
    assert live(plant, plant.pump) is None


def test_a_signature_made_after_the_tag_left_does_not_cover_it(plant: Plant) -> None:
    other = plant.world.subsystem(plant.system, key="200-02")
    tag = plant.add("47-P-0002")
    plant.generate()
    plant.world.finish_itrs(tag)
    move_tag(plant, plant.sub, other)
    plant.record()
    plant.confirm()
    redo(plant, system=other)
    assert live(plant, plant.pump) is None


def test_a_tag_left_out_of_the_renewed_certificate_may_be_redone(plant: Plant) -> None:
    """Withdrawn, the tag taken out, signed again: the standing signature does not cover it."""
    other = plant.world.subsystem(plant.system, key="200-02")
    tag = plant.add("47-P-0002")
    plant.generate()
    plant.world.finish_itrs(tag)
    plant.record()
    plant.confirm()
    plant.world.call("con", "WithdrawCertificate", system=plant.sub, reason=WHY)
    move_tag(plant, plant.sub, other)
    plant.record()
    plant.waive(attempt=2)
    redo(plant, system=other)
    assert live(plant, plant.pump) is None


def test_another_subsystem_that_cannot_be_read_in_full_refuses(plant: Plant) -> None:
    other = plant.world.subsystem(plant.system, key="200-02")
    move_tag(plant, plant.sub, other)
    plant.sql(
        "UPDATE cur_route_traveler SET gate_inspections_json = :v WHERE id = :i",
        v='{"ghost": "x"}',
        i=plant.mc,
    )
    refused(plant, KitRuleError, holds.MSG_UNREAD, lambda: redo(plant, system=other))


@pytest.mark.parametrize(
    "first, second", [("redo", "redo"), ("redo", "confirm"), ("confirm", "redo")]
)
def test_two_acts_at_once_leave_no_signature_on_voided_itrs(
    plant: Plant, monkeypatch: pytest.MonkeyPatch, first: str, second: str
) -> None:
    if not is_postgres(plant.world.db):
        pytest.skip("SQLite takes one writer at a time")
    if "confirm" in (first, second):
        plant.record()
    acts = {"redo": lambda: redo(plant), "confirm": plant.confirm}
    inside, real = threading.Event(), BaseUnitOfWork.append

    def slow(self: Any, *args: Any, **kwargs: Any) -> Any:
        done = real(self, *args, **kwargs)
        if threading.current_thread().name == "first" and not inside.is_set():
            inside.set()  # written, not committed: the second act starts now
            time.sleep(1)
        return done

    monkeypatch.setattr(BaseUnitOfWork, "append", slow)
    outcome: dict[str, Exception | None] = {}

    def run(name: str, act: Callable[[], Any]) -> None:
        outcome[name] = None
        try:
            act()
        except Exception as exc:
            outcome[name] = exc

    threads = [
        threading.Thread(target=run, args=(n, acts[a]), name=n)
        for n, a in (("first", first), ("second", second))
    ]
    threads[0].start()
    assert inside.wait(20)
    threads[1].start()
    for thread in threads:
        thread.join(60)
    assert outcome["first"] is None
    assert isinstance(outcome["second"], ServiceError)
    signed = plant.world.step_state(plant.mc, "mc") == "confirmed"
    assert signed is (first == "confirm")
    assert (live(plant, plant.pump) is not None) is signed


def test_a_waived_signature_refuses_redo_too(plant: Plant) -> None:
    plant.record()
    plant.waive()
    refused(plant, KitRuleError, SIGNED, lambda: redo(plant))


def test_redo_needs_the_void_word_and_the_system_word(plant: Plant) -> None:
    refused(plant, ForbiddenError, None, lambda: redo(plant, who="rob"))  # no VoidTraveler
    # every person with an account holds the system word (user level); it is the command's door
    assert command_index()["RedoItrs"] == ("completions", "user")
    assert command_index()["VoidTraveler"][0] == "route"


def test_one_bad_tag_refuses_the_whole_act_and_hidden_is_unknown(plant: Plant) -> None:
    hidden = plant.add("47-P-0002")
    plant.add("47-P-0003")  # a member with no ITRs
    other = plant.world.subsystem(plant.system, key="200-02")
    plant.add("47-P-0004", sub=other)
    plant.world.call("uma", "GenerateItrs", system=other)

    def both(number: str) -> Callable[[], Any]:
        return lambda: redo(plant, f"{PUMP}, {number}")

    refused(plant, KitRuleError, "47-P-0004 is not in this subsystem", both("47-P-0004"))
    refused(plant, KitRuleError, "47-P-0003 has no ITRs to redo", both("47-P-0003"))
    refused(plant, RecordNotFoundError, MSG_UNKNOWN, both("47-P-0999"))
    plant.generate()
    with _classed_tags(plant, hidden):
        refused(plant, RecordNotFoundError, MSG_UNKNOWN, both("47-P-0002"))
    assert live(plant, plant.pump) is not None


def test_a_system_a_stale_version_and_too_many_tags_are_refused(plant: Plant) -> None:
    refused(plant, KitRuleError, None, lambda: redo(plant, system=plant.system))
    stale = 1 + plant.world.version(plant.sub)
    refused(plant, KitStaleError, None, lambda: redo(plant, expected_version=stale))
    many = ",".join(f"X-{n}" for n in range(31))
    refused(plant, KitRuleError, "at most 30 tags in one act", lambda: redo(plant, many))


def test_a_turnover_traveler_that_cannot_be_read_in_full_refuses(plant: Plant) -> None:
    plant.sql(
        "UPDATE cur_route_traveler SET gate_inspections_json = :v WHERE id = :i",
        v='{"ghost": "x"}',
        i=plant.mc,
    )
    refused(plant, KitRuleError, holds.MSG_UNREAD, lambda: redo(plant))


def test_an_open_item_of_the_old_traveler_still_holds(plant: Plant) -> None:
    _failed_inspection(plant, plant.world.traveler_of(plant.pump))
    redo(plant)
    plant.generate()
    new = live(plant, plant.pump)
    assert new is not None
    for key in plant.world.itr_keys(new):
        plant.world.itr_step(new, key)
    assert plant.failing() == {"category_a"}


def test_void_traveler_still_refuses_a_complete_traveler(plant: Plant) -> None:
    traveler = plant.world.traveler_of(plant.pump)
    refused(
        plant,
        RouteStateError,
        MSG_TRAVELER_STATE,
        lambda: plant.world.call("con", "VoidTraveler", traveler_id=traveler, reason="no"),
    )


def end_sheet(plant: Plant, sheet: str, how: str) -> None:
    forms = Forms(plant.world.db)
    if how == "voided":
        forms.call("ada", "VoidFormSubmission", submission_id=sheet, reason="wrong")
        return
    forms.call("ada", "ReturnFormSubmission", submission_id=sheet, note="redo")
    if how == "sent again":
        fields = plant.world.scalar(
            "SELECT answers_json FROM cur_forms_submission WHERE id = :i", i=sheet
        )
        ids = [a["q"] for a in holds._json(fields)]  # pyright: ignore[reportPrivateUsage]
        forms.call("rob", "SubmitForm", draft_id=sheet, answers=[answer(i, "yes") for i in ids])


def page(plant: Plant) -> dict[str, tuple[str, str]]:
    with open_uow(plant.world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, "user:uma")):
            found = system_sections(conn, SCOPE, {"id": plant.sub, "kind": "subsystem"})
    (section,) = [s for s in found if s.name == "before-mc"]
    return {row[0]: (row[1], row[3]) for row in section.rows}


@pytest.mark.parametrize("act", ["record", "confirm", "waive"])
@pytest.mark.parametrize("how", ["returned", "voided", "sent again"])
def test_an_ended_check_sheet_holds_and_the_page_names_the_tag(
    plant: Plant, how: str, act: str
) -> None:
    assert page(plant)["Check sheets still stand"] == ("ok", "")
    if act != "record":
        plant.record()
    sheet = sheets_of(plant, plant.world.traveler_of(plant.pump))[0]
    end_sheet(plant, sheet, how)
    assert plant.failing() == {"sheets"}
    assert plant.checks()["sheets"][3:] == (1, None, (PUMP,))
    assert page(plant)["Check sheets still stand"] == ("blocked", PUMP)
    acts = {"confirm": plant.confirm, "waive": plant.waive}
    plant.held(plant.sheet() if act == "record" else acts[act])


def test_a_redone_tag_no_longer_holds_by_the_old_sheet(plant: Plant) -> None:
    end_sheet(plant, sheets_of(plant, plant.world.traveler_of(plant.pump))[0], "voided")
    redo(plant)
    assert plant.failing() == {"itrs"}
    plant.generate()
    new = live(plant, plant.pump)
    assert new is not None
    for key in plant.world.itr_keys(new):
        plant.world.itr_step(new, key)
    assert plant.failing() == set()


def test_the_newest_fact_of_the_newest_attempt_names_the_sheet(plant: Plant) -> None:
    tag = plant.add("47-P-0002")
    plant.generate()
    traveler, key = plant.world.traveler_of(tag), "a-install"
    first = plant.world.itr_step(traveler, key, confirm=False)
    plant.world.call(
        "con", "RefuseStep", traveler_id=traveler, step_key=key, attempt=1, reason="again"
    )
    end_sheet(plant, first, "voided")
    older = plant.world.itr_step(traveler, key, confirm=False)
    newer = plant.world.itr_step(traveler, key, confirm=False, by="uma")
    plant.world.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key=key,
        attempt=2,
        seen_fact_event_ids=plant.world.fact_ids(traveler, key, 2),
    )
    assert plant.checks()["sheets"].ok  # the voided sheet is the first attempt's
    end_sheet(plant, older, "voided")
    assert plant.checks()["sheets"].ok  # a second person's sheet stands for the attempt
    end_sheet(plant, newer, "voided")
    assert plant.checks()["sheets"].items == ("47-P-0002",)


def test_a_waived_step_and_an_unconfirmed_step_are_skipped(plant: Plant) -> None:
    tag = plant.add("47-P-0002")
    plant.generate()
    traveler = plant.world.traveler_of(tag)
    plant.world.itr_step(traveler, "a-install", confirm=False)
    end_sheet(plant, sheets_of(plant, traveler)[0], "voided")
    assert plant.checks()["sheets"].ok
    plant.world.call(
        "con", "WaiveStep", traveler_id=traveler, step_key="a-install", attempt=1, reason="n/a"
    )
    assert plant.checks()["sheets"].ok


def test_a_hidden_check_sheet_makes_the_subsystem_unreadable(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    sheet = sheets_of(plant, plant.world.traveler_of(plant.pump))[0]
    real = cf.hidden_among

    def hidden(conn: Any, ids: Any, viewer: Any = None) -> set[str]:
        return real(conn, ids, viewer) | ({sheet} & set(ids))

    monkeypatch.setattr(cf, "hidden_among", hidden)
    checks = plant.checks()
    assert not checks["readable"].ok
    assert all((c.done, c.total, c.items) == (None, None, ()) for c in checks.values())
    plant.held(plant.sheet())


def test_the_statements_do_not_grow_with_the_tags_that_have_sheets(plant: Plant) -> None:
    def more(first: int, last: int) -> None:
        tags = [plant.add(f"47-P-{n:04d}") for n in range(first, last + 1)]
        plant.generate()
        for tag in tags:
            plant.world.itr_step(plant.world.traveler_of(tag), "a-install")

    def statements() -> tuple[int, int]:
        with open_uow(plant.world.db, readonly=True) as uow:
            conn = uow.conn()
            with count_statements(conn) as checks:
                holds.checks_of(conn, [plant.sub])
            with count_statements(conn) as held:
                holds.blockers(conn, [plant.sub])
        return len(checks), len(held)

    more(2, 2)
    few = statements()
    more(3, 20)
    assert plant.checks()["tags"].done == 20
    assert statements() == few


def test_redo_is_offered_on_a_subsystem_only(plant: Plant) -> None:
    for record, offered in ((plant.sub, True), (plant.system, False)):
        with open_uow(plant.world.db, readonly=True) as uow:
            found = allowed_actions(uow, record, actor="user:uma", holds=lambda level: True)
        assert ("RedoItrs" in [o.command for o in found.actions]) is offered
    with open_uow(plant.world.db, readonly=True) as uow:  # holds the system word only
        found = allowed_actions(uow, plant.sub, actor="user:rob", holds=lambda level: True)
    names = [o.command for o in found.actions]
    assert "GenerateItrs" in names and "RedoItrs" not in names


def test_a_redo_reason_holds_no_record_id(plant: Plant) -> None:
    plant.add("47-P-0009")
    plant.generate()
    for ident in (plant.sub, new_ulid()):
        refused(
            plant,
            TypedIdError,
            f"reason: {MSG_RECORD_ID}",
            lambda i=ident: redo(plant, "47-P-0009", reason=f"see {i}"),
        )
