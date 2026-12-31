"""``tl report completions``: a row per ITR step of every member tag the reader may read
(P2-COMPLETIONS T5)."""

from __future__ import annotations

import csv
import io

import pytest
import test_holds
from test_holds import Plant
from test_holds import _classed_system as classed_system  # pyright: ignore[reportPrivateUsage]
from test_holds import _classed_tags as classed_tags  # pyright: ignore[reportPrivateUsage]
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts, queries
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import module_reports
from tl_core.report_out import render
from tl_testkit.quality.punch_world import SCOPE

#: S4a's subsystem with one finished pump.
plant = test_holds.plant

HEADER = "system,subsystem,tag,class,status,step,form,attempt,step_state"


def report(plant: Plant, who: str = "uma") -> str:
    with open_uow(plant.world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, f"user:{who}")
        return "".join(render(module_reports()["completions"], conn, SCOPE, viewer))


def rows(body: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(body)))


def test_a_finished_pump_and_a_vessel(plant: Plant) -> None:
    plant.add("47-V-0001", "Vessel")
    keys = plant.world.itr_keys(plant.world.traveler_of(plant.pump))
    body = report(plant)
    assert body.splitlines()[0] == HEADER
    *pump, vessel = rows(body)
    assert len(keys) == len(pump) == 2
    assert [r["step"] for r in pump] == keys  # route order
    for row in pump:
        assert (row["system"], row["subsystem"], row["tag"], row["class"]) == (
            "200", "200-01", "47-P-0001", "Pump",
        )  # fmt: skip
        assert (row["status"], row["step_state"], row["attempt"]) == ("complete", "confirmed", "1")
        assert row["form"]
    assert (vessel["tag"], vessel["class"], vessel["status"]) == (
        "47-V-0001", "Vessel", "no ITR for this class",
    )  # fmt: skip
    assert [vessel[c] for c in ("step", "form", "attempt", "step_state")] == [""] * 4


def test_a_person_without_the_view_word_gets_no_header(plant: Plant) -> None:
    """A disabled account holds no module word."""
    plant.world.person("nia", ("user",))
    with open_uow(plant.world.db) as uow:
        found = queries.find_account(uow.conn(), username="nia")
        assert found is not None
        accounts.disable(uow, account_id=found.account_id, by="svc:test", reason=None)
    with open_uow(plant.world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, "user:nia")
        lines = render(module_reports()["completions"], conn, SCOPE, viewer)
        with pytest.raises(ForbiddenError, match=r"^completions\.view needs the "):
            next(lines)


@pytest.mark.parametrize("generated", [False, True])
def test_a_hidden_member_leaves_no_row_count_or_mark(plant: Plant, generated: bool) -> None:
    plant.world.person("dora", ("user", "document_controller"))
    before = report(plant)
    tag = plant.add("47-P-0002")
    if generated:
        plant.generate()
    with classed_tags(plant, tag):
        assert report(plant) == before  # byte for byte what it was without the tag
        assert "47-P-0002" in report(plant, "dora")


def test_a_hidden_subsystem_and_the_key_of_a_hidden_parent(plant: Plant) -> None:
    with classed_system(plant, plant.sub):
        assert report(plant) == HEADER + "\n"
    plant.sql("DROP TABLE demo_tag")
    with classed_system(plant, plant.system):
        found = rows(report(plant))
    assert [(r["system"], r["subsystem"]) for r in found] == [("", "200-01")] * 2


def test_two_subsystems_are_ordered_by_key_then_tag(plant: Plant) -> None:
    other = plant.world.subsystem(plant.system, key="100-01")  # made last, sorts first
    plant.add("47-V-0009", "Vessel", sub=other)
    plant.add("47-V-0001", "Vessel")
    plant.add("47-V-0008", "Vessel", sub=other)
    order = [(r["subsystem"], r["tag"]) for r in rows(report(plant))]
    assert order == [
        ("100-01", "47-V-0008"),
        ("100-01", "47-V-0009"),
        ("200-01", "47-P-0001"),
        ("200-01", "47-P-0001"),
        ("200-01", "47-V-0001"),
    ]


def test_a_voided_subsystem_is_not_reported(plant: Plant) -> None:
    plant.sql("UPDATE cur_core_record SET voided = :v WHERE id = :i", v=True, i=plant.sub)
    assert report(plant) == HEADER + "\n"
