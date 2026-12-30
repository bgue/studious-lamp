"""AssignMembers and RemoveMembers (P2-COMPLETIONS S3; ADR-0090 d4, d11)."""

from __future__ import annotations

from typing import Any

import pytest
from completions_world import CompletionsWorld
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.kit.errors import MSG_STALE, MSG_UNKNOWN, KitRuleError, KitStaleError
from tl_core.services.errors import RecordNotFoundError, UnsupportedRecordTypeError
from tl_core.services.links import MSG_MODULE_LINK, RetractLink, handle_retract_link
from tl_mod_completions.members import members

SCOPE = "project:P123"


@pytest.fixture
def plant(world: CompletionsWorld) -> CompletionsWorld:
    world.editions()
    return world


def _links(world: CompletionsWorld, tag: str) -> list[tuple[str, str, str]]:
    found = world.rows("SELECT * FROM cur_links WHERE from_id = :t ORDER BY link_id", t=tag)
    return [(str(r["to_id"]), str(r["source"]), str(r["status"])) for r in found]


def _numbers(world: CompletionsWorld, system: str) -> list[str]:
    with open_uow(world.db, readonly=True) as uow:
        return [m.number for m in members(uow.conn(), SCOPE, system)]


def _refused(
    world: CompletionsWorld,
    error: type[Exception],
    words: str,
    name: str = "AssignMembers",
    who: str = "uma",
    **fields: Any,
) -> None:
    before = (world.count("events"), world.count("cur_links"))
    with pytest.raises(error) as caught:
        world.call(who, name, **fields)
    assert str(caught.value) == words
    assert (world.count("events"), world.count("cur_links")) == before


def _pair(world: CompletionsWorld) -> tuple[str, str, str]:
    system = world.system()
    return system, world.subsystem(system), world.subsystem(system, key="200-02")


def test_assign_writes_one_module_link_per_tag(plant: CompletionsWorld) -> None:
    _, one, _ = _pair(plant)
    pump = plant.tag("47-P-0001", "Pump")
    motor = plant.tag("47-M-0001", "Motor")
    version = plant.version(one)
    made = plant.call(
        "uma",
        "AssignMembers",
        system=one,
        tags=" 47-P-0001 ,\n47-M-0001\r\n\n,47-P-0001",
        expected_version=version,
    )
    assert (made.stream_id, made.key, made.version) == (one, "200-01", version)
    assert [e.event_type for e in made.events] == ["Link.Added", "Link.Added"]
    assert [e.payload["from_ref"] for e in made.events] == [pump, motor]
    assert _links(plant, pump) == [(one, "module", "active")]
    assert _numbers(plant, one) == ["47-M-0001", "47-P-0001"]
    assert plant.version(one) == version


