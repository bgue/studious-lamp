"""The subsystem's record page: its three tables, its acts and its evidence list (P2-COMPLETIONS
S4b; ADR-0090 d7, d9).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import completions_world
import pytest
import test_holds
from completions_world import CompletionsWorld
from fastapi.testclient import TestClient
from test_holds import Plant, changed_packages, planted
from textual.pilot import Pilot
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import sitetime
from tl_core.actions import allowed_actions
from tl_core.auth import sessions
from tl_core.kit import reads
from tl_core.services.links import VerifyLink, handle_verify_link
from tl_mod_assign.testing import PASSWORD
from tl_mod_assign.walk_world import count_statements
from tl_mod_completions import holds, sections
from tl_mod_completions._kit import KIT
from tl_mod_route.errors import MSG_EVIDENCE
from tl_testkit.api.harness import Harness
from tl_testkit.quality.punch_world import SCOPE
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.register_page import RegisterPage

#: S4a's subsystem with one finished pump.
plant = test_holds.plant

ACTS = ("AssignMembers", "RemoveMembers", "GenerateItrs")
OWN = "http://127.0.0.1"
EMPTY_SIGNATURE = {
    "Recorded by": "",
    "Signed by": "",
    "Signed on": "",
    "Changed since signing": "",
}


def page(plant: Plant, who: str = "uma", sub_key: str = "200-01") -> dict[str, reads.KitSection]:
    with open_uow(plant.world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, f"user:{who}")
        found = reads.read_register(conn, KIT, KIT.record("System"), SCOPE, sub_key, viewer=viewer)
    assert found is not None
    return {s.name: s for s in found.sections}


def tags(plant: Plant) -> dict[str, tuple[str, ...]]:
    return {row[0]: row[1:] for row in page(plant)["tags"].rows}


def before(plant: Plant) -> dict[str, tuple[str, ...]]:
    return {row[0]: row[1:] for row in page(plant)["before-mc"].rows}


def certificate(plant: Plant) -> dict[str, str]:
    section = page(plant)["certificate"]
    assert {row[0] for row in section.rows} == {"Mechanical completion"}
    return {row[1]: row[2] for row in section.rows}


def remove(plant: Plant, *numbers: str) -> None:
    plant.world.call(
        "uma", "RemoveMembers", system=plant.sub, tags="\n".join(numbers), reason="moved"
    )


def put_back(plant: Plant, number: str) -> None:
    plant.world.call("uma", "AssignMembers", system=plant.sub, tags=number)


def sign(plant: Plant) -> None:
    plant.record()
    plant.confirm()


# --- tags ---------------------------------------------------------------------------------------


def test_every_status_of_a_tag(plant: Plant, monkeypatch: pytest.MonkeyPatch) -> None:
    world = plant.world
    partly = plant.add("47-P-0002")
    turned = plant.add("47-P-0004")
    ended = plant.add("47-P-0005")
    plant.generate()
    world.itr_step(world.traveler_of(partly), world.itr_keys(world.traveler_of(partly))[0])
    world.finish_itrs(turned)
    plant.add("47-P-0003")
    plant.add("47-V-0001", "Vessel")
    unclassed = plant.add("47-V-0002", "Vessel")
    plant.add("47-M-0001", "Motor")
    plant.sql("UPDATE cur_engineering_tag SET class_code = NULL WHERE id = :i", i=unclassed)
    plant.sql("UPDATE cur_engineering_tag SET class_code = 'Motor' WHERE id = :i", i=turned)
    world.rename(ended, "47-P-0009")
    steps = len(world.itr_keys(world.traveler_of(plant.pump)))
    with changed_packages(monkeypatch, "two_routes"):
        found = tags(plant)
    assert found == {
        "47-M-0001": ("Motor", "", "more than one ITR route"),
        "47-P-0001": ("Pump", f"{steps} of {steps}", "complete"),
        "47-P-0002": ("Pump", f"1 of {steps}", "in progress"),
        "47-P-0003": ("Pump", "", "ITRs not generated"),
        "47-P-0004": ("Motor", "", "on another route"),
        "47-P-0005": ("Pump", "", "replaced or deleted"),
        "47-V-0001": ("Vessel", "", "no ITR for this class"),
        "47-V-0002": ("", "", "no class"),
    }
    assert list(found) == sorted(found)


def test_the_first_tags_by_number_and_a_note(plant: Plant, monkeypatch: pytest.MonkeyPatch) -> None:
    plant.add("47-P-0003")
    monkeypatch.setattr(sections, "MAX_TAGS", 2)
    assert page(plant)["tags"].note == ""
    plant.add("47-P-0002")
    shown = page(plant)["tags"]
    assert [row[0] for row in shown.rows] == ["47-P-0001", "47-P-0002"]
    assert shown.note == sections.TAGS_NOTE


def test_a_tag_number_with_a_direction_mark_does_not_break_the_page(plant: Plant) -> None:
    tag = plant.add("47-P-0002")
    plant.sql("UPDATE cur_engineering_tag SET number = :n WHERE id = :i", n="47‮-X", i=tag)
    assert "47 -X" in tags(plant)


def test_a_system_and_an_empty_subsystem_have_no_empty_table(plant: Plant) -> None:
    assert page(plant, sub_key="200") == {}
    plant.world.subsystem(plant.system, key="200-02")
    assert set(page(plant, sub_key="200-02")) == {"before-mc", "certificate"}


# --- before mechanical completion -----------------------------------------------------------------


def test_the_checks_their_states_counts_and_items(plant: Plant) -> None:
    assert before(plant) == {
        "Tags in the subsystem": ("ok", "1", ""),
        "Tags replaced or deleted": ("ok", "0", ""),
        "ITRs complete": ("ok", "1 of 1", ""),
        "Check sheets still stand": ("ok", "0", ""),
        "Category A items open": ("ok", "0", ""),
        "Walkdown has no failed answer": ("ok", "n/a", ""),
    }
    plant.add("47-P-0002")
    item = plant.punch(plant.pump)
    key = str(plant.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=item))
    found = before(plant)
    assert found["ITRs complete"] == ("blocked", "1 of 2", "47-P-0002")
    assert found["Category A items open"] == ("blocked", "1", key)


def test_twenty_items_are_named_and_the_rest_counted(plant: Plant) -> None:
    for n in range(2, 24):
        plant.add(f"47-P-{n:04d}")
    cell = before(plant)["ITRs complete"][2]
    assert cell.split(", ")[:2] == ["47-P-0002", "47-P-0003"]
    assert cell.split(", ")[19:] == ["47-P-0021", "and 2 more"]


def test_a_subsystem_that_cannot_be_read_says_only_that(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(holds, "checks_of", lambda conn, ids: {})
    found = page(plant)
    assert found["before-mc"].rows == (("Every tag and item can be checked", "blocked", "n/a", ""),)
    assert ("Mechanical completion", "Open now", "n/a") in found["certificate"].rows


# --- the certificate ------------------------------------------------------------------------------


def test_before_a_signature_only_open_now_has_a_value(plant: Plant) -> None:
    plant.punch(plant.pump)
    assert certificate(plant) == {**EMPTY_SIGNATURE, "Open now": "1"}


def test_the_signature_and_the_tags_changed_since_it(plant: Plant) -> None:
    plant.add("47-V-0001", "Vessel")
    plant.add("47-V-0002", "Vessel")
    remove(plant, "47-V-0002")  # out before the signature: never named
    sign(plant)
    with open_uow(plant.world.db, readonly=True) as uow:
        day = sitetime.site_day(uow.conn(), SCOPE, datetime.now(UTC)).isoformat()
    signed = {
        "Recorded by": "Rob",
        "Signed by": "Con2",
        "Signed on": day,
        "Changed since signing": "no change",
        "Tags covered": "2",
        "ITR steps verified": "2",
        "ITR steps waived": "0",
        "Records covered": "no change",
        "Open now": "0",
    }
    assert certificate(plant) == signed

    # a later event on a member link is not an addition
    link = str(plant.world.scalar("SELECT link_id FROM cur_links WHERE from_id = :f", f=plant.pump))
    with open_uow(plant.world.db) as uow:
        cmd = VerifyLink(actor="user:uma", source="test", scope=SCOPE, link_id=link)
        handle_verify_link(uow, cmd, by_module=True)
    assert certificate(plant) == signed

    plant.add("47-V-0003", "Vessel")
    remove(plant, "47-V-0001")
    assert certificate(plant)["Changed since signing"] == "added: 47-V-0003; removed: 47-V-0001"
    tag = plant.world.tag("47-V-0004", "Vessel")
    plant.world.manual_link(tag, plant.sub)  # not a member
    put_back(plant, "47-V-0001")
    remove(plant, "47-V-0003")  # in and out after the signature: not named
    assert certificate(plant)["Changed since signing"] == "added: 47-V-0001; removed: 47-V-0001"


def test_twenty_changed_names_and_the_rest_counted(plant: Plant) -> None:
    sign(plant)
    for n in range(1, 23):
        plant.add(f"47-V-{n:04d}", "Vessel")
    said = certificate(plant)["Changed since signing"]
    assert said.startswith("added: 47-V-0001, ") and said.endswith("47-V-0020, and 2 more")


def test_a_punch_after_the_signature_is_open_now_and_leaves_the_signature(plant: Plant) -> None:
    sign(plant)
    signed = certificate(plant)
    plant.punch(plant.pump)
    assert certificate(plant) == {**signed, "Open now": "1"}


def test_a_waived_step_says_who_waived_it(plant: Plant) -> None:
    plant.record()
    plant.waive()
    found = certificate(plant)
    assert found["Waived by"] == "Con" and "Signed by" not in found
    assert found["Recorded by"] == "Rob" and found["Signed on"]


def test_a_step_opened_again_after_its_signature_shows_none(
    bare: CompletionsWorld, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A turnover route with a second signed step, so the traveler stays open after the first."""
    signed = "        sign: completions.cert.sign\n"
    content = completions_world.PACKAGE_FILE.read_text(encoding="utf-8")
    assert content.count(signed) == 1
    second = (
        "      - key: rfc\n        name: Ready for commissioning\n        instruction: Sign it.\n"
        "        after: [mc]\n"
    )
    file = tmp_path / "two-steps.yaml"
    file.write_text(content.replace(signed, signed + second + signed), encoding="utf-8")
    monkeypatch.setattr(completions_world, "PACKAGE_FILE", file)
    bare.publish()
    plant = planted(bare)

    def shown() -> dict[str, dict[str, str]]:
        found: dict[str, dict[str, str]] = {}
        for step, fact, value in page(plant)["certificate"].rows:
            found.setdefault(step, {})[fact] = value
        return found

    none = {**EMPTY_SIGNATURE, "Open now": "0"}
    mc, rfc = "Mechanical completion", "Ready for commissioning"
    sign(plant)
    assert shown()[mc]["Signed by"] == "Con2" and shown()[rfc] == none
    bare.call("con", "WithdrawCertificate", system=plant.sub, reason="wrong boundary")
    for record in (lambda: None, plant.record):
        record()
        found = shown()
        assert found[rfc] == none and found[mc]["Withdrawn by"] == "Con"
        assert found[mc]["Signed by"] == found[mc]["Signed on"] == ""
    plant.confirm(attempt=2)
    found = shown()
    assert found[mc]["Signed by"] == "Con2" and "Withdrawn by" not in found[mc]
    assert found[rfc] == none


