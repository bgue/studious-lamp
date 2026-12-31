"""The frozen record of what a certificate signature covered (P2-COMPLETIONS S9; ADR-0090 d6).

Counts and a fingerprint, worked out at the lowest viewer. Nothing of a tag, a step or a sheet is
copied into the signature.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import completions_world
import pytest
import test_holds
from completions_world import CompletionsWorld
from test_holds import (  # pyright: ignore[reportPrivateUsage]
    Plant,
    _classed_system,
    _classed_tags,
    changed_packages,
    planted,
)
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.modules import ModuleHookError
from tl_core.services.commands import Command
from tl_core.services.errors import ServiceError
from tl_mod_assign.errors import MSG_SIGN_ON_TRAVELER, AssignStateError
from tl_mod_completions import attest, traveler_subject
from tl_mod_completions.sections import system_sections
from tl_mod_route.errors import (
    MSG_ATTEST_CHANGED,
    MSG_ATTEST_NEEDED,
    MSG_BEFORE,
    MSG_CANNOT_RECONFIGURE,
    MSG_REDONE,
    MSG_SIGNED_AFTER,
    RouteStateError,
)
from tl_mod_route.handlers.common import load_traveler
from tl_mod_route.handlers.reopen import reopen_step
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.quality.punch_world import SCOPE

plant = test_holds.plant

ROWS = ("Tags covered", "ITR steps verified", "ITR steps waived", "Records covered")
SAME, CHANGED = "no change", "changed since signing"
MC, RFC = "Mechanical completion", "Ready for commissioning"


def sign(plant: Plant) -> None:
    plant.record()
    plant.confirm()


def certificate(plant: Plant, who: str = "uma", step: str = MC) -> dict[str, str]:
    with open_uow(plant.world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{who}")):
            found = system_sections(conn, SCOPE, {"id": plant.sub, "kind": "subsystem"})
    (section,) = [s for s in found if s.name == "certificate"]
    return {row[1]: row[2] for row in section.rows if row[0] == step}


def now(plant: Plant, who: str | None = None) -> dict[str, Any]:
    """The code worked out now, called under the viewer of ``who``."""
    with open_uow(plant.world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.LOWEST if who is None else cf.viewer_for_actor(conn, f"user:{who}")
        with cf.use_viewer(viewer):
            return dict(attest.attest(conn, plant.sub, "mc"))


def stored(plant: Plant, key: str = "mc") -> dict[str, Any]:
    """What the newest confirm of the step keeps."""
    rows = plant.world.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Step.Confirmed' "
        "ORDER BY seq",
        i=plant.mc,
    )
    bodies = [r["payload"] for r in rows]
    bodies = [json.loads(b) if isinstance(b, str) else dict(b) for b in bodies]
    return [b for b in bodies if b["step_key"] == key][-1]["attest"]


def itr(plant: Plant) -> str:
    """The pump's ITR traveler."""
    return plant.world.traveler_of(plant.pump)


def sheet_of(plant: Plant) -> str:
    rows = plant.world.rows(
        "SELECT id FROM cur_forms_submission WHERE subject_id = :s ORDER BY id", s=itr(plant)
    )
    return str(rows[0]["id"])


def unchanged(plant: Plant, kind: type[Exception], words: str, act: Callable[[], Any]) -> None:
    events = plant.world.count("events")
    with pytest.raises(kind) as caught:
        act()
    assert str(caught.value) == words
    assert plant.world.count("events") == events


# --- what the signature keeps -------------------------------------------------------------------


def test_the_code_worked_out_after_signing_is_the_stored_one(plant: Plant) -> None:
    plant.record()
    before = now(plant)
    plant.confirm()
    assert stored(plant) == before == now(plant)
    assert before["counts"] == {
        "tags": 1,
        "tags_without_itr": 0,
        "itr_travelers": 1,
        "itr_steps_confirmed": 2,
        "itr_steps_waived": 0,
    }
    shown = certificate(plant)
    assert [shown[r] for r in ROWS] == ["1", "2", "0", SAME]


def test_a_class_without_an_itr_and_a_waived_step_are_counted(plant: Plant) -> None:
    plant.add("47-V-0001", "Vessel")
    tag = plant.add("47-P-0002")
    plant.generate()
    traveler = plant.world.traveler_of(tag)
    for key in plant.world.itr_keys(traveler):
        plant.world.call(
            "con", "WaiveStep", traveler_id=traveler, step_key=key, attempt=1, reason="n/a"
        )
    sign(plant)
    assert stored(plant)["counts"] == {
        "tags": 3,
        "tags_without_itr": 1,
        "itr_travelers": 2,
        "itr_steps_confirmed": 2,
        "itr_steps_waived": 2,
    }
    shown = certificate(plant)
    assert [shown[r] for r in ROWS] == ["3", "2", "2", SAME]