def test_the_target_is_a_subsystem_of_the_project_the_viewer_reads(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    system, one, _ = _pair(plant)
    plant.tag("47-P-0001", "Pump")
    far = plant.call(
        "ada", "CreateSystem", scope="project:P999", kind="system", key="900", title="Far"
    ).stream_id
    tag = plant.tag("47-P-0002", "Pump")
    args: dict[str, Any] = {"tags": "47-P-0001"}
    words = "only a subsystem takes tags"
    _refused(plant, KitRuleError, words, system=system, **args)
    for name in ("AssignMembers", "RemoveMembers", "GenerateItrs"):
        more: dict[str, Any] = {} if name == "GenerateItrs" else dict(args)
        if name == "RemoveMembers":
            more["reason"] = "r"
        for target in ("01J9Z6Q4W3X2Y1V0T9S8R7Q6P9", str(far), tag):
            _refused(plant, RecordNotFoundError, MSG_UNKNOWN, name, system=target, **more)
        _refused(plant, KitStaleError, MSG_STALE, name, system=one, expected_version=99, **more)
    real = cf.is_hidden
    monkeypatch.setattr(
        cf, "is_hidden", lambda conn, i, viewer=None: i == one or real(conn, i, viewer)
    )
    _refused(plant, RecordNotFoundError, MSG_UNKNOWN, system=one, **args)


def test_no_tag_and_more_than_a_hundred_are_refused(plant: CompletionsWorld) -> None:
    _, one, _ = _pair(plant)
    _refused(plant, KitRuleError, "name at least one tag", system=one, tags=" , ,")
    many = ",".join(f"47-P-{n:04d}" for n in range(101))
    _refused(plant, KitRuleError, "at most 100 tags in one act", system=one, tags=many)
    # a hundred distinct numbers pass the count, repeats and all
    most = ",".join([*(f"47-P-{n:04d}" for n in range(100)), "47-P-0000"])
    _refused(plant, RecordNotFoundError, MSG_UNKNOWN, system=one, tags=most)


def test_unknown_other_project_and_hidden_tags_answer_the_same_and_name_nothing(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, one, _ = _pair(plant)
    plant.tag("47-P-0001", "Pump")
    hidden = plant.tag("47-P-0002", "Pump")
    plant.tag("47-P-0003", "Pump", scope="project:P999")
    ended = plant.tag("47-P-0004", "Pump")
    plant.rename(ended, "47-P-0005")
    real = cf.is_hidden
    monkeypatch.setattr(
        cf, "is_hidden", lambda conn, i, viewer=None: i == hidden or real(conn, i, viewer)
    )
    # the bad number comes after an ended one: nothing is said of any tag
    for number in ("47-P-9999", "47-P-0002", "47-P-0003"):
        _refused(plant, RecordNotFoundError, MSG_UNKNOWN, system=one, tags=f"47-P-0004,{number}")
        _refused(
            plant,
            RecordNotFoundError,
            MSG_UNKNOWN,
            "RemoveMembers",
            system=one,
            tags=number,
            reason="r",
        )


def test_a_hidden_member_answers_as_unknown_and_stays(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, one, _ = _pair(plant)
    hidden = plant.tag("47-P-0001", "Pump")
    plant.call("uma", "AssignMembers", system=one, tags="47-P-0001")
    real_one, real_rows = cf.is_hidden, cf.not_hidden_for

    def filtered(conn: Any, id_expr: str, *args: Any, **kwargs: Any) -> Any:
        if id_expr == "l.from_id":
            return "l.from_id <> :hidden_tag", {"hidden_tag": hidden}
        return real_rows(conn, id_expr, *args, **kwargs)

    monkeypatch.setattr(cf, "not_hidden_for", filtered)
    monkeypatch.setattr(
        cf, "is_hidden", lambda conn, i, viewer=None: i == hidden or real_one(conn, i, viewer)
    )
    _refused(
        plant,
        RecordNotFoundError,
        MSG_UNKNOWN,
        "RemoveMembers",
        system=one,
        tags="47-P-0001",
        reason="r",
    )
    assert _links(plant, hidden) == [(one, "module", "active")]


def test_one_bad_tag_of_three_writes_nothing(plant: CompletionsWorld) -> None:
    _, one, _ = _pair(plant)
    first = plant.tag("47-P-0001", "Pump")
    old = plant.tag("47-P-0002", "Pump")
    plant.tag("47-P-0003", "Pump")
    plant.rename(old, "47-P-0009")
    tags = "47-P-0001,47-P-0002,47-P-0003"
    words = "tag 47-P-0002 is Superseded and cannot join a subsystem"
    _refused(plant, KitRuleError, words, system=one, tags=tags)
    assert _links(plant, first) == []
    # the successor joins like any tag
    plant.call("uma", "AssignMembers", system=one, tags="47-P-0009")
    assert _numbers(plant, one) == ["47-P-0009"]


def test_a_tag_belongs_to_one_subsystem(plant: CompletionsWorld) -> None:
    _, one, two = _pair(plant)
    plant.tag("47-P-0001", "Pump")
    plant.call("uma", "AssignMembers", system=one, tags="47-P-0001")
    words = "47-P-0001 is already in subsystem 200-01"
    for target in (one, two):
        _refused(plant, KitRuleError, words, system=target, tags="47-P-0001")
    plant.call("uma", "RemoveMembers", system=one, tags="47-P-0001", reason="moved")
    plant.call("uma", "AssignMembers", system=two, tags="47-P-0001")
    assert (_numbers(plant, one), _numbers(plant, two)) == ([], ["47-P-0001"])


def test_a_manual_link_is_no_member_and_blocks_the_same_pair(plant: CompletionsWorld) -> None:
    _, one, two = _pair(plant)
    pump = plant.tag("47-P-0001", "Pump")
    plant.manual_link(pump, one)
    assert _numbers(plant, one) == []
    words = "47-P-0001 already has a link to this subsystem; retract it first"
    _refused(plant, KitRuleError, words, system=one, tags="47-P-0001")
    _refused(
        plant,
        KitRuleError,
        "47-P-0001 is not in this subsystem",
        "RemoveMembers",
        system=one,
        tags="47-P-0001",
        reason="r",
    )
    plant.call("uma", "AssignMembers", system=two, tags="47-P-0001")
    assert _numbers(plant, two) == ["47-P-0001"]


def test_the_generic_retract_is_refused_on_a_member_link(plant: CompletionsWorld) -> None:
    _, one, _ = _pair(plant)
    pump = plant.tag("47-P-0001", "Pump")
    plant.call("uma", "AssignMembers", system=one, tags="47-P-0001")
    link = str(plant.scalar("SELECT link_id FROM cur_links WHERE from_id = :t", t=pump))
    cmd = RetractLink(actor="user:uma", source="test", scope=SCOPE, link_id=link, reason="x")
    with (
        pytest.raises(UnsupportedRecordTypeError, match=MSG_MODULE_LINK),
        open_uow(plant.db) as uow,
    ):
        handle_retract_link(uow, cmd)


def test_an_ended_member_is_still_a_member_and_can_be_removed(plant: CompletionsWorld) -> None:
    _, one, two = _pair(plant)
    pump = plant.tag("47-P-0001", "Pump")
    plant.call("uma", "AssignMembers", system=one, tags="47-P-0001")
    plant.rename(pump, "47-P-0002")
    with open_uow(plant.db, readonly=True) as uow:
        [member] = [m for m in members(uow.conn(), SCOPE, one) if m.tag_id == pump]
    assert (member.state, member.voided, member.class_code) == ("Superseded", False, "Pump")
    plant.call("uma", "RemoveMembers", system=one, tags="47-P-0001", reason="replaced")
    assert _links(plant, pump)[0] == (one, "module", "retracted")
    assert pump not in [t for t, _, s in _links(plant, pump) if s != "retracted"]
    assert "47-P-0001" not in _numbers(plant, one) + _numbers(plant, two)


def test_removing_a_tag_that_is_not_there_removes_none(plant: CompletionsWorld) -> None:
    _, one, two = _pair(plant)
    plant.tag("47-P-0001", "Pump")
    plant.tag("47-P-0002", "Pump")
    plant.call("uma", "AssignMembers", system=one, tags="47-P-0001")
    plant.call("uma", "AssignMembers", system=two, tags="47-P-0002")
    _refused(
        plant,
        KitRuleError,
        "47-P-0002 is not in this subsystem",
        "RemoveMembers",
        system=one,
        tags="47-P-0001,47-P-0002",
        reason="r",
    )
    assert _numbers(plant, one) == ["47-P-0001"]


def test_a_person_without_the_word_is_refused(plant: CompletionsWorld) -> None:
    _, one, _ = _pair(plant)
    plant.tag("47-P-0001", "Pump")
    events = plant.count("events")
    for name, more in (
        ("AssignMembers", {"tags": "47-P-0001"}),
        ("RemoveMembers", {"tags": "47-P-0001", "reason": "r"}),
        ("GenerateItrs", {}),
    ):
        with pytest.raises(ForbiddenError):
            plant.call("vera", name, system=one, **more)
    assert plant.count("events") == events