def test_a_name_with_a_line_break_does_not_break_the_page(plant: Plant) -> None:
    sign(plant)
    for who in ("rob", "con2"):
        plant.sql(
            "UPDATE cur_account SET display_name = :n WHERE username = :u", n="A\u2028B", u=who
        )
    found = certificate(plant)
    assert (found["Recorded by"], found["Signed by"]) == ("A B", "A B")


def test_the_statements_do_not_grow_with_the_members(plant: Plant) -> None:
    sign(plant)

    def counted() -> int:
        with open_uow(plant.world.db, readonly=True) as uow:
            conn = uow.conn()
            viewer = cf.viewer_for_actor(conn, "user:uma")
            with cf.use_viewer(viewer), count_statements(conn) as seen:
                sections.system_sections(conn, SCOPE, {"id": plant.sub, "kind": "subsystem"})
        return len(seen)

    for n in (2, 3):
        plant.add(f"47-V-{n:04d}", "Vessel")
    few = counted()
    for n in range(4, 61):
        plant.add(f"47-V-{n:04d}", "Vessel")
    assert len(page(plant)["tags"].rows) == 60
    assert counted() == few


# --- the offered acts -----------------------------------------------------------------------------


@pytest.fixture
def harness(plant: Plant, tmp_path: Path) -> Iterator[Harness]:
    root = tmp_path / "http"
    root.mkdir()
    made = Harness.build(root, target=plant.world.db)
    try:
        yield made
    finally:
        made.close()


