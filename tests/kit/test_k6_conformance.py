"""P2-QUAL-K6: the legs ``<Command> version`` and ``<Command> offers`` of ``KitCase.exempt`` and
``KitCase.before``, on the scaffold register, each rule broken and seen to fail."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from tl_adapters.db import DbTarget
from tl_core.actions import ActionOffer
from tl_core.modules import ModuleSpec
from tl_core.services.errors import ServiceError
from tl_mod_scaffold.module import spec
from tl_testkit.kit import conformance
from tl_testkit.kit.conformance import RULES, KitCase, check
from tl_testkit.kit.world import KitWorld
from tl_testkit.scaffold.case import CASE

NewDb = Callable[[], DbTarget]
ACTS = [name for name in CASE.answers if name != "RegisterScaffold"]
DESIGN = "DesignScaffold"
Offers = Callable[[Any, str, list[ActionOffer]], list[ActionOffer]]


def fails(case: KitCase, rule: str, db: DbTarget, says: str) -> None:
    with pytest.raises(AssertionError) as caught:
        check(case, rule, db)
    message = str(caught.value)
    assert message.startswith(f"rule {rule}: ") and says in message, message


def excused(leg: str, *names: str, reason: str = "a rule of its own") -> KitCase:
    return replace(CASE, exempt={**CASE.exempt, **{f"{name} {leg}": reason for name in names}})


@pytest.fixture
def another_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    """A record's version reads as it did the first time, as if every act wrote elsewhere, and
    an act on a record answers with that version."""
    real = KitWorld.version
    real_act = conformance._Suite.act
    first: dict[str, int] = {}

    def version(world: KitWorld, record_id: str) -> int:
        return first.setdefault(record_id, real(world, record_id))

    def act(suite: Any, command: Any, record_id: str, **kwargs: Any) -> Any:
        done = real_act(suite, command, record_id, **kwargs)
        # only a version already read: reading here would change what "first" is
        if not command.target or record_id not in first:
            return done
        return done.model_copy(update={"version": first[record_id]})

    monkeypatch.setattr(KitWorld, "version", version)
    monkeypatch.setattr(conformance._Suite, "act", act)


@pytest.mark.usefixtures("another_stream")
def test_an_act_that_writes_another_stream_is_excused_from_the_version(new_db: NewDb) -> None:
    fails(CASE, "commands_work", new_db(), "did not move the record's version")
    fails(excused("version", *ACTS, reason=" "), "commands_work", new_db(), "did not move")
    check(excused("version", *ACTS), "commands_work", new_db())


def test_an_exemption_from_the_version_that_is_not_needed_fails(new_db: NewDb) -> None:
    says = f"exempt names {DESIGN} version: the act moves the record's version"
    fails(excused("version", DESIGN), "commands_work", new_db(), says)


def test_an_excused_act_still_answers_with_the_record_s_own_version(
    new_db: NewDb, another_stream: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = conformance._Suite.act

    def act(suite: Any, command: Any, record_id: str, **kwargs: Any) -> Any:
        done = real(suite, command, record_id, **kwargs)
        return done.model_copy(update={"version": done.version + 1})

    monkeypatch.setattr(conformance._Suite, "act", act)
    fails(excused("version", *ACTS), "commands_work", new_db(), "says another one")


@pytest.mark.parametrize("leg", ["version", "offers"])
def test_the_legs_name_an_act(new_db: NewDb, leg: str) -> None:
    case = excused(leg, "RegisterScaffold")
    fails(case, "commands_work", new_db(), "exempt names no record input")


def offering(change: Offers, case: KitCase = CASE) -> KitCase:
    """``case`` with the scaffold's offers passed through ``change``."""

    def broken_spec() -> ModuleSpec:
        base = spec()
        (record_type, hook), *_ = base.actions.items()

        def offered(conn: Any, record_id: str, holds: Any) -> list[ActionOffer]:
            return change(conn, record_id, hook(conn, record_id, holds))  # type: ignore[operator]

        return replace(base, actions={**base.actions, record_type: offered})

    return replace(case, spec=broken_spec)


def without_design(_conn: Any, _id: str, offers: list[ActionOffer]) -> list[ActionOffer]:
    return [o for o in offers if o.command != DESIGN]


def always_design(_conn: Any, _id: str, offers: list[ActionOffer]) -> list[ActionOffer]:
    return [*without_design(_conn, _id, offers), ActionOffer(command=DESIGN, label="Design")]


def test_an_act_offered_by_its_own_rule_may_be_withheld_from_the_lead(new_db: NewDb) -> None:
    fails(offering(without_design), "offers", new_db(), "but takes")
    blank = offering(without_design, excused("offers", DESIGN, reason=" "))
    fails(blank, "offers", new_db(), "but takes")
    check(offering(without_design, excused("offers", DESIGN)), "offers", new_db())


def test_an_exemption_from_the_offers_that_is_not_needed_fails(new_db: NewDb) -> None:
    says = f"exempt names {DESIGN} offers: the lead is offered it"
    fails(excused("offers", DESIGN), "offers", new_db(), says)


def test_an_excused_offer_is_still_never_refused_for_its_state(new_db: NewDb) -> None:
    # never offered where it is taken, so the exemption is needed; offered where it is not
    def wrong(conn: Any, record_id: str, offers: list[ActionOffer]) -> list[ActionOffer]:
        takes = any(o.command == DESIGN for o in offers)
        kept = without_design(conn, record_id, offers)
        return kept if takes else always_design(conn, record_id, offers)

    case = offering(wrong, excused("offers", DESIGN))
    fails(case, "offers", new_db(), f"{DESIGN} is offered to")


def test_an_offer_on_a_prepared_record_is_tried_too(new_db: NewDb) -> None:
    ready: set[str] = set()

    def when_ready(conn: Any, record_id: str, offers: list[ActionOffer]) -> list[ActionOffer]:
        change = always_design if record_id in ready else without_design
        return change(conn, record_id, offers)

    case = replace(excused("offers", DESIGN), before={DESIGN: lambda _w, i: ready.add(i)})
    fails(offering(when_ready, case), "offers", new_db(), f"{DESIGN} is offered to")


INSPECT = "InspectScaffold"


@pytest.fixture
def ready(monkeypatch: pytest.MonkeyPatch) -> set[str]:
    """``InspectScaffold`` is refused on a scaffold nothing has prepared."""
    prepared: set[str] = set()
    real = KitWorld.call

    def call(world: KitWorld, name: str, **kwargs: Any) -> Any:
        target = kwargs.get("scaffold", "")
        of = world.scalar("SELECT type FROM cur_core_record WHERE id = :i", i=target)
        if name == INSPECT and of == "scaffold.Scaffold" and target not in prepared:
            raise ServiceError("nothing was prepared")
        return real(world, name, **kwargs)

    monkeypatch.setattr(KitWorld, "call", call)
    return prepared


@pytest.mark.parametrize("rule", list(RULES))
def test_every_rule_that_runs_the_act_prepares_its_record(
    new_db: NewDb, ready: set[str], rule: str
) -> None:
    check(replace(CASE, before={INSPECT: lambda _w, i: ready.add(i)}), rule, new_db())


def test_without_before_the_prepared_act_is_refused(new_db: NewDb, ready: set[str]) -> None:
    fails(CASE, "commands_work", new_db(), f"{INSPECT} is refused in")


@pytest.mark.parametrize("name", ["RegisterScaffold", "NoSuchCommand"])
def test_before_names_an_act(new_db: NewDb, name: str) -> None:
    case = replace(CASE, before={name: lambda _w, _i: None})
    fails(case, "commands_work", new_db(), "before names no act")