def test_the_counts_are_what_the_signer_saw(plant: Plant) -> None:
    sign(plant)
    plant.add("47-V-0001", "Vessel")
    shown = certificate(plant)
    assert (shown["Tags covered"], shown["Records covered"]) == ("1", CHANGED)


def _returned(plant: Plant) -> None:
    Forms(plant.world.db).call(
        "ada", "ReturnFormSubmission", submission_id=sheet_of(plant), note="redo"
    )


def _voided(plant: Plant) -> None:
    Forms(plant.world.db).call(
        "ada", "VoidFormSubmission", submission_id=sheet_of(plant), reason="wrong"
    )


def walkdown_of(plant: Plant) -> str:
    rows = plant.world.rows("SELECT id FROM cur_forms_submission WHERE subject_id = :s", s=plant.mc)
    [row] = rows
    return str(row["id"])


def _returned_walkdown(plant: Plant) -> None:
    Forms(plant.world.db).call(
        "ada", "ReturnFormSubmission", submission_id=walkdown_of(plant), note="redo"
    )


def _voided_walkdown(plant: Plant) -> None:
    Forms(plant.world.db).call(
        "ada", "VoidFormSubmission", submission_id=walkdown_of(plant), reason="wrong"
    )


def _redone(plant: Plant) -> None:
    """A new attempt of an ITR step, as the route opens one (no command of a person does, on a
    finished traveler)."""
    cmd = Command(actor="user:con", source="test", scope=SCOPE)
    with open_uow(plant.world.db) as uow:
        reopen_step(uow, cmd, load_traveler(uow, SCOPE, itr(plant)), "a-align", plant.sub)


def _added(plant: Plant) -> None:
    plant.add("47-V-0001", "Vessel")


def _removed(plant: Plant) -> None:
    plant.world.call("uma", "RemoveMembers", system=plant.sub, tags="47-P-0001", reason="moved")


def _replaced(plant: Plant) -> None:
    plant.world.rename(plant.pump, "47-P-0009")


@pytest.mark.parametrize(
    "change",
    [
        _returned,
        _voided,
        _returned_walkdown,
        _voided_walkdown,
        _redone,
        _added,
        _removed,
        _replaced,
    ],
)
def test_a_change_of_what_was_covered_says_so(
    plant: Plant, change: Callable[[Plant], None]
) -> None:
    sign(plant)
    before = now(plant)
    assert certificate(plant)["Records covered"] == SAME
    change(plant)
    assert now(plant)["hash"] != before["hash"]
    assert certificate(plant)["Records covered"] == CHANGED