def test_the_three_acts_are_offered_on_a_subsystem_to_who_holds_the_word(
    plant: Plant, harness: Harness
) -> None:
    def names(record: str, who: str) -> list[str]:
        client = EmbeddedClient(harness.backend, actor=who)
        return [o.command for o in client.allowed_actions(record).actions]

    assert names(plant.sub, "user:uma") == list(ACTS)
    assert names(plant.system, "user:uma") == []
    assert names(plant.sub, "user:vera") == []
    with open_uow(plant.world.db, readonly=True) as uow:
        agent = allowed_actions(uow, plant.sub, actor="agent:bot", holds=lambda level: True)
    assert agent.actions == []


class Web:
    def __init__(self, harness: Harness, who: str) -> None:
        _, cookie = sessions.sign_in(harness.backend, username=who, password=PASSWORD)
        self.client = TestClient(harness.app, base_url=OWN, follow_redirects=False)
        self.headers = {"Origin": OWN, "Cookie": f"tl_session={cookie}"}

    def get(self, path: str) -> str:
        got = self.client.get(f"/web/p/P123/{path}", headers=self.headers)
        assert got.status_code == 200, path
        return got.text

    def post(self, path: str, at: str, **data: str) -> Any:
        found = re.search(r'<meta name="csrf-token" content="([^"]+)"', self.get(at))
        assert found is not None
        return self.client.post(
            f"/web/p/P123/{path}", data={"csrf": found.group(1), **data}, headers=self.headers
        )


