"""P2-REQ1-C3: the API refuses a plain user who takes a link a readiness check reads."""

from __future__ import annotations

from tl_testkit.api.harness import SCOPE, Harness
from tl_testkit.awp.awp_world import World

TEXT = "a readiness check reads this link: removing it needs the core.constraint.waive access word"


def test_retracting_a_held_link_is_refused_with_the_fixed_text(harness: Harness) -> None:
    world = World(harness.db)
    world.people()
    world.editions()
    iwp = world.iwp()
    doc = world.documents(harness.root / "docs", "ISO-1")["ISO-1"]
    world.call("uma", "PinIwpDocument", iwp=iwp, document=doc, pin="A")
    link = world.rows("SELECT link_id FROM cur_links WHERE from_id = :i", i=iwp)[0]["link_id"]

    response = harness.client.post(
        "/commands/RetractLink", json={"scope": SCOPE, "link_id": link, "reason": "x"}
    )

    assert response.status_code == 403, response.text
    assert TEXT in response.text
    rows = world.rows("SELECT status FROM cur_links WHERE link_id = :i", i=link)
    assert rows[0]["status"] == "active"