def test_a_member_that_changes_state_alone_says_so(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second route for the class: the same tag, traveler and counts, on "another route"."""
    motor = plant.add("47-M-0001", "Motor")
    plant.generate()
    plant.world.finish_itrs(motor)
    sign(plant)
    before = now(plant)
    with changed_packages(monkeypatch, "two_routes"):
        assert now(plant)["counts"] == before["counts"]
        assert now(plant)["hash"] != before["hash"]
        assert certificate(plant)["Records covered"] == CHANGED


def test_accepting_a_sheet_is_no_change(plant: Plant) -> None:
    """It stands as it was recorded: a routine accept must not hide a later real change."""
    sign(plant)
    before = now(plant)
    Forms(plant.world.db).call(
        "ada", "AcceptFormSubmission", submission_id=sheet_of(plant), note="Fine"
    )
    assert now(plant)["hash"] == before["hash"]
    _returned_walkdown(plant)
    assert certificate(plant)["Records covered"] == CHANGED


def _hide(monkeypatch: pytest.MonkeyPatch, sheet: str) -> None:
    real = cf.hidden_among

    def hidden(conn: Any, ids: Any, viewer: Any = None) -> set[str]:
        return real(conn, ids, viewer) | ({sheet} & set(ids))

    monkeypatch.setattr(cf, "hidden_among", hidden)


def test_a_hidden_walkdown_shows_no_count_and_gives_no_code(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign(plant)
    with monkeypatch.context() as patch:
        _hide(patch, walkdown_of(plant))
        shown = certificate(plant)
        assert [shown[r] for r in ROWS] == ["n/a"] * 4
        with pytest.raises(ModuleHookError):
            now(plant)
    assert certificate(plant)["Records covered"] == SAME


def test_a_recorded_walkdown_that_is_hidden_is_not_signed(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    plant.record()
    code = plant.world.code(plant.mc)
    _hide(monkeypatch, walkdown_of(plant))
    events = plant.world.count("events")
    with pytest.raises(RouteStateError):
        _bare(plant, code)()
    assert plant.world.count("events") == events


def test_the_sheet_of_a_waived_step_is_not_asked(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing tells that it was restricted, or returned, after the signature."""
    tag = plant.add("47-P-0002")
    plant.generate()
    traveler = plant.world.traveler_of(tag)
    sheets: list[str] = []
    for key in plant.world.itr_keys(traveler):
        sheets.append(plant.world.itr_step(traveler, key, confirm=False))
        plant.world.call(
            "con", "WaiveStep", traveler_id=traveler, step_key=key, attempt=1, reason="n/a"
        )
    sign(plant)
    Forms(plant.world.db).call("ada", "ReturnFormSubmission", submission_id=sheets[0], note="x")
    _hide(monkeypatch, sheets[1])
    assert certificate(plant)["Records covered"] == SAME


def test_two_states_with_different_counts_have_different_codes(plant: Plant) -> None:
    plant.record()
    seen = [now(plant)]
    for change in (_added, _redone, _removed):
        change(plant)
        seen.append(now(plant))
    for one in seen:
        for other in seen:
            assert one["counts"] == other["counts"] or one["hash"] != other["hash"]
    assert len({json.dumps(s["counts"]) for s in seen}) > 1


def test_a_category_a_item_raised_afterwards_is_not_covered(plant: Plant) -> None:
    sign(plant)
    before = now(plant)
    plant.punch(plant.pump)
    assert now(plant) == before
    shown = certificate(plant)
    assert (shown["Records covered"], shown["Open now"]) == (SAME, "1")


# --- who reads it -------------------------------------------------------------------------------


@pytest.fixture
def cleared(plant: Plant) -> Plant:
    plant.world.person("dora", ("user", "document_controller"))
    for module in ("route", "completions"):
        plant.world.grant("dora", module, "superuser")
    return plant


def test_two_readers_of_different_clearance_get_one_code(cleared: Plant) -> None:
    sign(cleared)
    full = now(cleared)
    with _classed_tags(cleared, cleared.pump):
        said = [now(cleared, who) for who in ("dora", "uma", None)]
    assert said[0] == said[1] == said[2] != full
    assert said[0]["counts"]["tags"] == 0


def test_what_the_lowest_viewer_cannot_check_shows_no_count(cleared: Plant) -> None:
    sign(cleared)
    with _classed_tags(cleared, cleared.pump):
        for who in ("uma", "dora"):
            shown = certificate(cleared, who)
            assert [shown[r] for r in ROWS] == ["n/a"] * 4


def test_a_subsystem_the_lowest_viewer_cannot_read_shows_no_count(cleared: Plant) -> None:
    sign(cleared)
    with _classed_system(cleared, cleared.sub):
        shown = certificate(cleared, "dora")
        assert [shown[r] for r in ROWS] == ["n/a"] * 4


# --- the acts -----------------------------------------------------------------------------------


def _bare(plant: Plant, code: str | None) -> Callable[[], Any]:
    def act() -> None:
        plant.world.call(
            "con2",
            "ConfirmStep",
            traveler_id=plant.mc,
            step_key="mc",
            attempt=1,
            seen_fact_event_ids=plant.world.fact_ids(plant.mc, "mc"),
            attest_hash=code,
        )

    return act


def test_a_confirm_needs_the_code_of_what_is_there_now(plant: Plant) -> None:
    plant.record()
    code = plant.world.code(plant.mc)
    assert code == now(plant)["hash"]
    unchanged(plant, RouteStateError, MSG_ATTEST_NEEDED, _bare(plant, None))
    plant.add("47-V-0001", "Vessel")
    unchanged(plant, RouteStateError, MSG_ATTEST_CHANGED, _bare(plant, code))


def _offer(plant: Plant) -> str:
    line = {"kind": "step", "traveler_id": plant.mc, "step_key": "mc"}
    made = plant.world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2027-01-30",
        lines=[line],
    )
    return str(made.stream_id)


def test_an_offer_of_the_signed_step_is_refused(plant: Plant) -> None:
    unchanged(plant, AssignStateError, MSG_SIGN_ON_TRAVELER, lambda: _offer(plant))


