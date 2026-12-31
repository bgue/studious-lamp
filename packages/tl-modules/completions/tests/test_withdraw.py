"""WithdrawCertificate (P2-COMPLETIONS S10; ADR-0090 d5; Q44 default).

A withdrawal deletes and rewrites nothing: the signed step gets a new attempt that is recorded and
signed again under every hold, and the doer of the new attempt does not confirm it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from completions_world import CompletionsWorld
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_holds import Plant, _classed, planted  # pyright: ignore[reportPrivateUsage]
from tl_adapters.db import open_uow, rebuild_projections
from tl_cli.main import app
from tl_core import confidentiality as cf
from tl_core.actions import allowed_actions
from tl_core.auth import sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.queries import find_account
from tl_core.kit.errors import KitRuleError, KitStaleError
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError, ServiceError
from tl_core.services.feed_queries import list_feed
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_mod_assign.testing import PASSWORD
from tl_mod_completions.errors import MSG_NOTHING_SIGNED
from tl_mod_completions.sections import system_sections
from tl_mod_route.errors import (
    MSG_ATTEMPT_OPEN,
    MSG_DOER,
    MSG_FACT_CHANGED,
    MSG_NOT_DONE,
    MSG_SIGN,
    MSG_SYSTEM_TRAVELER,
    MSG_TRAVELER_STATE,
    RouteRuleError,
    RouteStateError,
)
from tl_mod_route.handlers.common import load_traveler
from tl_mod_route.handlers.reopen import reopen_step
from tl_testkit.api.harness import Harness
from tl_testkit.quality.punch_world import SCOPE
from tl_tui.embedded import EmbeddedClient
from typer.testing import CliRunner

WHY = "signed against the wrong boundary"


@pytest.fixture
def plant(world: CompletionsWorld) -> Plant:
    return planted(world)


def grant_elsewhere(plant: Plant, name: str, module: str) -> None:
    """``superuser`` of the module on project P999 too."""
    with open_uow(plant.world.db) as uow:
        account = find_account(uow.conn(), username=name)
        assert account is not None
        command = GrantModuleRole(
            actor="user:ada",
            source="test",
            account_id=account.account_id,
            project="project:P999",
            module=module,
            role="superuser",
            reason="test",
        )
        grant_module_role(uow, command)


def signed(plant: Plant) -> None:
    plant.record()
    plant.confirm()
    assert state(plant) == "Complete"


def state(plant: Plant) -> str:
    return str(plant.world.state_of(plant.mc, "Open"))


def withdraw(plant: Plant, who: str = "con", system: str | None = None, **more: Any) -> Any:
    fields = {"system": system or plant.sub, "reason": WHY, **more}
    return plant.world.call(who, "WithdrawCertificate", **fields)


def ledger(plant: Plant) -> list[tuple[str, str, dict[str, Any]]]:
    """``(event id, type, payload)`` of every event of the traveler and the subsystem."""
    with open_uow(plant.world.db, readonly=True) as uow:
        rows = uow.conn().execute(
            text(
                "SELECT event_id, event_type, payload FROM events WHERE stream_id IN (:a, :b) "
                "ORDER BY seq"
            ),
            {"a": plant.mc, "b": plant.sub},
        )
        return [
            (
                str(r.event_id),
                str(r.event_type),
                json.loads(r.payload) if isinstance(r.payload, str) else dict(r.payload),
            )
            for r in rows
        ]


def certificate(plant: Plant) -> dict[str, str]:
    with open_uow(plant.world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, "user:uma")):
            found = system_sections(conn, SCOPE, {"id": plant.sub, "kind": "subsystem"})
    (section,) = [s for s in found if s.name == "certificate"]
    return {row[1]: row[2] for row in section.rows}


def offered(plant: Plant, record: str, *, holds: bool = True, actor: str = "user:con") -> list[str]:
    with open_uow(plant.world.db, readonly=True) as uow:
        found = allowed_actions(uow, record, actor=actor, holds=lambda level: holds)
    return [o.command for o in found.actions]


def sign(plant: Plant, seen: list[str]) -> None:
    """Confirm the second attempt with the facts ``seen``."""
    plant.world.call(
        "con2",
        "ConfirmStep",
        traveler_id=plant.mc,
        step_key="mc",
        attempt=2,
        seen_fact_event_ids=seen,
        attest_hash=plant.world.code(plant.mc),
    )


def refused(plant: Plant, kind: type[Exception], words: str, act: Any) -> None:
    before = plant.world.count("events")
    with pytest.raises(kind) as caught:
        act()
    assert str(caught.value) == words
    assert plant.world.count("events") == before


def test_the_old_signature_stops_counting_and_a_new_one_is_needed(plant: Plant) -> None:
    signed(plant)
    old = ledger(plant)
    version = plant.world.version(plant.sub)
    done = withdraw(plant, expected_version=version)
    assert done.version == version + 1 == plant.world.version(plant.sub)
    assert state(plant) == "In progress"
    assert plant.world.step_state(plant.mc, "mc") == "ready"
    # nothing was changed: the old events are there as they were, and more follow
    now = ledger(plant)
    assert now[: len(old)] == old
    new = {kind: payload for _, kind, payload in now[len(old) :]}
    assert new["Step.Added"]["attempt"] == 2 and new["Step.Added"]["cause_ref"] == plant.sub
    assert new["System.CertificateWithdrawn"] == {
        "record_id": plant.sub,
        "traveler_id": plant.mc,
        "step_key": "mc",
        "attempt": 1,
        "reason": WHY,
    }
    # the old confirmation is no confirmation of the new attempt, nor are the old facts
    for attempt in (1, 2):
        with pytest.raises(RouteStateError, match=MSG_NOT_DONE):
            plant.world.call(
                "con2",
                "ConfirmStep",
                traveler_id=plant.mc,
                step_key="mc",
                attempt=attempt,
                seen_fact_event_ids=plant.world.fact_ids(plant.mc, "mc"),
            )
    refused(plant, KitRuleError, MSG_NOTHING_SIGNED, lambda: withdraw(plant))
    first = plant.world.fact_ids(plant.mc, "mc", 1)
    plant.record()
    # what the signer saw of the first attempt signs nothing, alone or with the new facts
    for seen in (first, first + plant.world.fact_ids(plant.mc, "mc", 2)):
        refused(plant, RouteStateError, MSG_FACT_CHANGED, lambda seen=seen: sign(plant, seen))
    plant.confirm(attempt=2)
    assert state(plant) == "Complete"
    assert [k for _, k, _ in ledger(plant)].count("Step.Confirmed") == 2


def test_the_holds_apply_to_the_new_attempt(plant: Plant) -> None:
    signed(plant)
    plant.add("47-P-0002")  # a tag with no ITRs: the certificate no longer holds
    withdraw(plant)  # and is the one to withdraw
    plant.held(plant.sheet())
    plant.world.call("uma", "RemoveMembers", system=plant.sub, tags="47-P-0002", reason="moved")
    plant.record()
    plant.punch(plant.pump)
    plant.held(lambda: plant.confirm(attempt=2))
    plant.held(lambda: plant.waive(attempt=2))


@pytest.mark.parametrize("recorder", ["con", "con2"])
def test_who_records_the_new_attempt_does_not_confirm_it(plant: Plant, recorder: str) -> None:
    signed(plant)
    withdraw(plant, "con")
    plant.record(who=recorder)
    refused(plant, ForbiddenError, MSG_DOER, lambda: plant.confirm(recorder, attempt=2))
    other = "con2" if recorder == "con" else "con"  # the withdrawer may, when another recorded
    plant.confirm(other, attempt=2)
    assert state(plant) == "Complete"


def test_the_author_of_the_old_sheet_does_not_sign_the_new_attempt_that_cites_it(
    plant: Plant,
) -> None:
    """Another person may record the new attempt with the old sheet; its author is a doer still."""
    sheet = plant.world.walkdown(plant.mc, "con", "yes")
    plant.world.step("con", plant.mc, "mc", evidence={"submission_id": sheet})
    plant.confirm()
    withdraw(plant)
    plant.world.step("uma", plant.mc, "mc", evidence={"submission_id": sheet})
    refused(plant, ForbiddenError, MSG_DOER, lambda: plant.confirm("con", attempt=2))
    plant.confirm("con2", attempt=2)
    assert state(plant) == "Complete"


def test_the_signer_may_withdraw_their_own_signature(plant: Plant) -> None:
    signed(plant)
    withdraw(plant, "con2")
    assert state(plant) == "In progress"


def test_a_waived_signature_is_withdrawn_too(plant: Plant) -> None:
    plant.record()
    plant.waive()
    assert certificate(plant)["Waived by"] == "Con"
    withdraw(plant)
    assert state(plant) == "In progress" and certificate(plant)["Reason"] == WHY


@pytest.mark.parametrize("who", ["uma", "rco", "vera"])
def test_withdrawal_needs_the_certificate_word(plant: Plant, who: str) -> None:
    signed(plant)
    before = plant.world.count("events")
    with pytest.raises(ForbiddenError) as caught:
        withdraw(plant, who)
    assert str(caught.value) != MSG_SIGN  # refused at the command's door, before the handler
    assert plant.world.count("events") == before


def test_the_route_function_asks_the_sign_word_itself(plant: Plant) -> None:
    signed(plant)

    def act() -> None:
        cmd = Command(actor="user:uma", source="test", scope=SCOPE)
        with open_uow(plant.world.db) as uow:
            traveler = load_traveler(uow, SCOPE, plant.mc)
            reopen_step(uow, cmd, traveler, "mc", plant.sub)

    refused(plant, ForbiddenError, MSG_SIGN, act)


def test_the_route_function_takes_only_a_finished_step_of_a_live_traveler(plant: Plant) -> None:
    def act() -> None:
        cmd = Command(actor="user:con", source="test", scope=SCOPE)
        with open_uow(plant.world.db) as uow:
            traveler = load_traveler(uow, SCOPE, plant.mc)
            reopen_step(uow, cmd, traveler, "mc", plant.sub)

    refused(plant, RouteStateError, MSG_TRAVELER_STATE, act)  # still Open
    plant.record()
    refused(plant, RouteStateError, MSG_ATTEMPT_OPEN, act)  # recorded, not signed


def test_nothing_signed_is_refused(plant: Plant) -> None:
    refused(plant, KitRuleError, MSG_NOTHING_SIGNED, lambda: withdraw(plant))  # not recorded
    plant.record()
    refused(plant, KitRuleError, MSG_NOTHING_SIGNED, lambda: withdraw(plant))  # not signed
    refused(plant, KitRuleError, MSG_NOTHING_SIGNED, lambda: withdraw(plant, system=plant.system))


def test_a_stale_version_is_refused(plant: Plant) -> None:
    signed(plant)
    before = plant.world.count("events")
    with pytest.raises(KitStaleError):
        withdraw(plant, expected_version=1 + plant.world.version(plant.sub))
    assert plant.world.count("events") == before


def test_hidden_unknown_and_other_project_answer_alike(plant: Plant) -> None:
    signed(plant)
    said: dict[str, str] = {}

    def ask(name: str, system: str, scope: str = SCOPE) -> None:
        before = plant.world.count("events")
        with pytest.raises(RecordNotFoundError) as caught:
            plant.world.call("con", "WithdrawCertificate", scope=scope, system=system, reason=WHY)
        said[name] = str(caught.value)
        assert plant.world.count("events") == before

    ask("unknown", "01J00000000000000000000000")
    ask("tag", plant.pump)
    for role in ("route", "completions"):
        grant_elsewhere(plant, "con", role)
    ask("other project", plant.sub, "project:P999")
    with _classed(plant, plant.sub, "completions.System", "completions", "cur_completions_system"):
        ask("hidden", plant.sub)
    assert len(set(said.values())) == 1, said
    assert state(plant) == "Complete"


def test_the_page_says_the_withdrawal_until_a_new_signature(plant: Plant) -> None:
    signed(plant)
    assert "Withdrawn by" not in certificate(plant)
    withdraw(plant)
    found = certificate(plant)
    assert (found["Withdrawn by"], found["Reason"]) == ("Con", WHY)
    assert found["Withdrawn on"] and found["Signed by"] == found["Signed on"] == ""
    plant.record()
    assert certificate(plant)["Reason"] == WHY  # recorded is not signed
    plant.confirm(attempt=2)
    found = certificate(plant)
    assert found["Signed by"] == "Con2" and "Withdrawn by" not in found and "Reason" not in found
    withdraw(plant, reason="and again")
    assert certificate(plant)["Reason"] == "and again"


@pytest.mark.parametrize("again", [False, True])
def test_the_history_keeps_both_signatures_and_a_rebuild_gives_the_same_rows(
    plant: Plant, again: bool
) -> None:
    signed(plant)
    withdraw(plant)
    if not again:  # rebuilt straight after the withdrawal
        page = certificate(plant)
        rebuild_projections(plant.world.db)
        assert state(plant) == "In progress" and certificate(plant) == page
        assert plant.world.step_state(plant.mc, "mc") == "ready"
        return
    plant.record()
    plant.confirm(attempt=2)

    def rows() -> list[Any]:
        sql = (
            "SELECT step_key, attempt, state FROM cur_route_traveler_step "
            "WHERE traveler_id = :i ORDER BY step_key, attempt"
        )
        with open_uow(plant.world.db, readonly=True) as uow:
            return [tuple(r) for r in uow.conn().execute(text(sql), {"i": plant.mc})]

    live, page = rows(), certificate(plant)
    assert live == [("mc", 1, "confirmed"), ("mc", 2, "confirmed")]
    rebuild_projections(plant.world.db)
    assert rows() == live and certificate(plant) == page


def test_the_route_doors_stay_shut_on_a_complete_traveler(plant: Plant) -> None:
    signed(plant)
    refused(
        plant,
        RouteStateError,
        MSG_TRAVELER_STATE,
        lambda: plant.world.call(
            "con", "AddStep", traveler_id=plant.mc, step_key="mc", cause_ref=plant.pump
        ),
    )
    refused(
        plant,
        RouteRuleError,
        MSG_SYSTEM_TRAVELER,
        lambda: plant.world.call("con", "VoidTraveler", traveler_id=plant.mc, reason="no"),
    )
    tag_traveler = plant.world.traveler_of(plant.pump)
    refused(
        plant,
        RouteStateError,
        MSG_TRAVELER_STATE,
        lambda: plant.world.call("con", "VoidTraveler", traveler_id=tag_traveler, reason="no"),
    )
    for transition in ("reopen", "void"):
        cmd = TransitionWorkflow(
            actor="user:con",
            source="test",
            scope=SCOPE,
            stream_id=plant.mc,
            expected_version=plant.world.version(plant.mc),
            transition=transition,
            reason="no",
        )
        before = plant.world.count("events")
        with pytest.raises(ServiceError), open_uow(plant.world.db) as uow:
            handle_transition_workflow(uow, cmd)
        assert plant.world.count("events") == before


def test_the_act_is_offered_only_while_a_signature_stands(plant: Plant) -> None:
    name = "WithdrawCertificate"
    assert name not in offered(plant, plant.sub)
    plant.record()
    assert name not in offered(plant, plant.sub)
    plant.confirm()
    assert name in offered(plant, plant.sub)
    assert name not in offered(plant, plant.sub, holds=False)
    assert name not in offered(plant, plant.sub, actor="agent:bot")
    assert name not in offered(plant, plant.system)
    withdraw(plant)
    assert name not in offered(plant, plant.sub)
    assert "AssignMembers" in offered(plant, plant.sub)


def test_the_web_page_and_api_offer_it_only_while_signed_and_the_cli_refuses_otherwise(
    plant: Plant, tmp_path: Path
) -> None:
    root = tmp_path / "http"
    root.mkdir()
    env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp_path / "session.json")}
    runner, db = CliRunner(), ["--db", str(plant.world.db)]
    login = runner.invoke(app, [*db, "login", "con", "--password-stdin"], input=PASSWORD, env=env)
    assert login.exit_code == 0, login.output
    cli = [*db, "completions", "withdraw-certificate", "200-01", "--project", "P123"]
    harness = Harness.build(root, target=plant.world.db)
    try:
        _, cookie = sessions.sign_in(harness.backend, username="con", password=PASSWORD)
        web = TestClient(harness.app, base_url="http://127.0.0.1", follow_redirects=False)

        def seen() -> tuple[bool, bool]:
            page = web.get(
                "/web/p/P123/registers/systems/panel/200-01",
                headers={"Cookie": f"tl_session={cookie}"},
            )
            assert page.status_code == 200, page.text
            client = EmbeddedClient(harness.backend, actor="user:con")
            names = [o.command for o in client.allowed_actions(plant.sub).actions]
            return "WithdrawCertificate" in page.text, "WithdrawCertificate" in names

        assert seen() == (False, False)
        refusal = runner.invoke(app, [*cli, "--reason", WHY], env=env)
        assert refusal.exit_code != 0 and MSG_NOTHING_SIGNED in refusal.output
        signed(plant)
        assert seen() == (True, True)
        done = runner.invoke(app, [*cli, "--reason", WHY], env=env)
        assert done.exit_code == 0, done.output
        assert seen() == (False, False) and state(plant) == "In progress"
    finally:
        harness.close()


def test_the_feed_says_a_certificate_was_withdrawn(plant: Plant) -> None:
    signed(plant)
    withdraw(plant)
    with open_uow(plant.world.db, readonly=True) as uow:
        said = [item.summary for item in list_feed(uow, SCOPE).items]
    assert "con withdrew a certificate" in said
