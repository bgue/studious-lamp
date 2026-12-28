"""P2-REQ1-C3: ``tl link retract`` refuses a plain user a link a readiness check reads."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tl_adapters.db import DbTarget, create_schema
from tl_cli.main import app
from tl_testkit.awp.awp_world import World
from typer.testing import CliRunner

TEXT = "a readiness check reads this link: removing it needs the core.constraint.waive access word"


def test_retracting_a_held_link_is_refused_with_the_fixed_text(
    new_db: Callable[[], DbTarget], tmp_path: Path
) -> None:
    target = new_db()
    create_schema(target)
    world = World(target)
    world.people()
    world.editions()
    iwp = world.iwp()
    doc = world.documents(tmp_path / "objects", "ISO-1")["ISO-1"]
    world.call("uma", "PinIwpDocument", iwp=iwp, document=doc, pin="A")
    link = world.rows("SELECT link_id FROM cur_links WHERE from_id = :i", i=iwp)[0]["link_id"]

    result = CliRunner().invoke(
        app,
        ["link", "retract", "--project", "P123", link, "--reason", "x", "--actor", "user:uma"],
        env={"TL_DB": str(target)},
    )

    assert result.exit_code != 0, result.output
    assert TEXT in result.output
    rows = world.rows("SELECT status FROM cur_links WHERE link_id = :i", i=link)
    assert rows[0]["status"] == "active"