def test_an_old_done_assignment_signs_no_new_attempt(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An assignment made before the subject declared ``attest`` is the only way to hold one."""
    world = plant.world
    world.grant("con", "assign", "superuser")
    with monkeypatch.context() as earlier:
        entry = replace(traveler_subject.SYSTEM_SUBJECT, attest=None)
        earlier.setattr(traveler_subject, "SYSTEM_SUBJECT", entry)
        assignment = _offer(plant)
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    evidence = {"submission_id": world.walkdown(plant.mc)}
    world.step("rob", plant.mc, "mc", assignment_id=assignment, evidence=evidence)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    plant.waive()
    world.call("con", "WithdrawCertificate", system=plant.sub, reason="wrong boundary")
    plant.record(who="uma")
    seen = [
        {
            "traveler_id": plant.mc,
            "step_key": "mc",
            "attempt": 2,
            "seen_fact_event_ids": world.fact_ids(plant.mc, "mc", 2),
        }
    ]
    unchanged(
        plant,
        AssignStateError,
        MSG_SIGN_ON_TRAVELER,
        lambda: world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen),
    )


def test_a_system_traveler_is_not_reconfigured(plant: Plant) -> None:
    """A certificate step is never dropped, or stripped of its sign word, without the code."""
    unchanged(
        plant,
        RouteStateError,
        MSG_CANNOT_RECONFIGURE,
        lambda: plant.world.call(
            "con",
            "ReconfigureTraveler",
            traveler_id=plant.mc,
            target_version=2,
            delta_hash="a" * 64,
            reason="drop it",
        ),
    )


# --- a route with later work --------------------------------------------------------------------


@pytest.fixture
def chain(bare: CompletionsWorld, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Plant:
    """A turnover route ``mc`` (signed), ``client``, ``rfc`` (signed). ``rfc`` takes the walkdown
    too: a signed step recorded without a sheet would hold the certificate. It names nothing it
    follows and is no gate: a signed step of a turnover traveler follows every step before it."""
    signed = "        sign: completions.cert.sign\n"
    content = completions_world.PACKAGE_FILE.read_text(encoding="utf-8")
    assert content.count(signed) == 1
    more = (
        "      - key: client\n        name: Client look\n        instruction: 'Look.'\n"
        f"      - key: rfc\n        name: {RFC}\n        instruction: 'Sign it.'\n"
        "        evidence: {form: mc-walkdown, version: 1}\n"
    )
    file = tmp_path / "chain.yaml"
    file.write_text(content.replace(signed, signed + more + signed), encoding="utf-8")
    monkeypatch.setattr(completions_world, "PACKAGE_FILE", file)
    bare.publish()
    return planted(bare)


def _confirm(plant: Plant, key: str, who: str = "con2", attempt: int = 1) -> None:
    plant.world.call(
        who,
        "ConfirmStep",
        traveler_id=plant.mc,
        step_key=key,
        attempt=attempt,
        seen_fact_event_ids=plant.world.fact_ids(plant.mc, key, attempt),
        attest_hash=plant.world.code(plant.mc, key, who),
    )


def _record_rfc(plant: Plant) -> None:
    evidence = {"submission_id": plant.world.walkdown(plant.mc)}
    plant.world.step("rob", plant.mc, "rfc", evidence=evidence)


def test_work_recorded_before_a_withdrawal_signs_nothing_after_it(chain: Plant) -> None:
    sign(chain)
    chain.world.step("rob", chain.mc, "client")
    _confirm(chain, "client")
    _record_rfc(chain)
    chain.world.call("con", "WithdrawCertificate", system=chain.sub, reason="wrong boundary")
    chain.record()
    chain.confirm(attempt=2)
    words = MSG_REDONE.format(step=f"{MC} (mc)")
    unchanged(chain, RouteStateError, words, lambda: _confirm(chain, "rfc"))
    unchanged(chain, RouteStateError, words, lambda: _waive_rfc(chain))


def _waive_rfc(plant: Plant) -> None:
    plant.world.call(
        "con",
        "WaiveStep",
        traveler_id=plant.mc,
        step_key="rfc",
        attempt=1,
        reason="not needed",
        attest_hash=plant.world.code(plant.mc, "rfc"),
    )


def test_the_second_signature_waits_for_every_step_before_it(chain: Plant) -> None:
    _record_rfc(chain)
    for act in (lambda: _confirm(chain, "rfc"), lambda: _waive_rfc(chain)):
        both = MSG_BEFORE.format(steps=f"{MC} (mc), Client look (client)")
        unchanged(chain, RouteStateError, both, act)


def test_a_signature_is_reopened_by_a_withdrawal_only(chain: Plant) -> None:
    """``AddStep`` asks no reason: it opens neither a signed step nor one a signature rests on."""

    def add(key: str) -> None:
        chain.world.call("con", "AddStep", traveler_id=chain.mc, step_key=key, cause_ref=chain.sub)

    sign(chain)
    unchanged(chain, RouteStateError, MSG_SIGNED_AFTER, lambda: add("mc"))
    chain.world.step("rob", chain.mc, "client")
    _confirm(chain, "client")
    add("client")  # nothing signed comes after it yet
    chain.world.call("con", "WithdrawCertificate", system=chain.sub, reason="wrong boundary")
    assert chain.world.step_state(chain.mc, "mc") != "confirmed"


def test_a_step_a_signature_rests_on_is_not_added_again(chain: Plant) -> None:
    sign(chain)
    chain.world.step("rob", chain.mc, "client")
    _confirm(chain, "client")
    _record_rfc(chain)
    _confirm(chain, "rfc")
    # as with a step still open after ``rfc``: a Complete traveler takes no step at all
    chain.sql("UPDATE cur_core_record SET status = 'In progress' WHERE id = :i", i=chain.mc)
    unchanged(
        chain,
        RouteStateError,
        MSG_SIGNED_AFTER,
        lambda: chain.world.call(
            "con", "AddStep", traveler_id=chain.mc, step_key="client", cause_ref=chain.sub
        ),
    )


def test_each_standing_signature_keeps_its_own_record(chain: Plant) -> None:
    sign(chain)
    chain.world.step("rob", chain.mc, "client")
    _confirm(chain, "client")
    _record_rfc(chain)
    _confirm(chain, "rfc")
    for step in (MC, RFC):
        assert certificate(chain, step=step)["Records covered"] == SAME
    assert stored(chain)["hash"] != stored(chain, "rfc")["hash"]


# --- two at once (Postgres in the parity run; SQLite serialises the same way) ---------------------


def _at_once(*acts: Callable[[], Any]) -> list[BaseException | None]:
    gate = threading.Barrier(len(acts))
    said: list[BaseException | None] = [None] * len(acts)

    def run(at: int, act: Callable[[], Any]) -> None:
        try:
            gate.wait(timeout=30)
            act()
        except BaseException as exc:  # reported by the caller
            said[at] = exc

    threads = [threading.Thread(target=run, args=(i, a)) for i, a in enumerate(acts)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
        assert not thread.is_alive()
    return said


def _withdraw(plant: Plant, who: str) -> Callable[[], Any]:
    return lambda: plant.world.call(who, "WithdrawCertificate", system=plant.sub, reason="wrong")


def _events(plant: Plant, kind: str) -> int:
    return int(
        plant.world.scalar(
            "SELECT count(*) FROM events WHERE stream_id IN (:a, :b) AND event_type = :k",
            a=plant.mc,
            b=plant.sub,
            k=kind,
        )
    )


def test_two_withdrawals_at_once_make_one(plant: Plant) -> None:
    sign(plant)
    said = _at_once(_withdraw(plant, "con"), _withdraw(plant, "con2"))
    failed = [e for e in said if e is not None]
    assert len(failed) == 1 and isinstance(failed[0], ServiceError), said
    assert _events(plant, "System.CertificateWithdrawn") == 1
    assert _events(plant, "Step.Added") == 1


def test_a_withdrawal_against_a_confirm_leaves_one_answer(chain: Plant) -> None:
    sign(chain)
    chain.world.step("rob", chain.mc, "client")
    _confirm(chain, "client")
    _record_rfc(chain)
    code = chain.world.code(chain.mc, "rfc", "con2")
    seen = chain.world.fact_ids(chain.mc, "rfc")

    def confirm() -> None:
        chain.world.call(
            "con2",
            "ConfirmStep",
            traveler_id=chain.mc,
            step_key="rfc",
            attempt=1,
            seen_fact_event_ids=seen,
            attest_hash=code,
        )

    withdrawn, confirmed = _at_once(_withdraw(chain, "con"), confirm)
    assert withdrawn is None, withdrawn
    assert _events(chain, "System.CertificateWithdrawn") == _events(chain, "Step.Added") == 1
    mc, rfc = (chain.world.step_state(chain.mc, k) for k in ("mc", "rfc"))
    if confirmed is None:  # the confirm came first: the withdrawal took that later signature
        assert (mc, rfc) == ("confirmed", "ready")
    else:  # the withdrawal came first: nothing is signed over an open step
        assert isinstance(confirmed, ServiceError), confirmed
        assert (mc, rfc) == ("ready", "done")
