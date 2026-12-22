"""S8: an interval setting outside 1 to 90 days refuses with the hand-written module's words.

The setting's own validation refuses such a value on write, so it is written as a projection row.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_mod_scaffold.errors import ScaffoldRuleError
from tl_testkit.scaffold.scaffold_world import SCOPE, World


def set_interval(world: World, days: int) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text(
                "INSERT INTO cur_setting (change_id, key, layer, scope, value_json, actor, "
                "source, effective_us, recorded_at, seq, version) VALUES ('bad', "
                "'scaffold.inspection.interval_days', :scope, :scope, :days, 'user:ada', "
                "'test', 0, '2026-01-01T00:00:00Z', 1, 1)"
            ),
            {"scope": SCOPE, "days": str(days)},
        )


@pytest.mark.parametrize("days", [0, 91])
@pytest.mark.parametrize(
    ("state", "command", "fields"),
    [
        ("Designed", "ErectScaffold", {}),
        ("Erecting", "InspectScaffold", {"result": "fail"}),
    ],
)
def test_an_interval_out_of_range_is_refused(
    world: World, days: int, state: str, command: str, fields: dict[str, str]
) -> None:
    scaffold = world.advance(world.register(), state)
    set_interval(world, days)
    before = world.count()
    with pytest.raises(ScaffoldRuleError) as refused:
        world.call("uma", command, scaffold=scaffold, **fields)
    assert str(refused.value) == "the inspection interval setting must be 1 to 90 days"
    assert world.count() == before