def test_the_web_page_has_the_three_forms_and_assigns(plant: Plant, harness: Harness) -> None:
    web, at = Web(harness, "uma"), f"records/{plant.sub}"
    shown = web.get(at)
    for act in ACTS:
        assert f"{at}/do/{act}" in shown, act
    assert not any(f"/do/{act}" in web.get(f"records/{plant.system}") for act in ACTS)
    assert not any(f"/do/{act}" in Web(harness, "vera").get(at) for act in ACTS)
    plant.world.tag("47-P-0002", "Pump")
    sent = web.post(f"{at}/do/AssignMembers", at, tags="47-P-0002")
    assert sent.status_code == 200 and "Assign tags: done" in sent.text, sent.text
    assert "47-P-0002" in web.get(at)


def test_the_terminal_record_page_lists_the_acts_and_the_tables(
    plant: Plant, harness: Harness
) -> None:
    client = EmbeddedClient(harness.backend, actor="user:uma")
    app = TlApp(client, scope=SCOPE, actor="user:uma", mode="embedded")
    shown: dict[str, str] = {}

    async def scenario(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        app.push_screen(RegisterPage(client, "P123", "200-01", "systems"))
        await settle(pilot)
        shown["page"] = screen_text(app)

    run_pilot(app, scenario, size=(200, 100))
    for said in ("Assign tags", "Remove tags", "Generate ITRs"):
        assert said in shown["page"], shown["page"]
    for said in ("Tags", "Before mechanical completion", "Certificate", "47-P-0001"):
        assert said in shown["page"], shown["page"]


def test_the_web_evidence_list_holds_the_sheets_of_this_subsystem(
    plant: Plant, harness: Harness
) -> None:
    world = plant.world
    other = world.subsystem(plant.system, key="200-02")
    theirs = world.walkdown(world.traveler_of(other))
    ours = world.walkdown(plant.mc)
    key_of = "SELECT key FROM cur_core_record WHERE id = :i"
    mine, others = (str(world.scalar(key_of, i=i)) for i in (ours, theirs))
    traveler = str(world.scalar(key_of, i=plant.mc))
    web, at = Web(harness, "rob"), f"travelers/{traveler}"
    shown = web.get(at)
    assert f'value="{mine}"' in shown and others not in shown
    form = shown.split('/steps/mc/record" hx-post', 1)[1].split("</form>", 1)[0]
    seen = dict(re.findall(r'name="(attempt|route_hash)" value="([^"]+)"', form))
    sent = web.post(f"{at}/steps/mc/record", at, submission=others, **seen)
    assert sent.status_code == 422 and f"! {MSG_EVIDENCE}" in sent.text, sent.text
    sent = web.post(f"{at}/steps/mc/record", at, submission=mine, **seen)
    assert "Step recorded" in sent.text, sent.text
